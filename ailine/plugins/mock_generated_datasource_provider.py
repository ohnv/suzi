import asyncio
import random
import string
import uuid
from typing import override
from pydantic import BaseModel, Field
from textual.widget import Widget
from ailine.core.plugin_interface.base_plugin_interface import PluginInitializationResult, PluginState, PluginType
from ailine.core.plugin_interface.datasource_provider_plugin import (
    DataSource,
    DataSourceItem,
    DatasourceProviderPlugin,
    FieldValue,
    OrderDirection
)


class MockGeneratedDataSource(DataSource):
    """
    Provides a randomly generated data source for testing with large datasets.
    Data is generated once on initialization and stored in-memory for editing.
    """
    _id: str
    _fields: list[str]
    _items: list[DataSourceItem]
    _delay_ms: int
    _rand: random.Random

    def __init__(self,
                 id: str,
                 fields: list[str],
                 item_count: int,
                 delay_ms: int,
                 seed: int | None = None):
        self._id = id
        self._fields = fields
        self._delay_ms = delay_ms
        self._rand = random.Random(seed)
        self._items = self._generate_items(fields, item_count)

    @override
    def get_title(self) -> str:
        return self._id

    @override
    async def get_fields(self) -> list[str]:
        await self._random_sleep()
        return self._fields.copy()

    @override
    async def get_all_items(self) -> list[DataSourceItem]:
        await self._random_sleep()
        return self._items

    @override
    async def get_item_by_id(self, item_id: str) -> DataSourceItem | None:
        await self._random_sleep()
        return next((item for item in self._items if item.id == item_id), None)

    @override
    async def get_item_at_index(self, index: int) -> DataSourceItem:
        await self._random_sleep()
        return self._items[index]

    @override
    async def get_item_batch(
        self,
        start: int | None,
        end: int | None,
        sort_field: str,
        sort_direction: OrderDirection
    ) -> list[DataSourceItem]:
        await self._random_sleep()
        sorted_items = sorted(
            self._items,
            key=lambda item: str(item.props[sort_field].value).lower() if item.props[sort_field].value else "",
            reverse=(sort_direction == "desc")
        )
        batch = sorted_items[start:end]
        return batch

    @override
    async def update_field_value(self, item_id: str, field_id: str, value: str) -> bool:
        await self._random_sleep()
        try:
            item = await self.get_item_by_id(item_id)
            assert item is not None
            assert field_id in item.props

            item.props[field_id].value = value
            return True
        except Exception as ex:
            print(f"Error updating field: {ex}")
            raise

    def _generate_items(self, fields: list[str], count: int) -> list[DataSourceItem]:
        """Generate random items based on field definitions and count."""

        items: list[DataSourceItem] = []

        for i in range(count):

            field_values = [
                FieldValue(
                    key=field,
                    value=self._generate_deterministic_value(field, i),
                    order=order
                )
                for order, field in enumerate(fields)
            ]
            # Creates a deterministic GUID based on the value returned (which is... hopefully unique :-)
            item_id = str(uuid.uuid5(
                          uuid.UUID("63942c61-87c6-40e5-a5f3-ce171975d517"),
                          self._rand.randbytes(16)))
            items.append(DataSourceItem(item_id, field_values))

        return items

    async def _random_sleep(self):
        halved = int(self._delay_ms / 2)
        chosen = random.randint(halved, self._delay_ms + halved)
        await asyncio.sleep(chosen / 1000)

    def _generate_deterministic_value(self, field_name: str, index: int) -> str:
        """
        Generate a random value based on field name patterns.
        """
        field_lower = field_name.lower()

        if "email" in field_lower:
            return f"user{index}@example{self._rand.randint(1, 100)}.com"
        elif "name" in field_lower or "title" in field_lower:
            return f"{self._random_word().title()} {self._random_word().title()}"
        elif "id" in field_lower and field_lower.endswith("id"):
            return str(self._rand.randint(1000, 9999))
        elif "age" in field_lower or "count" in field_lower:
            return str(self._rand.randint(18, 99))
        elif "status" in field_lower:
            return self._rand.choice(["active", "inactive", "pending", "completed"])
        elif "date" in field_lower:
            year = self._rand.randint(2020, 2024)
            month = self._rand.randint(1, 12)
            day = self._rand.randint(1, 28)
            return f"{year}-{month:02d}-{day:02d}"
        elif "price" in field_lower or "amount" in field_lower:
            return f"{self._rand.uniform(10, 1000):.2f}"
        elif "url" in field_lower or "link" in field_lower:
            return f"https://example.com/{self._random_word()}/{self._rand.randint(1, 1000)}"
        elif "description" in field_lower or "comment" in field_lower:
            words = [self._random_word() for _ in range(self._rand.randint(5, 15))]
            return " ".join(words).capitalize() + "."
        else:
            # Default: random text
            return f"{self._random_word()}_{self._rand.randint(1, 999)}"

    def _random_word(self, min_length: int = 4, max_length: int = 10) -> str:
        """Generate a random word-like string."""
        length = self._rand.randint(min_length, max_length)
        return ''.join(self._rand.choices(string.ascii_lowercase, k=length))


class MockGeneratedDataSourceConfig(BaseModel):
    """Configuration for a single random data source."""
    id: str = Field(description="Identifier for this data source")
    fields: list[str] = Field(description="List of field names for each item")
    item_count: int = Field(default=100, description="Number of items to generate")
    delay_ms: int = Field(default=200, description="Mocked delay to use to simulate long-running tasks")
    seed: int | None = Field(default=None, description="Random seed for reproducibility")


class MockGeneratedDatasourceProviderSettings(BaseModel):
    """Settings for the random data source provider."""
    get_delay_ms: int = 200
    set_delay_ms: int = 200

    # List of data source configurations to generate
    data_sources: list[MockGeneratedDataSourceConfig] = Field(
        default_factory=list,
        description="List of data sources to generate with their configurations"
    )


class MockGeneratedDatasourceProvider(DatasourceProviderPlugin[MockGeneratedDatasourceProviderSettings]):
    """
    A data source provider that generates random data programmatically.
    Useful for testing with large synthetic datasets without needing actual data files.
    """
    datasources: list[DataSource]
    _state: PluginState

    def __init__(self):
        self.datasources = []
        self._state = "uninitialized"

    @override
    async def initialize(self, settings: MockGeneratedDatasourceProviderSettings) -> PluginInitializationResult:
        try:
            self.datasources = []
            for ds_config in settings.data_sources:
                ds = MockGeneratedDataSource(
                    id=ds_config.id,
                    fields=ds_config.fields,
                    item_count=ds_config.item_count,
                    delay_ms=ds_config.delay_ms,
                    seed=ds_config.seed
                )
                self.datasources.append(ds)
            self._state = "ready"
            return PluginInitializationResult(True, None)
        except Exception as ex:
            print(f"Error initializing RandomDatasourceProvider: {ex}")
            self._state = "error"
            return PluginInitializationResult(False, str(ex))

    @override
    def default_settings(self) -> MockGeneratedDatasourceProviderSettings:
        return MockGeneratedDatasourceProviderSettings(
            get_delay_ms=230,
            set_delay_ms=250,
            data_sources=[
                MockGeneratedDataSourceConfig(
                    id="users",
                    fields=["user_id", "username", "email", "age"],
                    item_count=10000,
                    seed=1
                ),
                MockGeneratedDataSourceConfig(
                    id="products",
                    fields=["product_id", "title", "price", "description", "status"],
                    item_count=5000,
                    seed=1
                ),
                MockGeneratedDataSourceConfig(
                    id="orders",
                    fields=["order_id", "customer_id", "amount", "date", "status"],
                    item_count=25000,
                    seed=1
                )
            ]
        )

    @property
    @override
    def name(self) -> str:
        return "mock-generated-datasource-provider"

    @property
    @override
    def plugin_type(self) -> PluginType:
        return "datasource_provider"

    @property
    @override
    def version(self) -> str:
        return "0.0.1-alpha"

    @override
    def get_settings_schema(self) -> type[BaseModel]:
        return MockGeneratedDatasourceProviderSettings

    @override
    def render_settings_ui(self) -> Widget:
        # TODO: Render Textual-based settings UI
        ...

    @override
    async def get_all_data_sources(self) -> list[str]:
        return [ds.get_title() for ds in self.datasources]

    @override
    async def get_data_source(self, source_id: str) -> DataSource | None:
        return next((ds for ds in self.datasources if ds.get_title() == source_id), None)
