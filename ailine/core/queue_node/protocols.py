# These protocols were required to circumnavigate Module Resolution Order issues
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal, Protocol, Self, runtime_checkable

from ailine.common.context_base import ContextBaseProtocol
from ailine.common.database import DatabaseSerializableProtocol
from ailine.common.serialization import JsonSerializable

QueueNodeExitResult = Literal[
    "finished",             # Everything went perfectly.
    "finished_with_errors", # Some children failed
    "failed",               # Self or all children failed
    "awaiting_children",    # Children not fully processed, awaiting retry/etc
]

NodeState = Literal[
    "waiting",              # Node item is not ready to be processed yet.
    "pending",              # Item is ready to be processed, but is not in progress
    "in_progress",          # Item is being processed as we speak
    "interrupted",          # Item stopped during process (App shutdown, power failure)
    "retry",                # Item had a failure during 'act' of some sort and needs to retry
    "failure",              # Item failed to 'act'
    "finished",             # Item finished with no errors
    "finished_with_errors", # Item finished processing, but children failed to 'act'
    "paused",               # User has paused the processing of this item and children
    "cancelled",            # User or internal logic has cancelled the processing of this item
    "skipped",              # For non-failure reasons, the item was skipped
    "parent_failed",        # Parent failed before this node was able to be processed.
    "finalize_failed"]      # Indicates everything actually worked, except the 'finalize' call

ActResult = Literal[
    "success",
    "fail",
    "skip",         # Already acted (or other logic dictates no need)
    "no-act"]       # Node doesn't support act.

ProcessChildrenResult = Literal[
    "no_children",  # Node does not have children to process.
    "success",      # All children finished
    "partial",      # Some children finished
    "failure",      # No children finished
    "incomplete"]   # Some children have not been processed yet

ProcessResult = tuple[ActResult, ProcessChildrenResult]

@dataclass
class QueueNodeAbstract(ABC, DatabaseSerializableProtocol):

    root_id: int
    title: str
    node_type: str
    state: NodeState

    id: int | None = None
    parent_id: int | None = None

    queue_index: int = 0

    data_json: str | None = None
    current_task: str = ""
    has_acted: bool = False
    has_gathered_children: bool = False

    process_time_ms: int | None = None
    start_utc_ms: int | None = None
    updated_utc_ms: int | None = None
    end_utc_ms: int | None = None

    retry_count: int = 0
    retry_at_ms: int | None = None
    error_data: str | None = None

    children_total: int | None = None
    children_deps_pass: int = 0
    children_deps_fail: int = 0
    total_child_process_time_ms: int | None = None
    active_processes: int | None = None

    discrete_completion: float | None = None
    fractional_completion: float | None = None
    estimated_time_remaining_ms: int | None = None

    @classmethod
    @abstractmethod
    def data_type(cls) -> type[JsonSerializable]: ...

    @abstractmethod
    async def initialize(self) -> None:
        """
        Implementation specific initialization procedure. Setup access to
        API's, plugins and so on as needed.
        """
        ...

    @ abstractmethod
    async def cleanup(self) -> None:
        """
        Implementation-specific cleanup procedure. Use this to release any
        shared resources such as database connections, file handles and so on.
        """
        ...

ConcurrencyMode = Literal["sequential", "async-batch", "async-stream", "threaded"]

class SupportsChildrenAbstract(ABC):

    
    @classmethod
    def concurrency_mode(cls) -> ConcurrencyMode: 
        return "sequential"

    @abstractmethod
    async def process_children(self) -> ProcessChildrenResult: ...

    @abstractmethod
    async def _acquire_rate_lock(self) -> None:
        """Waits until the underlying rate limiting mechanism is free."""
        ...

    @abstractmethod
    async def _release_rate_lock(self) -> None:
        """
        Releases a slot/token/whatever into the rate limit mechanism, freeing it for
        other children.
        """
        ...


class SupportsActionAbstract(ABC):
    @abstractmethod
    async def act(self, parent: QueueNodeAbstract) -> ActResult: ...


@runtime_checkable
class SupportsGatherChildren(Protocol):
    """
    Indicates this node supports gathering NEW children during its processing cycle (as
    opposed to being create at initial time of pipeline execution). Generally paired
    with SupportsChildrenAbstract
    """
    async def gather_children(self) -> list[QueueNodeAbstract]:
        """Implementation specific."""
        ...


class SupportsRetryAbstract(ABC):

    @abstractmethod
    def retry_or_fail(self,  exception: Exception): ...


class QueueNodeContextProtocol(ContextBaseProtocol[QueueNodeAbstract], Protocol):

    async def __aenter__(self) -> Self: ...                     # type: ignore
    async def __aexit__(self, exc_type, exc_val, exc_tb): ...   # type: ignore

    async def create_dependency(self, node_id: int, depends_on_id: int) -> None:
        ...

    async def advance_children_state(self, parent_id: int | None, max_retries: int):
        """
        Determine which children of the parent have had their dependencies met
        or failed (if any) and advance them into the new state.
        """
        ...

    async def get_ready_children(self, parent_id: int | None, limit: int = 10) -> list[QueueNodeAbstract]:
        """Returns all children which are ready to start processing"""
        ...

    async def update_parent_stats(
            self,
            parent_id: int | None,
            child_process_time_ms: int,
            child_node_state: NodeState,
            active_processes: int) -> None:
        """Increments various columns on the parent in a thread-safe fashion"""
        ...

    async def fail_node_and_descendants(self, parent_id: int | None):
        """Sets every descendants node not already in an end state to 'parent_failure'"""
        ...

    async def calculate_child_queue_state(self, parent_id: int | None) -> ProcessChildrenResult:
        """
        Calculates the current status of child processing based on the child node states:
            - Is every single child node a success? return success
            - Is every single child node a failure? return failure
            - Is there a mixture of success/fail/other? return partial
            - Are there still nodes in non-end states? return incomplete
        """
        ...
