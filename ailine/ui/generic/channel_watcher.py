
from typing import Any, Literal, override

from textual.app import ComposeResult
from textual.containers import Container
from textual.events import Mount
from textual.widgets import Log

from ailine.common.channel import BroadcastMessage, Channel
from ailine.common.services import Services
from ailine.core.queue_node.queue_node import QueueNode

LogStyle = Literal["raw", "formatted"]

class ChannelWatcher(Container):
    """Renders a RichLog with the raw message output from logs"""

    _log_style: LogStyle
    _channel_id: str

    _process_channel: Channel[BroadcastMessage[QueueNode[object]]]
    _log: Log

    def __init__(self, channel_id: str, style: LogStyle = "formatted"):
        super().__init__()
        self.can_focus = False
        self.can_focus_children = False
        
        self._channel_id = channel_id
        self._log_style = style

        self._process_channel = Services.get(Channel, channel_id)
        self._process_channel.listen(self.log_broadcast)

    @override
    def compose(self) -> ComposeResult:
        self._log = Log(max_lines=1000, highlight=False, auto_scroll=True)
        with Container(classes="h-100 justify-center"):
            yield self._log
            
    def on_mount(self, event: Mount) -> None:
        self.call_after_refresh(self._load_initial_log)
    
    def _on_unmount(self) -> None:
        self._process_channel.switch_off(self.log_broadcast)
        return super()._on_unmount()
    
    def _load_initial_log(self):
        for bc in self._process_channel.history:
            self.log_broadcast(bc)
        
    def log_broadcast(self, sd: BroadcastMessage[QueueNode[Any]], *args: object, **kwargs: Any):
    
        if not self._is_mounted:
            return
        
        if self._log_style == "formatted":
            # Apply slight formatting to the broadcast. Uses more vertical space.
            dump = f"[start: {sd.type}]\n"

            dump += "content: "
            dump += f"{str(sd.data)}"

            # Print all positional arguments
            if len(args) > 0:
                dump += "args:\n"
                for arg in args:
                    dump += f"{str(arg)}\n"
            
            # Print all keyword arguments
            if len(kwargs) > 0:
                dump += "kwargs:\n"
                for key, value in kwargs.items():
                    dump += (f"{key}: {value}\n")

            dump += f"\n[end: {sd.type}]\n"
            self._log.write(dump)
        
        else:
            # Dump the contents of the log into a single line where possible.
            dump = f"{str(sd.data)}"

            # Print all positional arguments
            if len(args) > 0:
                dump += " | "
                for arg in args:
                    dump += f"{str(arg)},"
            
            # Print all keyword arguments
            if len(kwargs) > 0:
                dump += " | "
                for key, value in kwargs.items():
                    dump += (f"{key}: {value},")

            self._log.write(dump)
