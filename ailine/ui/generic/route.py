from abc import abstractmethod
import inspect
from textual.widget import Widget
from textual.message import Message

class Route(Widget):
    """
    Base class for all 'Route' types.
    """

    @property
    @abstractmethod
    def title(self) -> str:
        """Must be implemented by subclasses"""
        ...


class DataChanged(Message):
    """
    A generic message used to inform parent widgets that data of some type
    has changed (indicating a file-save my need to take place and so on).

    Can be used either as-is or subclassed, allowing for type-safe usage such as
    below

    @on(DataChanged)
    def handle_data_changed(self, event)
        await file_manager.save(self.data)

        if isinstance(event, ChildWidgetType.ImportantDataChanged):
            # Handle this instance
        if isinstance(event, SomeOtherWidget.SomethingElseChanged):
            # Handle this in a different manner
    """
    def __init__(self):
        super().__init__()

        # Get stack information
        stack = inspect.stack()
        caller = stack[1]  
        
        split = caller.filename.split('/')
        file = split[-1]
        location = f"{file}:{caller.lineno}"
        self.source: str = location

        