import asyncio
from dataclasses import dataclass
from typing import Literal, cast, override

from ailine.common.channel import BroadcastMessage, Channel
from ailine.common.database import SqliteRowDict
from ailine.common.echo import Echo
from ailine.common.serialization import JsonSerializable
from ailine.common.services import Services
from ailine.common.utils import ExponentialBackoffException, exponential_backoff, jitter
from ailine.core.queue_node.master_context import MasterNodeContext
from ailine.core.queue_node.protocols import ConcurrencyMode, QueueNodeContextProtocol
from ailine.core.queue_node.queue_node_attributes import SupportsChildren


class MasterNodeDummyType(JsonSerializable):
    """Not for actual use."""
    ...


MasterNodeLogMethod = Literal["log", "broadcast", "both"]


@dataclass
class MasterNodeSettings:
    break_on_done: bool
    log_method: MasterNodeLogMethod


class MasterProcessLoopException(Exception):
    ...


class MasterNode(SupportsChildren):
    id: int | None # This is purely for type-checker reasons.
    
    _echo: Echo
    _master_context: MasterNodeContext
    _context: QueueNodeContextProtocol
    _settings: MasterNodeSettings
    _channel: Channel[BroadcastMessage[object]]
    _semaphore: asyncio.Semaphore

    @override
    @classmethod
    def concurrency_mode(cls) -> ConcurrencyMode:
        return "async-stream"

    def __init__(self, settings: MasterNodeSettings):
        self._settings = settings
        self._echo = Services.get(Echo)
        self._master_context = MasterNodeContext()
        self._context = Services.get(QueueNodeContextProtocol)
        self.title: str = "MASTER NODE"
        self.id = None
        self._channel = cast(Channel[BroadcastMessage[object]], Services.get(Channel, "node-processor"))
        self._semaphore = asyncio.Semaphore(4)

    async def main_loop(self):
        self._log(f"{self.title}: Background process starting up...")
        self._log("Resetting any nodes which were 'in_progress' to 'interrupted'")
        async with self._master_context as ctx:
            await ctx.reset_in_progress()

        while True:
            try:

                _ = await exponential_backoff(
                    lambda: self.process_children(),
                    max_delay=0.1,
                    attempts=self.MAX_RETRIES)

                # Breaking is only required during testing.
                if self._settings.break_on_done:
                    # We still need to see if any root nodes are in_progress
                    async with self._master_context as ctx:
                        unfinished_node_count = await ctx.get_unfinished_node_count()
                    if unfinished_node_count == 0:
                        self._echo.info("MasterNode: Breaking due to break_on_done is True AND unfinished_node_count == 0")
                        break

                await jitter(0.1, 0.2)

            except Exception as ex:
                self._echo.error(
                    f"MASTER NODE LOOP FAILED {self.MAX_RETRIES} TIMES - STOPPING QUEUE",
                    extra={"exception": str(ex), "exception_type": type(ex).__name__}
                )
                print(f"\n{'='*80}")
                print(f"CRITICAL: MASTER NODE STOPPED AFTER {self.MAX_RETRIES} FAILURES")
                print(f"Exception: {ex}")
                print(f"{'='*80}\n")

                # Temporary measure: We raise MasterProcessLoopException mainly to
                # signify to tests that this is somewhat expected at this stage...
                if isinstance(ex, ExponentialBackoffException):
                    raise MasterProcessLoopException(ex)
                else:
                    raise

        self._log(f"{self.title}: Exiting main loop")

    async def finalize(self) -> None:
        raise Exception("This should never be called - no need!")

    @classmethod
    def data_type(cls) -> type[JsonSerializable]:
        return MasterNodeDummyType

    @override
    async def _acquire_rate_lock(self) -> None:
        _ = await self._semaphore.acquire()

    @override
    async def _release_rate_lock(self) -> None:
        self._semaphore.release()

    def to_row(self) -> SqliteRowDict:
        raise Exception("Invalid code run.")

    def _log(self, *args: object, **kwargs: object):
        if self._settings.log_method == "both":
            self._echo.info(*args, **kwargs)
            self._channel.broadcast(BroadcastMessage("log", None), *args, **kwargs)

        if self._settings.log_method == "broadcast":
            self._channel.broadcast(BroadcastMessage("log"), *args, **kwargs)

        if self._settings.log_method == "log":
            self._echo.info(*args, **kwargs)
