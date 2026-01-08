from typing import final, override
from textual import on
from textual.app import ComposeResult
from textual.containers import Container, VerticalScroll
from textual.events import Focus
from textual.message import Message
from textual.widgets import ContentSwitcher, Label, Static
from ailine.core.run.models import QueueNodeProcessState
from ailine.modules.execution.shared import NodeStatusLabel
from ailine.ui.generic.containers import SelectionPending
from ailine.ui.generic.keyed_container import KeyedContainer
from ailine.ui.generic.progress_bar import NvProgressBar

@final
class ExecutionListItem(Container):
    """
    Renders an Execution in (roughly) the following style:
    ```
    ╭─────────────────────────╮
    │ Generate Translations   │
    │ ▶ running               │
    │                         │
    │ ██████████░░░░░░░░░░░░░ │
    ╰─────────────────────────╯
    ```
    """
    class Selected(Message):
        item: QueueNodeProcessState | None
        def __init__(self, execution: QueueNodeProcessState | None):
            self.item = execution
            super().__init__()

    _selected: bool
    node_process_state: QueueNodeProcessState

    def __init__(self, execution: QueueNodeProcessState):
        super().__init__()
        self.node_process_state = execution
        self._selected = False
        self.can_focus = True

    @override
    def compose(self) -> ComposeResult:
        yield Label(self.node_process_state.title, markup=False)
        yield NodeStatusLabel(self.node_process_state.state)
        yield Static(" ")
        yield NvProgressBar(self.node_process_state.fractional_completion)
        
    @property
    def selected(self) -> bool:
        return self._selected
    
    @selected.setter
    def selected(self, value: bool):
        self._selected = value
        if value:
            _ = self.add_class("selected")
        else:
            _ = self.remove_class("selected")

    @override
    def _on_focus(self, event: Focus):
        self._selected = True
        _ = event.stop()
        _ =self.post_message(self.Selected(self.node_process_state))


    def on_click(self):
        self.selected = True
        _ = self.post_message(self.Selected(self.node_process_state))
    
    def update_data(self, data: QueueNodeProcessState) -> None:
        if self.node_process_state.fractional_completion != data.fractional_completion:
            self.query_exactly_one(NvProgressBar).percent = data.fractional_completion

        if self.node_process_state.state != data.state:
            self.query_exactly_one(NodeStatusLabel).state = data.state

        self.node_process_state = data


class ExecutionList(Container):
    """
    Renders a fairly simple list of Executions with some basic info such as overall
    completion, current state, and title. Selecting an item from this list will raise
    an ExecutionListItem.Selected message.
    """
    _selected_item: QueueNodeProcessState | None

    @property
    def selected_item(self) -> QueueNodeProcessState | None:
        return self._selected_item
    
    @selected_item.setter
    def selected_item(self, value: QueueNodeProcessState | None) -> None:
        self._selected_item = value
        self.select_item(value)

    def __init__(self):
        super().__init__()
        self._selected_item = None

    @override
    def compose(self) -> ComposeResult:
        yield ContentSwitcher(
            SelectionPending(Label("No current runs."), id="execution-list-pending"),
            VerticalScroll(
                KeyedContainer[QueueNodeProcessState, ExecutionListItem](
                    key_func=lambda x: x.id,
                    widget_factory=ExecutionListItem,
                ),
                id="execution-list-ready",),
            initial="execution-list-pending"
        )

    async def render_items(self, new_data_list: list[QueueNodeProcessState]):
        switcher = self.query_exactly_one(ContentSwitcher)
        
        if len(new_data_list) == 0:
            switcher.current = "execution-list-pending"
            return
        
        kc = self.query_exactly_one(KeyedContainer) # type: ignore
        await kc.update(new_data_list)              # type: ignore
        switcher.current = "execution-list-ready"
        
        # Handle selection state separately
        self._update_selection()
    
    def _update_selection(self):
        for item in self.query(ExecutionListItem):
            is_selected = (
                self._selected_item is not None 
                and item.node_process_state.id == self._selected_item.id
            )
            item.selected = is_selected

    @on(ExecutionListItem.Selected)
    def on_item_selected(self, event: ExecutionListItem.Selected) -> None:
        self.select_item(event.item)
        
    def select_item(self, selected_item: QueueNodeProcessState | None):
        # Remove 'selected' class from the currently selected step
        list_items = list(self.query(ExecutionListItem))
        for list_item in list_items:
            list_item.selected = False

        # Return if no item is currently selected
        self._selected_item = selected_item
        if selected_item is None:
            return
        
        # Find matching item in list and select it.
        now_selected = next((item for item in list_items 
            if item.node_process_state.id == selected_item.id), None)
        if now_selected is None:
            return
        
        now_selected.selected = True # triggers highlight

 