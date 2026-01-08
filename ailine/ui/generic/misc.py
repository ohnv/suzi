from typing import override
from textual.widgets import Label

class NvRepeat(Label):
    """
    Repeats the supplied character as much as possible in the available width.
    """

    char: str
    
    def __init__(self, char: str, **kwargs):
        super().__init__(**kwargs)
        self.char = char

        assert len(self.char) == 1, "NvRepeat only supports single characters."
    
    @override
    def _post_mount(self):
        self.update_bar()

    def on_resize(self) -> None:
        if self.is_mounted:
            self.update_bar()
    
    def update_bar(self) -> None:
        width = self.size.width
        self.update(self.char[0] * width)
        
