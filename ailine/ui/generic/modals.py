from textual import on
from textual.app import ComposeResult
from textual.widgets import Button, Label, ListView, ListItem, Static
from textual.containers import  Horizontal, VerticalScroll, Vertical, Container
from textual.screen import ModalScreen
from textual.binding import Binding

from typing import override
from ailine.common.utils import list_to_dict
from ailine.ui.generic.inputs import NvInput


class SaveAsModal(ModalScreen[str | None]):

    original_file: str
    new_file: str

    def __init__(self, original_file: str):
        super().__init__()
        self.original_file = original_file
        self.new_file = original_file

    def on_mount(self):
        container = self.query_exactly_one(".modal-dialog", Container)
        container.border_title = "Save as"

    @override
    def compose(self) -> ComposeResult:
        with Container(classes="modal-dialog small"):
            with Vertical(classes="v-gap-1 h-100 justify-center"):
                yield Label("New file name",
                            classes="text-center w-100")
                yield NvInput(value=self.new_file,
                            id="file-input",
                            compact=True,
                            classes="w-100")
                yield Button("Save",
                             id="save-btn",
                             compact=True,
                             variant="primary",
                             classes="w-100")
                yield Button("Cancel",
                             id="cancel-btn",
                             compact=True,
                             variant="warning",
                             classes="w-100")

    @on(Button.Pressed, "#save-btn")
    def on_save_pressed(self) -> None:
        input_widget = self.query_one("#file-input", NvInput)

        if input_widget.value == self.original_file:
            self.notify("Choose a different file name to save as!",
                        severity="warning")
            return

        _ = self.dismiss(input_widget.value)


    @on(Button.Pressed, "#cancel-btn")
    def on_cancel_pressed(self) -> None:
        _ = self.dismiss(None)


class SelectItemModal(ModalScreen[object]):
    """
    Generic modal which allows you to select an item from a provided list.
    """

    BINDINGS = [
        Binding("escape", "exit_modal"),
    ]

    items: list[object]
    items_dict: dict[str, object]

    def __init__(self, prompt: str, items: list[object], key: str | None):
        """
        Renders a list of items in a popup modal. After selecting an item, will
        return that. If you provide a list of objects, you must also provide a
        key - this will be used as the 'id' of each item. If you provide a list
        of strings or numbers, set 'key' as None to simply return the selected
        str | int | etc.

        Args:
            prompt: The text prompt to display to the user.
            items: A list of items to choose from. Can be any type of object.
            key: Optional attribute name to use as the dictionary key when
                 converting the items list. When 'None', item value will be used
                 instead (ensure unique in this case!)
        """
        super().__init__()
        self.prompt = prompt
        self.items = items
        self.key = key
        self.id = "select_item_modal"

        if key is not None:
            self.items_dict = list_to_dict(key, self.items)

    @override
    def compose(self) -> ComposeResult:
        with Container(classes="modal-dialog"):

            # Label + List Select
            with VerticalScroll(classes="bordered"):
                yield ListView(id="item-list")

            # Select Btn - Closes Modal and returns key of data source
            with Container(classes="justify-center"):
                yield Button("SELECT", variant="primary", flat=True)

    def on_mount(self) -> None:
        """Load data sources when the screen is mounted"""
        self.load_data_sources()
        container = self.query_one(Container)
        container.border_title = self.prompt
        lv = self.query_one(ListView)
        lv.index = 0
        _ = lv.focus()

    def load_data_sources(self) -> None:
        try:
            deck_list = self.query_one("#item-list", ListView)

            for item in self.items:
                if self.key is not None:
                    deck_list.append(ListItem(Label(getattr(item, self.key), markup=False, name=str(getattr(item, self.key)))))
                else:
                    deck_list.append(ListItem(Label(item, name=item, markup=False)))

        except Exception as e:
            self.app.notify(f"Error loading data sources: {str(e)}", severity="error") # type: ignore

    @on(Button.Pressed)
    def select_data_source(self) -> None:
        """Handle Next button click"""
        item_list = self.query_one("#item-list", ListView)

        if item_list.index is not None and item_list.highlighted_child:
            selected = item_list.highlighted_child

            if selected.children and selected.children[0]:
                selected_id = selected.children[0].name
                assert selected_id is not None

                if self.key is None:
                    _ = self.dismiss(selected_id)
                else:
                    item = self.items_dict.get(selected_id)
                    _ = self.dismiss(item)

                _ = self.dismiss(selected_id)
        else:
            self.app.notify("Please make a selection first.", severity="warning") # type: ignore

    def action_exit_modal(self) -> None:
        _ = self.dismiss(None)


class OptionModal(ModalScreen[str | None]):
    """A modal that presents options as horizontal buttons."""

    def __init__(
        self,
        title: str,
        description: str,
        options: list[str]
    ):
        super().__init__()
        self.modal_title = title
        self.description = description
        self.options = options

    def on_mount(self):
        container = self.query_exactly_one(".modal-dialog", Container)
        container.border_title = self.modal_title

    @override
    def compose(self) -> ComposeResult:
        with Container(classes="modal-dialog small"):
            with Vertical(classes="v-gap-1 h-100"):
                # Description
                yield Static(
                    self.description,
                    classes="text-center"
                )

                # Horizontal option buttons
                with Horizontal(classes="h-gap-1 justify-center dock-low"):
                    for option in self.options:
                        yield Button(
                            option,
                            classes="option-btn",
                            variant="default",
                            # flat=True,
                            compact=True,
                        )

    @on(Button.Pressed, ".option-btn")
    def on_option_pressed(self, event: Button.Pressed) -> None:
        # Return the label of the pressed button
        _ = self.dismiss(str(event.button.label))


class EnterTitleModal(ModalScreen[str]):

    description: str
    item_title: str
    original_title: str

    def __init__(self, description: str, title: str = ""):
        super().__init__()
        self.description = description
        self.item_title = title
        self.original_title = title

    def on_mount(self):
        container = self.query_exactly_one(".modal-dialog", Container)
        container.border_title = "Save as"

    @override
    def compose(self) -> ComposeResult:
        with Container(classes="modal-dialog small"):
            with Vertical(classes="v-gap-1 h-100 justify-center"):
                yield Static(self.description,
                            classes="text-center w-100")
                yield NvInput(value=self.item_title,
                              compact=True,
                              classes="w-100")
                yield Button("OK",
                             id="save-btn",
                             compact=True,
                             variant="primary",
                             classes="w-100")
                yield Button("CANCEL",
                             id="cancel-btn",
                             compact=True,
                             variant="warning",
                             classes="w-100")

    @on(Button.Pressed, "#save-btn")
    def on_save_pressed(self) -> None:
        input_widget = self.query_one(NvInput)
        _ = self.dismiss(input_widget.value or self.original_title)

    @on(Button.Pressed, "#cancel-btn")
    def on_cancel_pressed(self) -> None:
        _ = self.dismiss(None)
