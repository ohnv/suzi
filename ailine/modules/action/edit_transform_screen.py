import json
from typing import final, override

from pydantic.main import BaseModel
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Grid, Vertical, VerticalScroll
from textual.events import Mount
from textual.widget import Widget
from textual.widgets import Collapsible, Label, Rule, TextArea

from ailine.common.services import Services
from ailine.common.store import StoreBase, StoreModel
from ailine.common.utils import debounce
from ailine.core.action.models import SourceConfig, TransformAction
from ailine.core.action.store import ActionStore
from ailine.core.plugin_interface.transform_provider_plugin import (
    TransformProviderPlugin,
)
from ailine.core.plugin_manager import PluginManager
from ailine.ui.generic.containers import BorderedContainer
from ailine.ui.generic.distinct_mode import DistinctMode
from ailine.ui.generic.inputs import NvTextArea
from ailine.ui.generic.route import DataChanged, Route
from ailine.ui.generic.save_file import FileSavedAs, SaveJsonFile
from ailine.ui.shared.action.widgets import (
    SourceConfigSettings,
    TransformInstructionSettings,
    TransformInstructionTextArea,
    TransformProviderSettings,
)
from ailine.ui.widgets.mode_router import ModeRouter


class ActionMode(DistinctMode):
    CSS_PATH = "action.tcss"
    AUTO_FOCUS = "#pipeline-step-list"

    def __init__(self, contents: Widget):
        super().__init__("tab-actions", contents)


class EditTransformScreen(Route):

    BINDINGS = [
        Binding("`", "go_back", "Go back", priority=True),
    ]

    filename: str
    transform: TransformAction | None
    transform_store: ActionStore
    transform_providers: dict[str, TransformProviderPlugin[BaseModel]]

    def __init__(self, filename: str):
        super().__init__()
        self.filename = filename
        self.transform = None
        self.transform_store = Services.get(ActionStore)
        self.transform_providers = Services.get(PluginManager).transform_providers

    @override
    def _on_mount(self, event: Mount) -> None:
        _ = self.run_worker(self._load_transform(), exclusive=True)

    @property
    @override
    def title(self) -> str:
        return "edit-transform"

    @override
    def compose(self) -> ComposeResult:
        with Grid(id="edit-transform-grid"):
            yield Label("Loading...")

    async def _load_transform(self) -> None:
        res = self.transform_store.load(self.filename)
        if res is None:
            self.notify("Failed to load Transform file.", severity="error")
            return

        self.transform = res
        self._build_ui()

    def action_go_back(self):
        _ = self.post_message(ModeRouter.Pop())

    def _build_ui(self) -> None:
        if self.transform is None:
            return

        grid = self.query_exactly_one("#edit-transform-grid", Grid)
        _ = grid.remove_children()
        _ = grid.mount(
            PreviewDataSource(self.transform.preview_source),
            TransformProviderContainer(self.transform),
            FileRawSettings(self.transform, self.transform_store),
            InstructionSettings(self.transform).focus()
        )

    @on(FileSavedAs)
    def on_file_saved_as_received(self, event: FileSavedAs) -> None:
        self.filename = event.new_file_name

    @on(DataChanged)
    def on_data_changed_received(self) -> None:
        _ = self.run_worker(self._save_file())
        self.refresh_ui()

    def refresh_ui(self) -> None:
        if self.transform is None:
            return

        # Update raw file display directly.
        raw_file = self.screen.query_exactly_one("#transform-raw-json", TextArea)
        raw_file.text = json.dumps(self.transform.to_dict(), indent=2)

    @debounce(0.25)
    async def _save_file(self) -> None:
        if self.transform is None:
            return

        self.transform_store.save(self.transform, self.filename)


class PreviewDataSource(BorderedContainer):

    # TODO: Allow the user to change which index to preview (currently locked at 0)
    _source: SourceConfig
    _plugin_manager: PluginManager

    def __init__(self, source: SourceConfig):
        super().__init__(title="Preview Source")
        self._source = source
        self._plugin_manager = Services.get(PluginManager)

    def on_mount(self):
        _ = self.call_after_refresh(self._populate_fields)

    @override
    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="v-gap-1"):
            yield SourceConfigSettings(self._source)

            yield Rule(classes="padded")

            # After load, displays an expandable list of fields along with an example
            # Essentially just to help users see the shape & type of data they have to
            # work with this for this specific data source.
            yield Vertical(id="data-source-fields", classes="h-auto")

    @on(SourceConfigSettings.SourceProviderChanged)
    def on_provider_changed(self):
        _ = self._populate_fields()

    @on(SourceConfigSettings.SourceChanged)
    def on_model_selected(self):
        _ = self._populate_fields()

    @work(exclusive=True)
    async def _populate_fields(self):

        container = self.query_exactly_one("#data-source-fields", Vertical)
        if self._source.source_provider_id and self._source.source_id:

            try:
                source = await self._plugin_manager.get_data_source(self._source)
                fields = await source.get_fields()
                item = await source.get_item_at_index(0)
            except Exception as ex:
                self.notify(str(ex))
                self.notify("Unable to retrieve data source.")
                return

            await container.remove_children()
            for field in fields:
                item_field_value = item.props.get(field)
                actual_value = item_field_value.value if item_field_value else ""
                await container.mount(
                    Collapsible(
                        NvTextArea.code_editor(
                            actual_value,
                            language="html",
                            disabled=True,
                            soft_wrap=True,
                            classes="h-auto"),
                            title=field
                    )
                )
        else:
            await container.remove_children()


class TransformProviderContainer(BorderedContainer):

    transform: TransformAction

    def __init__(self, transform: TransformAction):
        super().__init__(title="Provider Settings")
        self.id: str = "provider"
        self.transform = transform
        self.classes: str ="h-100"

    @override
    def compose(self) -> ComposeResult:
        yield TransformProviderSettings(self.transform)


@final
class FileRawSettings[T: StoreModel](BorderedContainer):

    model: T
    store: StoreBase[StoreModel]

    def __init__(self, model: T, store: StoreBase[StoreModel]):
        super().__init__(title=f"{model.filename}")
        self.id: str = "file-raw"
        self.model = model
        self.store = store

    @override
    def compose(self) -> ComposeResult:
        yield SaveJsonFile(self.model,
                           self.store,
                           self.model.filename,
                           show_json=True);

    @on(FileSavedAs)
    def on_file_saved_as_received(self, event: FileSavedAs) -> None:
        # Update our UI if save-as was used.
        self.model.filename = event.new_file_name
        self.border_title = f"{self.model.filename}"


@final
class InstructionSettings(BorderedContainer):

    def __init__(self, transform: TransformAction):
        super().__init__(title="Transform")
        self.id = "transform"
        self.transform = transform

    @override
    def compose(self) -> ComposeResult:
        with Vertical():
            yield TransformInstructionSettings(self.transform)
            with Container(classes="h-100"):
                yield TransformInstructionTextArea(self.transform)
