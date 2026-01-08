from typing import final
from textual.widget import Widget
from textual.message import Message
from textual.containers import Container

from ailine.ui.generic.route import Route
from ailine.ui.widgets.custom_header import RouteDisplay

@final
class ModeRouter(Container):
    """
    Provides a per-mode router. Intercepts messages sent from child widgets and
    navigates as required.

    Implements it's own (basic) screen stack, hiding and displaying widgets as
    required to simulate changing routes. One of the benefits of this method is
    that as the Widgets are not un/mounted, each screen keeps its prior state
    when 'pop'ed into.
    """

    @final
    class SwitchScreen(Message):
        def __init__(self, page: Route):
            super().__init__()
            self.page = page
            self.type = type

    @final
    class PushScreen(Message):
        def __init__(self, page: Route):
            super().__init__()
            self.page = page
            self.type = type

    class Pop(Message):
        def __init__(self):
            super().__init__()
   
    # No need to record 'PopScreen' - it will entail removing last element
    stack: list[SwitchScreen | PushScreen]

    def __init__(
        self,
        *children: Widget
    ) -> None:
        super().__init__(*children, id="navigation-router")
        self.stack = []

    def on_mount(self):
        # Add the initial (supplied) Widget into our stack and records its
        # existence in our tracked stack.
        screen_content = self.query_one("#screen-content", Widget)
        if len(screen_content.children) != 1:
            print("ERROR: MUST SUPPLY _ONE_ CHILD TO ModeRouter!")
            return
        
        child = screen_content.children[0]
        if not isinstance(child, Route):
            print("ERROR: All navigation types using ModeRouter must inherit from 'Route'")
            return

        self.stack.append(ModeRouter.PushScreen(child))
        self.update_path()

    def on_mode_router_push_screen(self, message: PushScreen) -> None:
        self._handle_push_or_switch(message)
    
    def on_mode_router_switch_screen(self, message: SwitchScreen) -> None:
        self._handle_push_or_switch(message)

    def on_mode_router_pop(self, message: Pop) -> None:

        # Ensure we still have stack to pop off
        if len(self.stack) == 0:
            self.notify("NAVIGATION ERROR: Cannot 'pop' as stack is empty!")
            print("Error: Cannot pop as stack is empty!")
            return
            
        # Remove our most recent screen from the stack
        screen_content = self.query_one("#screen-content", Widget)
        _ = screen_content.remove_children([self.stack[-1].page])

        # Re-display the (now) highest item on the stack
        _ = self.stack.pop();
        self.stack[-1].page.display = True
        _ = self.stack[-1].page.focus()
        self.update_path()

    def _handle_push_or_switch(self, message: PushScreen | SwitchScreen) -> None:
        # Hide most recent item on the stack
        self.stack[-1].page.display = False;

        # Add incoming page to stack and mount to screen.
        self.stack.append(message)
        screen_content = self.query_one("#screen-content", Widget)
        _ = screen_content.mount(message.page)
        _ = message.page.focus()
        self.update_path()

    def update_path(self) -> None:
        """
        Uses current stack to determine current path. Works backwards, as 
        certain navigation types essentially "reset" the entire stack
        """
        route_display = self.screen.query_exactly_one(RouteDisplay)
        route_display.update(self._determine_path())
    
    def _determine_path(self) -> str:
        """
        Uses current stack to determine current path.
        - Push adds a new segment to the path
        - Switch replaces the last segment
        - Modal is ignored (as modals overlay and don't affect the visible path)
        """
        path_segments: list[str] = []
        
        for item in self.stack:
            if isinstance(item, ModeRouter.PushScreen):
                # Push adds a new segment to the path
                path_segments.append(item.page.title)
            else:
                # Switch replaces the last segment at the current level
                if path_segments:
                    path_segments[-1] = item.page.title
                else:
                    # If no segments yet (shouldn't normally happen), just add it
                    path_segments.append(item.page.title)

            # ShowModal is ignored - modals don't affect the path display
        
        # Build the full path from segments
        if not path_segments:
            return "/"
        
        return "/" + "/".join(path_segments)
        