from dataclasses import dataclass
from typing import Literal, cast, final, override

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.events import Resize
from textual.reactive import reactive
from textual.message import Message
from textual.widgets import ContentSwitcher, DataTable, Label, LoadingIndicator, Rule, Select
from textual.widgets.data_table import ColumnKey

from ailine.common.services import Services
from ailine.core.pipeline.models import ActionStep
from ailine.core.plugin_interface.datasource_provider_plugin import DataSourceItem
from ailine.core.plugin_manager import PluginManager

from ailine.ui.generic.containers import SectionContainer, SelectionPending
from ailine.ui.generic.route import DataChanged
from ailine.ui.shared.action.widgets import SourceConfigSettings

# TODO:
# - Get sort direction change hooked up


_LineState = Literal["included", "excluded", "selected"]


@dataclass
class _DataSourceItemLine:
    item: DataSourceItem
    state: _LineState


@final
class BatchSelectionList(Container):
    """
    Renders a list of items (provided) and allows you to select the start and end item
    to include within the batch for processing.

    Only raises events. Stateless. Refer to DataSourceSelection for state etc
    """

    @final
    class StartSelected(Message):
        def __init__(self, index: int):
            super().__init__()
            self.index = index

    @final
    class EndSelected(Message):
        def __init__(self, index: int):
            super().__init__()
            self.index = index

    class SelectAll(Message): ...

    BINDINGS = [
        Binding("s", "select_batch_start", "Select batch start"),
        Binding("d", "select_batch_end", "Select batch end"),
        Binding("ctrl+f", "select_all", "Select all")
    ]

    _selected_index: int | None = None
    _index_key: ColumnKey | None
    _value_key: ColumnKey | None

    def __init__(self):
        super().__init__()
        self.id = "batch-selection-table"
        self._index_key = None
        self._value_key = None

    @override
    def compose(self) -> ComposeResult:
        yield DataTable[str](
            show_header=False,  # No column headers needed
            zebra_stripes=False,
            cursor_type="row",
            classes="h-100"
        )

    def on_mount(self) -> None:
        table = self._data_table()
        self._index_key = table.add_column("", key="index_col", width=5)
        self._value_key = table.add_column("Value", key="value_col", width=None)
        self._update_column_widths(table, self.size.width)

    def _update_column_widths(self, table: DataTable[str], available_width: int) -> None:
        
        assert self._index_key and self._value_key

        fixed_width = 10        # First column
        separator_width = 1     # Between 2 columns
        growing_width = max(1, available_width - fixed_width - separator_width)

        # Set the widths directly on column objects
        table.columns[self._value_key].auto_width = False
        table.columns[self._value_key].width = growing_width
        _ = table.refresh()

    def on_resize(self, event: Resize) -> None:
        table = self._data_table()
        if len(table.columns) > 0:  # Ensure columns exist
            self._update_column_widths(table, event.size.width)

    def _data_table(self) -> DataTable[str]:
        return cast(DataTable[str], self.query_one(DataTable))

    async def clear_list(self) -> None:
        self._selected_index = None
        table = self._data_table()
        _ = table.clear()

    async def render_list(self, lines: list[_DataSourceItemLine], display_key: str) -> None:
        """Completely clears and re-renders the list."""
        table = self._data_table()
        _ = table.clear()

        digits = len(str(len(lines)))

        # The Rich Text doesn't allow you to use $styles directly in the markup, so we
        # need to retrieve first.
        style_excluded = "dim"
        style_included = "bold"
        style_selected = self.app.theme_variables["secondary"] # type: ignore

        for i, line in enumerate(lines):
            field_value = line.item.props.get(display_key)
            content_text = field_value.value[:30] if field_value else "? MISSING KEY ?"
            prefix = f"{str(i+1).zfill(digits)} "

            style = ""
            # Style based on state
            if line.state == "selected": 
                style = style_selected
            elif line.state == "included": 
                style = style_included
            elif line.state == "excluded": 
                style = style_excluded

            # Add both key and value columns
            styled_row = [
                Text(prefix, style=style),
                Text(content_text, style=style, justify="left")
            ]
            _ = table.add_row(*styled_row, key=str(int(i))) # type: ignore

        if self._selected_index is not None:
            table.move_cursor(row=self._selected_index)

    @on(DataTable.RowSelected)
    def on_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.row_key.value is None:
            self._selected_index = None
            return

        self._selected_index = int(event.row_key.value)

    def action_select_batch_start(self) -> None:
        if self._selected_index is not None:
            _ = self.post_message(BatchSelectionList.StartSelected(self._selected_index))

    def action_select_batch_end(self) -> None:
        if self._selected_index is not None:
            _ = self.post_message(BatchSelectionList.EndSelected(self._selected_index))

    def action_select_all(self) -> None:
        _ = self.post_message(BatchSelectionList.SelectAll())


@final
class BatchSettings(Vertical):

    class BatchSelectionChanged(Message): ...

    step = reactive(ActionStep())
    _items: list[DataSourceItem]
    _lines: list[_DataSourceItemLine]
    _selected_idx: int | None

    @property
    def display_select(self) -> Select[str]:
        return cast(Select[str], self.query_one("#display-key-select", Select))

    @property
    def sort_select(self) -> Select[str]:
        return cast(Select[str], self.query_one("#sort-key-select", Select))

    @property
    def batch_list(self) -> "BatchSelectionList":
        return self.query_one(BatchSelectionList)

    def display_key_or_default(self, item: DataSourceItem) -> str:
        return self.step.batch.display_key or item.props_list()[0].key

    def sort_key_or_default(self, item: DataSourceItem) -> str:
        return self.step.batch.sort_key or item.props_list()[0].key

    def __init__(self, step: ActionStep):
        super().__init__();
        self.step = step
        self._items = []
        self._lines = []
        self._selected_idx = None

    def on_mount(self):
        _ = self.call_after_refresh(self.update_batch_display_label)

    @override
    def compose(self) -> ComposeResult:
        with ContentSwitcher(initial="batch-load-indicator", classes="w-100 h-100"):
            yield LoadingIndicator(id="batch-load-indicator")
            yield SelectionPending(Label("Select Provider+Model"), id="batch-pending-label")
            with Container(id="batch-selection-list"):
                with Horizontal(classes="h-gap-1"):
                    with Vertical():
                        yield Label("Display key", classes="input-label")
                        yield Select([],
                                    id="display-key-select",
                                    compact=True,
                                    allow_blank=True)
                    with Vertical():
                        with Horizontal():
                            yield Label("Sort key", classes="input-label")
                            # yield Label("▲▼") # TODO: Implement this working
                        yield Select([],
                                        id="sort-key-select",
                                        compact=True,
                                        allow_blank=True)
                with Horizontal():
                    yield Label("Entire Batch",
                                id="batch-display-label",
                                classes="text-center mv-0")
                yield BatchSelectionList()

    def watch_step(self):
        if not self._is_mounted:
            return

        self.update_batch_display_label()

    ## Public API
    async def clear_all(self) -> None:
        """Nullifies all required inputs, items, and clears the rendered batch list"""
        await self._clear_key_fields()
        await self._clear_list()

    async def show_loading_icon(self) -> None:
        """
        Temporarily hides the batch list and displays an indeterminate load icon. Only
        a call to render_all or clear_all can show the list again.
        """
        self._set_loading_state(True)

    def show_selection_pending(self) -> None:
        self.query_one(ContentSwitcher).current = "batch-pending-label"

    @work(exclusive=True)
    async def render_all(self, items: list[DataSourceItem], display_key: str | None, sort_key: str | None) -> None:
        """
        Renders the given items with the currently selected key display/order settings.
        """
        # Capture state at start
        step = self.step

        if len(items) == 0:
            await self.clear_all()
            return

        # 1. Compute all data synchronously
        first_item = items[0]
        key_options = [(opt.key, opt.key) for opt in first_item.props_list()]

        effective_sort_key = sort_key or first_item.props_list()[0].key
        # effective_display_key = display_key or first_item.props_list()[0].key

        sorted_items = self._sort_items(items, effective_sort_key)
        processed_lines = self._process_lines(sorted_items, step)

        # 2. Check if still current before any UI updates
        if step is not self.step:
            print("Step changed during render_all, bailing out")
            return

        # 3. Apply all state + UI changes in 1 go
        self._items = sorted_items
        self._lines = processed_lines
        self._apply_key_fields_ui(key_options, display_key, sort_key)
        await self._render_list()

    # Event Handlers
    @on(Select.Changed, "#display-key-select")
    async def _on_display_key_changed(self, event: Select.Changed):
        """Re-renders the display list using the new display key"""
        if (self.step.batch.display_key == event.value or
           (self.step.batch.display_key == "" and event.value == Select.BLANK)):
            print("Display key: No need to update")
            return

        self.step.batch.display_key = cast(str, event.value) if event.value is not Select.BLANK else None
        await self._render_list()
        _ = self.post_message(DataChanged())

    @work(exclusive=True)
    @on(Select.Changed, "#sort-key-select")
    async def _on_sort_key_changed(self, event: Select.Changed):
        """Sorts the internal items array using the new key, and then re-renders"""
        # return # STILL CALLED - but leave commented out for now !!!
        if (self.step.batch.sort_key == event.value or
           (self.step.batch.sort_key == "" and event.value == Select.BLANK)):
            print("Sort key: No need to update")
            return

        self.step.batch.sort_key = cast(str, event.value) if event.value is not Select.BLANK else None
        _ = self.render_all(self._items, self.step.batch.display_key, self.step.batch.sort_key)
        _ = self.post_message(DataChanged())

    @on(BatchSelectionList.SelectAll)
    async def on_batch_select_all(self, event: BatchSelectionList.SelectAll):
        self.step.batch.start = None
        self.step.batch.end = None

        self._lines = self._process_lines(self._items, self.step)
        await self._render_list()
        _ = self.post_message(DataChanged())
        self.update_batch_display_label()

    @on(BatchSelectionList.StartSelected)
    async def on_batch_start_selected(self, event: BatchSelectionList.StartSelected):
        self.step.batch.set_range(event.index, self.step.batch.end, len(self._items))
        self._lines = self._process_lines(self._items, self.step)
        self.update_batch_display_label()
        await self._render_list()
        _ = self.post_message(DataChanged())
        self.update_batch_display_label()

    @on(BatchSelectionList.EndSelected)
    async def on_batch_end_selected(self, event: BatchSelectionList.EndSelected):
        self.step.batch.set_range(self.step.batch.start, event.index, len(self._items))
        self._lines = self._process_lines(self._items, self.step)
        self.update_batch_display_label()
        await self._render_list()
        _ = self.post_message(DataChanged())
        self.update_batch_display_label()

    ## Private API
    def update_batch_display_label(self) -> None:
        label = self.query_one("#batch-display-label", Label)

        if(self.step.batch.start is None and self.step.batch.end is None):
            label.update("Entire Batch")
            return

        start = "1" if self.step.batch.start is None else str(self.step.batch.start + 1)
        end = (str(len(self._items))
               if self.step.batch.end is None
               else str(self.step.batch.end + 1))

        label.update(f"{start} ⭢ {end}")

    async def _clear_key_fields(self) -> None:
        """Clears the key display, sort etc fields"""
        self.display_select.set_options([])
        self.display_select.clear()
        self.sort_select.set_options([])
        self.sort_select.clear()

    async def _clear_list(self) -> None:
        """Clears internally stored item data as well as the rendered item list"""
        self._items = []
        self._lines = []
        self._selected_idx = None
        await self.batch_list.clear_list()
        self._set_loading_state(False)

    async def _render_list(self) -> None:
        """
        Renders a list of all available data source items and their current status
        within the batch. If the current 'lines' list is empty, this will effectively
        'clear' the render list.
        """
        if not self.step.batch.source_provider_id or not self.step.batch.source_id:
            await self.batch_list.clear_list()
            self.show_selection_pending()
            return

        if len(self._items) == 0:
            print("_render_list: 0 items available, so clearing instead.")
            await self.batch_list.clear_list()
            return

        display_key = self.step.batch.display_key or self._items[0].props_list()[0].key
        await self.batch_list.render_list(self._lines, display_key)
        self._set_loading_state(False)

    def _process_lines(self, items: list[DataSourceItem], step: ActionStep) -> list[_DataSourceItemLine]:
        """Processes lines using explicit step reference - no self.step access!"""
        lines: list[_DataSourceItemLine] = []
        for idx, item in enumerate(items):
            if idx == self._selected_idx:
                state = "selected"
            else:
                state = self._state_at_index_for_step(idx, len(items), step)
            lines.append(_DataSourceItemLine(item, state))
        return lines


    def _sort_items(self, items: list[DataSourceItem], sort_key: str) -> list[DataSourceItem]:
        """Sorts items using the explicit sort_key - no self.step access!"""
        return sorted(
            items,
            key=lambda item: str(item.props.get(sort_key, item.props_list()[0]).value.lower() or "???")
        )

    def _state_at_index_for_step(self, index: int, total_items: int, step: ActionStep) -> _LineState:
        """Determines state using explicit step - no self.step access!"""
        return (
            "included" if step.batch.is_index_in_batch(index, total_items)
            else "excluded"
        )

    def _apply_key_fields_ui(
        self,
        key_options: list[tuple[str, str]],
        display_key: str | None,
        sort_key: str | None
    ) -> None:
        """Synchronously applies all key field UI state"""
        with self.display_select.prevent(Select.Changed):
            self.display_select.set_options(key_options)
            if display_key and display_key in {opt[1] for opt in key_options}:
                self.display_select.value = display_key
            else:
                self.display_select.value = Select.BLANK

        with self.sort_select.prevent(Select.Changed):
            self.sort_select.set_options(key_options)
            if sort_key and sort_key in {opt[1] for opt in key_options}:
                self.sort_select.value = sort_key
            else:
                self.sort_select.value = Select.BLANK

    def _set_loading_state(self, show: bool) -> None:
        if show:
            self.query_one(ContentSwitcher).current = "batch-load-indicator"
        else:
            self.query_one(ContentSwitcher).current = "batch-selection-list"


@final
class DataSourceAndBatchConfiguration(SectionContainer):
    """
    Configure:
    - Data Source Settings:
        - Source Provider (plugin)
        - Source 'model'
    - Batch Configuration:
        - Display and Sort Keys
        - Sort Direction
        - Start and End indices
    """

    step: reactive[ActionStep] = reactive[ActionStep](ActionStep)
    _plugin_manager: PluginManager

    def batch_settings(self) -> BatchSettings:
        return self.query_one(BatchSettings)

    def __init__(self, step: ActionStep):
        super().__init__(title="Data Config")
        self.step = step
        self._plugin_manager = Services.get(PluginManager)

        if step.action is None:
            self.disabled = True

    @override
    def compose(self) -> ComposeResult:
        with Vertical(classes="h-100"):
            yield SourceConfigSettings(self.step.batch, disabled=False)
            yield Rule(classes="mv-none")
            yield BatchSettings(self.step)

    async def on_mount(self) -> None:
        if self.step.action and self.step.batch.source_id:
            _ = self._render_source_selection()

    async def watch_step(self):
        if not self.is_mounted:
            return

        sfs = self.query_exactly_one(SourceConfigSettings)
        bs = self.query_exactly_one(BatchSettings)

        sfs.source_config = self.step.batch
        bs.step = self.step
        _ = self._render_source_selection()


    @on(SourceConfigSettings.SourceChanged)
    async def on_source_changed(self, event: SourceConfigSettings.SourceChanged):
        print("Source changed.")

        if not self.step.batch.source_provider_id or not self.step.batch.source_id:
            self._data_source_selection().show_selection_pending()
            return

        await self._data_source_selection().clear_all()

        if(event.source_id):
            _ = self._render_source_selection()

    @work(exclusive=True)
    async def _render_source_selection(self) -> None:
        """
        Retrieves items from the data source and uses them to render the data source
        selection widget
        """
        await self._data_source_selection().show_loading_icon()
        assert self.step
        if not self.step.batch.source_provider_id or not self.step.batch.source_id: # or self.step.batch.source_provider_id == "":
            self._data_source_selection().show_selection_pending()
            return

        provider_available = await self._plugin_manager.check_provider_available(self.step.batch)
        if not provider_available:
            # We rely on the "Provider Unavailable" + loading icon letting user know
            return

        source = await self._plugin_manager.get_data_source(self.step.batch)
        items = await source.get_all_items()
        _ = self._data_source_selection().render_all(
            items, self.step.batch.display_key, self.step.batch.sort_key)

    def _data_source_selection(self) -> BatchSettings:
        return self.query_one(BatchSettings)
