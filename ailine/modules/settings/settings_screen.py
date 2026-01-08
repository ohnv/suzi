from textual.app import ComposeResult
from textual.widgets import Label
from textual.containers import  Container, VerticalScroll

from ailine.ui.generic.channel_watcher import ChannelWatcher
from ailine.ui.generic.distinct_mode import DistinctMode
from ailine.ui.generic.route import Route
from ailine.ui.generic.containers import BorderedContainer

class SettingsMode(DistinctMode):
    CSS_PATH = "settings.tcss"

    def __init__(self):
        contents = SettingsScreen()
        super().__init__("tab-settings", contents)


class SettingsScreen(Route):
    """"""

    def __init__(self):
        super().__init__()

    @property
    def title(self) -> str:
        return "settings"

    def compose(self) -> ComposeResult:
        
        with BorderedContainer(title="Settings"):
            with VerticalScroll(classes="settings-todo"):
                yield Label("The settings UI is currently not implemented. You can modify the settings for plugins by editing the app_settings.json file directly.", 
                            classes="label")
            with Container(classes="plugin-broadcast-log"):
                yield Label("Raw Plugin broadcast log:", classes="label")
                yield ChannelWatcher("plugins", "raw")

    def on_mount(self) -> None:
        """Load settings from file"""
        pass