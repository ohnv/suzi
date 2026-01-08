from textual.reactive import Reactive, reactive
from textual.widgets import Label

from ailine.core.queue_node.protocols import NodeState

STATES: dict[NodeState, tuple[str, str, str]] = {
    "waiting": ("⧗", "waiting", "status waiting"),
    "pending": ("○", "pending", "status pending"),
    "in_progress": ("▶", "running", "status in_progress"),
    "interrupted": ("⏸", "interrupted", "status interrupted"),
    "retry": ("↻", "retry", "status retry"),
    "failure": ("✗", "failed", "status failed"),
    "finished": ("✓", "done", "status finished"),    
    "finished_with_errors": ("⚠", "partial", "status partial"),
    "paused": ("⏸", "paused", "status paused"),
    "cancelled": ("⊗", "cancelled", "status cancelled"),
    "skipped": ("⊘", "skipped", "status skipped"),
    #"archived": ("▣ archived", "status archived"),
}

class NodeStatusSymbol(Label):
    """Renders the corresponding symbol for the given state."""
    state: Reactive[NodeState] = reactive[NodeState]("pending")

    def __init__(self, state: NodeState):
        super().__init__()
        self.state = state
        
    def watch_state(self) -> None:
        self.update_state_display()

    def update_state_display(self):
        state = self.state
        symbol, _, classes = STATES.get(state, ("◌", "unknown", "status unknown"))
        self.update(symbol)
        self.classes: str = classes

class NodeStatusLabel(Label):
    """
    Renders a node status label with text in the following style:
    ```
    ○ pending
    ▶ running
    etc
    ```
    """

    state: Reactive[NodeState] = reactive[NodeState]("pending")

    def __init__(self, state: NodeState):
        super().__init__()
        self.state = state
        
    def watch_state(self) -> None:
        self.update_state_display()

    def update_state_display(self):
        state = self.state
        symbol, text, classes = STATES.get(state, ("◌", "unknown", "status unknown"))
        self.update(f"{symbol} {text}")
        self.classes: str = classes