from abc import ABC
from dataclasses import dataclass
from typing import Callable

# IDEA: Require listeners to respond 'true' to acknowledge they 'heard' the broadcast?
#       And if they don't respond 'true' then remove their callback? Might help "auto
#       clean up", so to speak.
# IDEA: For true cross-process communication (when we eventually implement proper
#       multi-core threading), we could allow to also write to DB. Children could then
#       have their own internal polling process which continually checks for new 
#       messages. This would be 'ephemeral' in nature and wiped on a regular interval.
#       If done correctly, this could allow us to use the same interface.

@dataclass
class BroadcastMessage[T](ABC):
    type: str
    data: T | None

    def __init__(self, type: str, data: T | None = None):
        self.type = type
        self.data = data

class Channel[T: BroadcastMessage[object]]:
    """
    Enables basic message passing between objects. 
    
    Usage:
    ```
    # Create a channel for a specific message type
    channel = Channel[BroadcastMessage[str]]()
    
    # Register a listener (in some other part of the code)
    channel.listen(on_message)
    
    # Broadcast a message to all listeners
    channel.broadcast(BroadcastMessage("log", "This is a basic example log."))
    
    # Unregister the listener
    channel.switch_off(on_message)
    ```
    """

    history: list[T]

    _listeners: list[Callable[..., None]]
    _auto_flush: bool

    def __init__(self, auto_flush: bool = False):
        self._listeners = list()
        self._auto_flush = auto_flush
        self.history = []

    def listen(self, callback: Callable[[T, None], None]) -> None:
        self._listeners.append(callback)

    def broadcast(self, structured_data: T, *args: object, **kwargs: object) -> None:
        if not self._auto_flush:
            self.history.append(structured_data)

        for listener in self._listeners:
            listener(structured_data, *args, **kwargs)
            
    def switch_off(self, callback: Callable[[T, None], None]) -> None:
        self._listeners.remove(callback)

    def flush_history(self):
        self.history.clear()
