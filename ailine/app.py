import asyncio
import shutil
import subprocess
from typing import final

import pyperclip
from textual import on
from textual.app import App
from textual.binding import Binding
from textual.widgets import Button

from ailine.common.channel import BroadcastMessage, Channel
from ailine.common.database import DatabaseManager
from ailine.common.services import Services
from ailine.core.action.models import TransformAction
from ailine.core.action.store import ActionStore
from ailine.core.pipeline.models import Pipeline
from ailine.core.pipeline.store import PipelineStore
from ailine.core.queue_node.master_node import MasterNode, MasterNodeSettings
from ailine.modules.action.edit_transform_screen import ActionMode, EditTransformScreen
from ailine.modules.execution.overview_route import ExecutionMode, ExecutionRoute
from ailine.modules.pipeline.edit_route import EditPipelineMode, EditPipelineRoute
from ailine.modules.settings.settings_screen import SettingsMode
from ailine.startup import cleanup_services, initialize_services
from ailine.ui.generic.item_list_overview import ItemListOverview


@final
class Ailine(App[object]):

    CSS_PATH = [
        "styles/reset.tcss",
        "styles/theme-utils.tcss",
        "styles/core.tcss",
        "styles/widgets.tcss"]

    BINDINGS = [
        Binding("ctrl+q", "quit", "Quit", show=True, priority=True),
        Binding("c", "cycle_tabs", "Cycle tabs"),
        Binding("ctrl+h", "copy_harlequin", "Launch harlequin"),
        # Binding("s", "open_settings", "Settings"),
    ]

    MODES = { # type: ignore
        "tab-run": lambda: ExecutionMode(ExecutionRoute()),

        "tab-pipelines": lambda: EditPipelineMode(
            ItemListOverview[PipelineStore, Pipeline](
                Services.get(PipelineStore),
                Pipeline,
                "Pipelines",
                "pipelines",
                EditPipelineRoute)),

        "tab-actions": lambda: ActionMode(
            ItemListOverview[ActionStore, TransformAction](
                Services.get(ActionStore),
                TransformAction,
                "Actions",
                "actions",
                EditTransformScreen)
        ),

        "tab-settings": lambda: SettingsMode(),
    }

    # Note: compose not needed, handled by 'MODES'

    _master_node: MasterNode
    _bg_loop: asyncio.Task[None]
    _initialized: bool
    _channel: Channel[BroadcastMessage[str]]

    def __init__(self):
        self._initialized = False

        super().__init__()
        self.title = "Suzi"

    async def on_mount(self):
        if not self._initialized:
            await initialize_services()
            settings = MasterNodeSettings(break_on_done=False, log_method="both")
            self._master_node = MasterNode(settings)
            self._bg_loop = asyncio.create_task(self._master_node.main_loop())
            self._channel = Services.get(Channel, "navigation")
            self._initialized = True

        self.theme = "dracula"
        await self.switch_mode("tab-run")

    async def on_unmount(self):
        await cleanup_services()

    @on(Button.Pressed, ".header-tabs-option")
    def on_button_click(self, event: Button.Pressed) -> None:
        """Handle clicks on button labels. Fires an event with the ID of the clicked button so parent can handle """
        # Note: This bubbles up from the CustomHeader - should make a TabClicked type.
        if event.button.id is not None:
            _ = self.switch_mode(event.button.id)
            self._channel.broadcast(BroadcastMessage("switch-mode", event.button.id))

    def action_cycle_tabs(self) -> None:
        """Cycle to the next mode, wrapping around to the start."""
        mode_ids = list(self.MODES.keys()) # type: ignore
        current_mode = self.current_mode

        # Find current mode and switch to next one
        if current_mode in mode_ids:
            current_index = mode_ids.index(current_mode)
            next_index = (current_index + 1) % len(mode_ids)
            next_mode = mode_ids[next_index]
        else:
            # Default to first mode if current mode not found
            next_mode = mode_ids[0]

        _ = self.switch_mode(next_mode)
        self._channel.broadcast(BroadcastMessage("switch-mode", next_mode))

    def action_copy_harlequin(self) -> None:

        # Check to see if harlequin is available. If not, show install instructions.
        if not shutil.which("harlequin"):
            self.notify(
                "harlequin is not installed. Visit https://harlequin.sh",
                severity="information")
            return

        # Launch harlequin with the currently provided database connection details.
        dbm = Services.get(DatabaseManager)
        path = dbm.sqlite_file
        cmd = ["harlequin", "-a", "sqlite", path, "--theme", "gruvbox"]
        pyperclip.copy(" ".join(cmd))
        with self.suspend():
            _ = subprocess.run(cmd)
