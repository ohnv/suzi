import json
from typing import Any, override
from textual import on, work
from textual.app import ComposeResult
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button
from textual.containers import Vertical

from ailine.common.store import StoreBase, StoreModel
from ailine.ui.generic.inputs import NvTextArea
from ailine.ui.generic.modals import SaveAsModal

class FileSavedAs(Message):
    def __init__(self, model: Any, new_file_name: str):
        super().__init__()
        self.model = model
        self.new_file_name = new_file_name


class SaveJsonFile(Widget):

    def __init__(self,
                 model: StoreModel,
                 store: StoreBase[Any],
                 file_name: str,
                 show_json: bool = False):
        super().__init__()
        self.model = model
        self.store = store
        self.file_name = file_name
        self.show_json = show_json
        self.classes = "h-100"

    @override
    def compose(self) -> ComposeResult:
        with Vertical(classes="h-100 v-gap-1"):

            with Vertical():
                yield Button("Save As",
                         id="save-as",
                         compact=True,
                         variant="warning",
                         classes="w-100 mv-0")

                if self.show_json:
                    yield NvTextArea(
                            json.dumps(self.model.to_dict(), indent=2),
                            id="transform-raw-json",
                            classes="raw-file-view",
                            soft_wrap=False,
                            disabled=True,
                            compact=True)

    @work(exclusive=True)
    @on(Button.Pressed, "#save-as")
    async def on_save_as_pressed(self) -> None:
        res = await self.app.push_screen_wait(SaveAsModal(self.file_name)) # type: ignore
        if res is None:
            return

        if not res.endswith(".json"):
            res += ".json"

        self.file_name = res
        clone = self.store.clone(self.model, self.file_name)
        _ = self.post_message(FileSavedAs(clone, self.file_name))
