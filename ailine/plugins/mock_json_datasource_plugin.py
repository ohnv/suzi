import json
import re
from typing import override

from pydantic import BaseModel
from textual.widget import Widget

from ailine.core.plugin_interface.base_plugin_interface import (
    PluginInitializationResult,
    PluginState,
    PluginType,
)
from ailine.core.plugin_interface.datasource_provider_plugin import (
    DataSource,
    DataSourceItem,
    DatasourceProviderPlugin,
    FieldValue,
    OrderDirection,
)


# To make this actually useful outside of tests, you could beef this up and convert it 
# into a "JsonDataProvider".
class MockJsonDataSource(DataSource):
    """
    Provides a 'mock' data source to be used in testing. Allows calling code to set how
    fast mocked data get/set calls should be simulated
    """
    _id: str
    _file: str
    _items: list[DataSourceItem]

    def __init__(self, id: str, file: str):
        self._id = id
        self._file = file
        self._items = self._load_items_from_json(file)

    @override
    def get_title(self) -> str:
        return self._id
    
    @override
    async def get_fields(self) -> list[str]:
        return [fv.key for fv in self._items[0].props_list()]

    @override
    async def get_all_items(self) -> list[DataSourceItem]:
        return self._items
        
    @override
    async def get_item_by_id(self, item_id: str) -> DataSourceItem | None:
        return next((item for item in self._items if item.id == item_id), None)
    
    @override
    async def get_item_at_index(self, index: int) -> DataSourceItem:
        return self._items[index]
    
    @override
    async def get_item_batch(self, 
                             start: int | None, 
                             end: int | None,
                             sort_field: str,
                             sort_direction: OrderDirection) -> list[DataSourceItem]:
        sorted_items = sorted(
            (item for item in self._items), 
            key=lambda item: str(item.props[sort_field].value.lower() or "???")
        )
        batch = sorted_items[start:end]
        return batch

    @override
    async def update_field_value(self, item_id: str, field_id: str, value: str) -> bool:
        try:
            
            item = await self.get_item_by_id(item_id)
            assert item is not None

            item.props[field_id].value = value
            return True
        except Exception as ex:
            print(ex)
            return False

    def _load_items_from_json(self, file_path: str) -> list[DataSourceItem]:
        with open(file_path, 'r') as f:
            data = json.load(f)
        
        items: list[DataSourceItem] = []
        for item_data in data:
            field_values = [
                FieldValue(prop["key"], prop["value"], prop["order"])
                for prop in item_data["props"]
            ]
            items.append(DataSourceItem(item_data["id"], field_values))
        
        return items


class MockJsonDatasourceProviderSettings(BaseModel):
    get_delay_ms: int = 200
    set_delay_ms: int = 200

    # A list of filenames (relative to testing root) which will be loaded and made 
    # available for testing purposes. Can be used to provide semi-realistic data without
    # having to worry about modifying actual data sources.
    data_sources: list[str] = []

 
class MockJsonDatasourceProvider(DatasourceProviderPlugin[MockJsonDatasourceProviderSettings]):

    get_delay_ms: int
    set_delay_ms: int

    root_dir: str
    datasources: list[DataSource]
    _state: PluginState

    def __init__(self, root_dir: str):
        self.root_dir = root_dir;
        self.datasources = []
        self._state = "uninitialized"

    @override
    async def initialize(self, settings: MockJsonDatasourceProviderSettings) -> PluginInitializationResult:
        self.get_delay_ms = settings.get_delay_ms
        self.set_delay_ms = settings.set_delay_ms
        
        self.datasources = []
        for data_source_file in settings.data_sources:
            title = re.sub(r'\.json$', '', data_source_file)
            ds = MockJsonDataSource(title, 
                                f"{self.root_dir}/data/{data_source_file}")
            self.datasources.append(ds)
        
        self._state = "ready"
        return PluginInitializationResult(True, None)
    
    @override
    def default_settings(self) -> MockJsonDatasourceProviderSettings:
        return MockJsonDatasourceProviderSettings(get_delay_ms=200, set_delay_ms=230)

    @property
    @override
    def name(self) -> str:
        return "mock-json-datasource-provider"
    
    @property
    @override
    def plugin_type(self) -> PluginType:
        return "datasource_provider"
    
    @property
    @override
    def version(self) -> str:
        return "0.0.0.1-alpha"
    
    @override
    def get_settings_schema(self) -> type[BaseModel]:
        return MockJsonDatasourceProviderSettings
    
    @override
    def render_settings_ui(self) -> Widget:
        # TODO: Render Textual-based settings UI
        ...

    @override
    async def get_all_data_sources(self) -> list[str]:
        return [ds.get_title() for ds in self.datasources]

    @override
    async def get_data_source(self, source_id: str) -> DataSource | None:
        ds = next((ds for ds in self.datasources if ds.get_title() == source_id), None)
        return ds