from abc import ABC, abstractmethod
from typing import Literal

from pydantic import BaseModel

from ailine.core.plugin_interface.base_plugin_interface import BasePluginInterface

OrderDirection = Literal["asc", "desc"]

class FieldValue():
    key: str
    value: str
    order: int

    def __init__(self, key: str, value: str, order: int):
        self.key = key
        self.value = value
        self.order = order


class DataSourceItem():
    
    id: str
    props: dict[str, FieldValue]

    def __init__(self, id: str, props: list[FieldValue] | dict[str, FieldValue]):
        """
        Accept either a list of Fields or a dict of Fields.
        Stores internally as a dict for O(1) lookup by key.
        """
        self.id = id
        if isinstance(props, dict):
            self.props = props
        else:
            self.props = {}
            for f in props:
                self.props[f.key] = f

    def props_list(self) -> list[FieldValue]:
        """
        Returns all fields in a list, sorted by their order.
        """
        return sorted(self.props.values(), key=lambda f: f.order)
        

class DataSource(ABC):
    """
    DataSource, when implemented, represents e.g. a specific Anki Deck, an excel File,
    a Database, or whatever else. Composed of multiple DataSourceItem's
    """

    @abstractmethod
    def get_title(self) -> str:
        """Returns the title of the data source."""
        pass

    @abstractmethod
    async def get_fields(self) -> list[str]:
        """
        Returns all 'fields' for the given data source. What exactly a field is
        depends on the underlying provider. Could represent columns in a table,
        fields within an Anki deck, or a column within a CSV file.
        """
        pass

    @abstractmethod
    async def get_all_items(self) -> list[DataSourceItem]:
        """
        Returns all items within the given data source. 
        
        Warning: Depending on the underlying provider and data, this can be an 
        expensive operation!
        """
        pass

    @abstractmethod
    async def get_item_by_id(self, item_id: str) -> DataSourceItem | None:
        """
        Returns data for the given item id. Data corresponds to the fields for
        this data source.
        """
        pass

    @abstractmethod
    async def get_item_at_index(self, index: int) -> DataSourceItem:
        """
        Returns a sample item (e.g. card, row, csv column/value pair).
        """
        pass

    @abstractmethod
    async def get_item_batch(self, 
                             start: int | None, 
                             end: int | None,
                             sort_field: str,
                             sort_direction: OrderDirection) -> list[DataSourceItem]:
        """
        Returns a batch of items from the datasource conforming to the supplied item
        index and sort field/direction.
        """

    @abstractmethod
    async def update_field_value(self, item_id: str, field_id: str, value: str) -> bool:
        """
        Updates the given field with the given value.
        """
        pass


class DatasourceProviderPlugin[T: BaseModel](BasePluginInterface[T], ABC):
    """
    Interface which Provider plugins must implement. A Provider plugin
    is any that allows the user to convert 1+ inputs into a single output.
    E.g: 
        - Ollama (Input Text -> LLM -> Output Text)
        - ElevenLabs (Input Text -> Audio AI -> Output Audio)
        - StabilityAI (Input Text -> Image AI -> Output Image)
    """

    @abstractmethod
    async def get_all_data_sources(self) -> list[str]:
        """Returns a list of all data sources."""
        pass

    @abstractmethod
    async def get_data_source(self, source_id: str) -> DataSource | None:
        """
        Returns the data source with the given 'id' (which could technically be
        a database id, an anki deck name, a folder name, etc)
        """
        pass


