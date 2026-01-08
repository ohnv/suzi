from typing import override

from textual.app import ComposeResult
from textual.containers import Container
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Footer

from ailine.common.channel import BroadcastMessage, Channel
from ailine.common.services import Services
from ailine.ui.widgets.custom_header import CustomHeader
from ailine.ui.widgets.mode_router import ModeRouter


class DistinctMode(Screen[object]):
    """
    Think of this as the 'base class' used for the primary MODES within the App.
    Provides a 'ModeRouter' as well as some default padding and UI components
    which we want all MODES to implement.
    """
    channel: Channel[BroadcastMessage[str]]

    def __init__(self, tab_id: str, contents: Widget):
        super().__init__()
        self.tab_id: str = tab_id
        self.contents: Widget = contents
        self.channel = Services.get(Channel, "navigation")

    @override
    def compose(self) -> ComposeResult:
        """Create child widgets for the app"""
        with ModeRouter():
            with Container(id="app-padding"):
                yield CustomHeader(self.tab_id)
                with Container(id="screen-content", classes="tab-content"):
                    yield self.contents
            yield Footer()

