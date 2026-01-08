from typing import final, override
from textual.app import ComposeResult
from textual.widgets import Label, Button
from textual.containers import Container, Horizontal

# TODO: Pull version number from somewhere (currently hardcoded)
@final
class RouteDisplay(Label):

    def __init__(self):
        super().__init__()
        self.classes = "path"

@final
class CustomHeader(Container):

    def __init__(self, highlight_id: str):
        super().__init__()
        self.classes = "h-auto"
        self.can_focus = False
        self.highlight_id = highlight_id

    @override
    def compose(self) -> ComposeResult:

            with Horizontal():
                yield Label("↓ suzi", classes="title")
                yield RouteDisplay()

            with Horizontal(classes="header-tabs"):

                run = Button("Run",
                             id="tab-run",
                             classes="header-tabs-option",
                             flat=True)

                pipelines = Button("Pipelines",
                                    id="tab-pipelines",
                                    classes="header-tabs-option",
                                    flat=True)

                actions = Button("Actions",
                                    id="tab-actions",
                                    classes="header-tabs-option",
                                    flat=True)

                settings = Button("Settings",
                                  id="tab-settings",
                                  classes="header-tabs-option",
                                  flat=True)

                run.can_focus = False
                pipelines.can_focus = False
                actions.can_focus = False
                settings.can_focus = False
                yield run
                yield pipelines
                yield actions
                yield settings
                yield Label("0.0.1.0", classes="version")

    def on_mount(self):
        self.highlight_tab(self.highlight_id)

    def highlight_tab(self, id: str):
        # Remove active class from all header tabs
        for button in self.query(".header-tabs Button"):
            _ = button.remove_class("active")
            _ = button.add_class("inactive")
            _ = button.blur()

        # Highlight given tab
        self.highlight_id = id
        active_tab = self.query_one("#" + self.highlight_id, Button)
        _ = active_tab.remove_class("inactive")
        _ = active_tab.add_class("active")
        _ = active_tab.blur()
