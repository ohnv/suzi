from typing import override
from textual.app import ComposeResult
from textual.containers import Container
from textual.widgets import Label
from textual.reactive import Reactive, reactive

class NvProgressBar(Container):
    """
    Renders a progress bar with different styles for completed vs pending portions.
    """

    FILLED_CHAR: str = "▬"
    EMPTY_CHAR: str = "▬"
    UNKNOWN_CHAR: str = "╌"

    percent: Reactive[float | int | None] = reactive(0)
    complete: Label | None
    failed: Label | None
    incomplete: Label | None
    
    def __init__(self, percent: float | int | None = None, **kwargs):
        super().__init__(**kwargs)
        self.percent = percent
        self.complete = None
        self.failed = None
        self.incomplete = None
    
    @override
    def compose(self) -> ComposeResult:

        self.complete = Label("", classes="complete")
        self.failed = Label("", classes="failed")
        self.incomplete = Label("", classes="incomplete")

        yield self.complete;
        yield self.failed;
        yield self.incomplete;
    
    @override
    def _post_mount(self):
        self.update_bar()

    def on_resize(self) -> None:
        if self.is_mounted:
            self.update_bar()
    
    def watch_percent(self, new_value: int) -> None:
        """Called automatically when percent changes."""
        if self.is_mounted:
            self.update_bar()
    
    def update_bar(self) -> None:

        # TODO: Support 'success' + 'failed' portions
        # Render a different style of bar when progress is unknown.
        if self.percent is None:
            self.gen_bar(0, self.UNKNOWN_CHAR, self.UNKNOWN_CHAR) 
            return

        if self.percent < 0:
            self.percent = 0

        if self.percent > 100: 
            self.percent = 100

        self.gen_bar(int(self.percent), self.FILLED_CHAR, self.EMPTY_CHAR) 

    def gen_bar(self, percent: int,  filled_char: str, empty_char: str):
        if self.complete is None or self.incomplete is None:
            return

        width = self.size.width # Size of widget
        filled = int((percent / 100) * width)
        empty = width - filled

        self.complete.update(filled_char * filled)
        self.incomplete.update(empty_char * empty)
