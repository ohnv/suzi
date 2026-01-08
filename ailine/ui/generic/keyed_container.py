from typing import Protocol, Callable, runtime_checkable
from textual.widget import Widget
from textual.containers import Container


@runtime_checkable
class Keyed(Protocol):
    """
    Protocol allowing data items to provide their own key. 
    
    *Can* be omitted when using a KeyedContainer as long as you support a 'key_func'
    """
    @property
    def key(self) -> str | int: ...

@runtime_checkable
class UpdatableWidget[T](Protocol):
    """Protocol for widgets that can update themselves with new data."""
    def update_data(self, data: T) -> None: ...


class KeyedContainer[TData, TWidget: Widget](Container):
    """
    A container that intelligently updates its children based on keyed data. To 
    be updated, children must implement the UpdatableWidget Protocol.
    
    Rather than rebuilding all children when data changes, it:
    - Reuses existing widgets when their key matches
    - Calls update_data() on reused widgets
    - Only mounts/removes widgets as needed
    - Reorders widgets to match new data order
    """
    
    def __init__(
        self,
        *,
        key_func: Callable[[TData], str | int] | None = None,
        widget_factory: Callable[[TData], TWidget],
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
        initial_data: list[TData] | None = None
    ):
        """
        Args:
            key_func: Function to extract a unique key from data items.
                      If None, data items must implement the Keyed protocol.
            widget_factory: Function to create a new widget from a data item.
        """
        super().__init__(name=name, id=id, classes=classes)
        self._key_func = key_func
        self._widget_factory = widget_factory
        self._widget_map: dict[str | int, TWidget] = {}
        self.can_focus = False

        if initial_data is not None:
            _ = self.call_after_refresh(lambda: self.update(initial_data))
    
    def _get_key(self, data: TData) -> str | int:
        if self._key_func is not None:
            return self._key_func(data)
        if isinstance(data, Keyed):
            return data.key
        raise TypeError(
            f"Data item {data!r} does not implement Keyed protocol " +
             "and no key_func was provided"
        )
    
    async def update(self, data_list: list[TData]) -> None:
        """
        Update the container with new data.
        
        - Existing widgets with matching keys are updated via update_data()
        - New widgets are created for new keys
        - Widgets for removed keys are removed
        - Order is adjusted to match data_list order
        """
        new_keys: set[str | int] = set()
        operations: list[tuple[int, TWidget, bool]] = []  # (index, widget, is_new)

        # First pass: determine what widgets we need and update existing ones
        for index, data in enumerate(data_list):
            key = self._get_key(data)
            new_keys.add(key)
            
            if key in self._widget_map:
                # Existing widget - update it
                widget = self._widget_map[key]
                if isinstance(widget, UpdatableWidget):
                    widget.update_data(data)                # type: ignore
                operations.append((index, widget, False))   # type: ignore
            else:
                # New widget needed
                widget = self._widget_factory(data)
                self._widget_map[key] = widget
                operations.append((index, widget, True))
        
        # Remove widgets for keys no longer present
        keys_to_remove = set(self._widget_map.keys()) - new_keys
        for key in keys_to_remove:
            widget = self._widget_map.pop(key)
            await widget.remove()
        
        # Now handle mounting and reordering
        for index, widget, is_new in operations:
            if is_new:
                # Mount new widget at correct position
                if index < len(self.children):
                    await self.mount(widget, before=index)
                else:
                    await self.mount(widget)
            else:
                # Check if existing widget needs to move
                try:
                    current_index = list(self.children).index(widget)
                    if current_index != index:
                        await widget.remove()
                        if index < len(self.children):
                            await self.mount(widget, before=index)
                        else:
                            await self.mount(widget)
                except ValueError:
                    # Widget was removed somehow, re-mount it
                    await self.mount(widget)
    
    def clear(self) -> None:
        """Remove all children and clear the widget map."""
        self._widget_map.clear()
        for child in list(self.children):
            _ = child.remove()