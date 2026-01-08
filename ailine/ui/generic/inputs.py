from typing import final
from textual.binding import Binding
from textual.widgets import Input, TextArea

@final
class NvInput(Input):
    """
    This is a standard 'Input' Widget that allows you to unfocus with esc.
    
    Still reacts to standard Input.Changed events etc (though you may need to
    explicitly target the ID)
    """

    BINDINGS = [
        Binding("escape", "blur", "Dismiss input"),
    ]

    def action_blur(self) -> None:
        _ = self.blur()

@final
class NvTextArea(TextArea):
    """
    This is a standard 'TextArea' Widget that allows you to unfocus with esc.

    Still reacts to standard Input.Changed events etc (though you may need to
    explicitly target the ID)
    """

    BINDINGS = [
        Binding("escape", "blur", "Dismiss input"),
    ]

    def action_blur(self) -> None:
        _ = self.blur()