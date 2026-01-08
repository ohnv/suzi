from textual.containers import Container
from textual.widget import Widget

class BorderedContainer(Container):
    """
    Simple bordered container with basic styling and support for title and 
    subtitle fields.
    """

    SCOPED_CSS = True
    DEFAULT_CSS = """

        BorderedContainer {
            height: auto;
            border: solid $accent 25% round;
            padding: 0 1;
            border-title-align: right;
        }

        BorderedContainer:focus-within {
            border: solid $accent round;
        }
    """
    
    border_title: str | None
    border_subtitle: str | None

    def __init__(
        self,
        *children: Widget,
        id: str | None = None,
        title: str | None = None,
        subtitle: str | None = None
    ) -> None:
        super().__init__(*children, id=id)
        self.border_title = title
        self.border_subtitle = subtitle
        self.can_focus: bool = True


class SectionContainer(Container):
    """
    Container with no border but a slightly-lightened background and 
    left-aligned title. Used for grouping related content within a 
    BorderedContainer.
    """

    def __init__(
        self,
        *children: Widget,
        id: str | None = None,
        title: str | None = None,
        subtitle: str | None = None,
        disabled: bool = False,
        classes: str = ""
    ) -> None:
        super().__init__(*children, id=id, disabled=disabled, classes=classes)
        self.border_title = title
        self.border_subtitle = subtitle
        self.can_focus = True


class SelectionPending(Container):
    """
    Renders a container with a hatched (//////) background and a centrally rendered 
    message asking the user to make a selection before data will be show
    """
    def __init__(
        self,
        *children: Widget,
        id: str | None = None,
        title: str | None = None,
        subtitle: str | None = None,
        disabled: bool = False,
        classes: str = ""
    ) -> None:
        super().__init__(*children, id=id, disabled=disabled, classes=classes)
        self.border_title = title
        self.border_subtitle = subtitle
        self.can_focus = True