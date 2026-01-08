import json

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Annotated, Any, ClassVar, cast, final, override

from ailine.common.chaos import Chaos
from ailine.common.database import DatabaseSerializationException, SqliteRowDict
from ailine.common.echo import Echo
from ailine.common.serialization import JsonDict, JsonSerializable, NoWrite, custom_json_serializer
from ailine.common.services import Services
from ailine.common.type_registry import TypeRegistry
from ailine.common.utils import time_now_ms
from ailine.core.queue_node.protocols import ActResult, NodeState, QueueNodeAbstract, QueueNodeContextProtocol, SupportsRetryAbstract


# TODO: This should live elsewhere
@dataclass
class RetryConfig:
    max_retries: int = 5
    base_wait_ms: int = 60000
    backoff_pow: int = 2

    @classmethod
    def for_testing(cls) -> "RetryConfig":
        """Fast retries for testing/chaos mode"""
        return cls(base_wait_ms=1, backoff_pow=2, max_retries=5)

class SupportsRetry(SupportsRetryAbstract):
    retry_config: ClassVar[RetryConfig] = RetryConfig()

    state: NodeState
    retry_count: int = 0
    retry_at_ms: int | None = None
    error_data: str | None = None

    @override
    def retry_or_fail(self, exception: Exception):
        self.error_data = str(exception)
        if self.retry_count >= self.retry_config.max_retries:
            self.state = "failure"
            self.retry_at_ms = None
        else:
            # Quadratic backoff, 1min -> 25 min delay over ~55min period
            self.state = "retry"
            self.retry_at_ms = time_now_ms() + (
                self.retry_config.base_wait_ms
                * pow(self.retry_count + 1, self.retry_config.backoff_pow)
            )
            self.retry_count += 1


class SupportsAction(ABC):
    """
    Supports this specific node performing an 'action', which could be any function.
    In the context of 'ailine', it would specifically refer to calling a Source &
    Transform provider, but in future may extend to other functionalities. It can also
    be used by QueueNodes to gather and create more QueueNodes (e.g. a 'Step' within a
    Pipeline may use it to gather child nodes.)
    """

    title: str
    has_acted: bool
    start_utc_ms: int | None
    updated_utc_ms: int | None
    process_time_ms: int | None

    _echo: Echo

    @abstractmethod
    async def act(self, parent: QueueNodeAbstract) -> ActResult:
        """Entirely implementation dependant."""
        ...

    @final
    async def safe_act(self, parent: QueueNodeAbstract) -> ActResult:
        """
        Safely calls this nodes 'act' function, handling exceptions as needed,
        as well as other functions required by the queue, such as recording
        process time.
        """
        if self.has_acted is True:
            return "skip"

        self._mark_start_time()
        self.updated_utc_ms = time_now_ms()

        # Attempt to act. If this fails, we bail early. Parent handles all node
        # updates, retries, failures, etc.
        act_start_ms = time_now_ms()
        try:
            act_result = await self.act(parent)
            
        except Exception as ex:
            self._echo.debug(f"{self.title} ex:", ex)
            return "fail"

        self.process_time_ms = time_now_ms() - act_start_ms
        return act_result

    def _mark_start_time(self) -> None:
        if self.start_utc_ms is None:
            self.start_utc_ms = time_now_ms()


@dataclass
class QueueNode[T: JsonSerializable](QueueNodeAbstract, ABC):
    
    # Must be updated ATOMICALLY
    children_deps_pass: Annotated[int, NoWrite] = field(default=0)
    children_deps_fail: Annotated[int, NoWrite] = field(default=0)
    total_child_process_time_ms: Annotated[int | None, NoWrite] = field(default=None)
    active_processes: Annotated[int | None, NoWrite] = field(default=None)

    # GENERATED (or triggered) columns
    discrete_completion: Annotated[float | None, NoWrite] = field(default=0)
    fractional_completion: Annotated[float | None, NoWrite] = field(default=0)
    estimated_time_remaining_ms: Annotated[int | None, NoWrite] = field(default=None)

    data: T = field(kw_only=True)
    """Free-form data, shape determined by 'node_type of this node"""
    
    @override
    @classmethod
    def table_name(cls) -> str:
        return "queue_node"

    @override
    def to_row(self) -> SqliteRowDict:
        row = asdict(self)
        row["data_json"] = json.dumps(self.data, default=custom_json_serializer)
        del row["data"]
        return row

    @override
    @classmethod
    def from_row(cls, sqlite_row: SqliteRowDict) -> QueueNode[T]:
        """
        Converts the incoming sqlite3 row into the type registered within the service
        registry for the given node type. This SHOULD work automatically as long as the
        data type [T] of the node type can be created from a dict. For more complex types
        we MAY need to ensure they implement to_json, from_json...
        """
        try:
            # as_base = QueueNodeAbstract.from_row(sqlite_row)
            type_registry = Services.get(TypeRegistry)
            node_type = cast(str, sqlite_row["node_type"])
            node_cls = cast(type[QueueNode[Any]], type_registry.get_type(node_type))
            data_cls = node_cls.data_type()

            raw = dict(sqlite_row)
            data_dict = cast(JsonDict, json.loads(cast(str, sqlite_row["data_json"])))
            raw["data"] = data_cls.from_dict(data_dict)
            del raw["data_json"]

            return node_cls(**raw) # pyright: ignore[reportAny]
        except Exception as ex:
            raise DatabaseSerializationException(sqlite_row["id"], ex)

    @override
    async def initialize(self) -> None:
        self._echo: Echo = Services.get(Echo)
        self._context: QueueNodeContextProtocol = Services.get(QueueNodeContextProtocol)
        Services.get(Chaos).maybe()

    @override
    async def cleanup(self) -> None:
        Services.get(Chaos).maybe()
        return
