from typing import Any, Protocol, override
from uuid import uuid4
from textual import work
from textual.app import ComposeResult
from textual.widgets import ListView, ListItem, Label
from textual.containers import VerticalScroll
from textual.binding import Binding

from ailine.common.echo import Echo
from ailine.common.services import Services
from ailine.common.store import StoreBase, StoreModel
from ailine.ui.generic.modals import OptionModal, SaveAsModal
from ailine.ui.generic.route import Route
from ailine.ui.generic.containers import BorderedContainer
from ailine.ui.widgets.mode_router import ModeRouter

class EditDataScreenProtocol(Protocol):
    def __init__(self, filename: str): ...

class ItemListOverview[T: StoreBase[Any], DT: StoreModel](Route):

    echo: Echo
    store: T
    model_type: type[DT]
    data: list[DT]

    _title: str
    _route: str

    _edit_screen_type: type[EditDataScreenProtocol]

    BINDINGS = [
        Binding("e", "edit_model", "Edit"),
        Binding("ctrl+a", "add_model", "New"),
        Binding("ctrl+r", "rename_model", "Rename"),
        Binding("ctrl+l", "clone_model", "Clone"),
        Binding("ctrl+d", "delete_model", "Delete")
    ]

    def __init__(self,
                 store: T,
                 model_type: type[DT],
                 title: str,
                 route_id: str,
                 edit_screen_type: type[EditDataScreenProtocol]):
        super().__init__()
        self.echo = Services.get(Echo)
        self.store = store
        self.model_type = model_type
        self.data = []
        self._title = title
        self._route = route_id
        self._edit_screen_type = edit_screen_type

    @property
    @override
    def title(self) -> str:
        return self._route

    @override
    def compose(self) -> ComposeResult:
        """Compose the item selection UI"""

        with BorderedContainer(title=self._title, subtitle=""):
            with VerticalScroll(classes="h-100"):
                yield ListView(id="data-item-list")

    def on_show(self) -> None:
        # Reload items when coming back into view
        item_list = self.query_one("#data-item-list", ListView)

        # Save current selection
        previous_index = item_list.index if item_list.index is not None else 0

        # Reload items
        self._load_folder()

        # Defer the restoration until after Textual has rendered
        def restore_selection():
            if len(item_list) > 0:
                item_list.index = min(previous_index, len(item_list) - 1)
            _ = item_list.focus()

        _ = self.call_after_refresh(restore_selection)

    def on_mount(self) -> None:
        # Initial load
        self._load_folder()
        item_list = self.query_one("#data-item-list", ListView)
        item_list.index = 0
        _ = item_list.focus()

    def _load_folder(self) -> None:
        """Load/reload the item list"""
        self.data = self.store.load_all()
        item_list = self.query_one("#data-item-list", ListView)

        # Clear existing items
        _ = item_list.clear()

        # Add item
        for item in self.data:
            _ = item_list.append(ListItem(Label(item.filename, markup=False)))

    @work
    async def action_add_model(self):
        res = await self.app.push_screen_wait( # type: ignore
            SaveAsModal("new item.json"))

        if res is None:
            return

        assert isinstance(res, str)
        if not res.endswith(".json"):
            res += ".json"

        new_item = self.model_type(str(uuid4()))
        self.store.save(new_item, res)
        self._load_folder()
        _ = self.post_message(
                ModeRouter.PushScreen(self._edit_screen_type(res)) # type: ignore
        )

    @work
    async def action_rename_model(self):
        selected = self.selected_item()
        if selected is None:
            self.notify("No item selected.")
            return

        new_filename = await self.app.push_screen_wait( # type: ignore
            SaveAsModal(selected.filename))

        if new_filename is None:
            return

        self.store.rename(selected.filename, new_filename)
        self._load_folder()

    @work
    async def action_clone_model(self):
        selected = self.selected_item()
        if selected is None:
            self.notify("No item selected.")
            return

        new_filename = await self.app.push_screen_wait( # type: ignore
            SaveAsModal(selected.filename))

        if new_filename is None:
            return

        # If a file with this name already exists, ask user if they would like to
        # overwrite it
        if self.store.already_exists(new_filename):
            overwrite = await self.app.push_screen_wait( # type: ignore
                OptionModal(
                    "Overwrite?",
                    "A file with that name already exists.",
                    ["OVERWRITE", "CANCEL"])
            )

            if overwrite == "CANCEL":
                return

        self.store.clone(selected, new_filename)
        self._load_folder()

    @work
    async def action_delete_model(self):
        selected = self.selected_item()
        if selected is None:
            return

        res = await self.app.push_screen_wait( # type: ignore
            OptionModal(
                "Are you sure?",
                "Deleting a file cannot be undone within the app.",
                ["DELETE", "CANCEL"])
        )

        if res == "CANCEL":
            return

        self.store.delete(selected.filename)

        # TODO: Surgically update instead of reloading entire folder.
        self._load_folder()

    def action_edit_model(self):

        selected = self.selected_item()
        if selected is not None:
            _ = self.post_message(ModeRouter.PushScreen(
                self._edit_screen_type(selected.filename)) # type: ignore
            )
        else:
            self.notify("No item selected.")

    def selected_item(self) -> DT | None:
        item_list = self.query_one("#data-item-list", ListView)
        if item_list.index is not None:
            selected = self.data[item_list.index]
            return selected

        self.notify("No item selected")
