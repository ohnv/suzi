import json
import pytest
import pytest_asyncio
from pathlib import Path
from typing import Any
from ailine.common.channel import BroadcastMessage, Channel
from ailine.common.chaos import Chaos, ChaosConfig
from ailine.common.database import Database, DatabaseManager, DatabaseMigrations, DatabaseProtocol
from ailine.common.echo import Echo, create_echo
from ailine.common.file_manager import FileCatalog
from ailine.common.services import Services
from ailine.common.type_registry import TypeRegistry
from ailine.core.app_settings import AppSettings
from ailine.core.pipeline.context import QueueNodeExecutionContext
from ailine.core.pipeline.store import PipelineStore
from ailine.core.plugin_manager import PluginManager
from ailine.core.action.store import ActionStore
from ailine.core.queue_node.master_context import MasterNodeContext
from ailine.core.queue_node.context import QueueNodeContext
from ailine.core.queue_node.protocols import QueueNodeContextProtocol
from ailine.core.queue_node.queue_node import RetryConfig
from ailine.core.run.models import PipelineNode, StepNode, TransformNode
from ailine.plugins.anki_provider_plugin import AnkiProvider
from ailine.plugins.anthropic_transform_plugin import AnthropicProvider
from ailine.plugins.mock_generated_datasource_provider import MockGeneratedDatasourceProvider
from ailine.plugins.mock_json_datasource_plugin import MockJsonDatasourceProvider
from ailine.plugins.mock_transform_plugin import MockTransformProvider
from ailine.plugins.ollama_transform_plugin import OllamaProvider


@pytest_asyncio.fixture(autouse=True)
async def startup(tmp_path: Path):
    """
    Registers all components required for testing. Simulates the real startup 
    functionality within the Textual app itself. Data is stored in a temporary path 
    supplied by pytest, allowing us to re-run tests with a fresh database every time
    (though local files are used in some circumstances).
    """

    # Register app settings
    app_settings = load_app_settings()
    Services.register_singleton(AppSettings, app_settings)

    # Register Channel class, used to broadcast and receive across classes.
    Services.register_singleton(Channel, Channel[BroadcastMessage[Any]](), "node-processor")
    Services.register_singleton(Channel, Channel[BroadcastMessage[str]](), "plugins")

    # Register plugin manager
    plugin_manager = await configure_plugin_manager(app_settings)
    Services.register_singleton(PluginManager, plugin_manager)

    # Register Echo (logger)
    echo = configure_echo()
    Services.register_singleton(Echo, echo)

    # Initialize and register database, running all migrations.
    db = await initialize_database(tmp_path)

    

    # Register our known types
    registry = register_types()
    Services.register_singleton(TypeRegistry, registry)

    # Register remaining services
    # Contexts
    Services.register_singleton(MasterNodeContext, MasterNodeContext())
    Services.register_transient(QueueNodeExecutionContext, lambda: QueueNodeExecutionContext())
    
    # WIP
    Services.register_transient(QueueNodeContextProtocol, lambda: QueueNodeContext())
    
    # Stores
    file_catalog = FileCatalog(str(Path(__file__).parent), "default")
    file_catalog.scan_folder(Path(""))
    Services.register_singleton(FileCatalog, file_catalog)
    Services.register_singleton(ActionStore, ActionStore(str(Path(__file__).parent), "default"))
    Services.register_singleton(PipelineStore, PipelineStore(str(Path(__file__).parent), "default"))

    # Set Chaos config
    Services.register_singleton(Chaos, Chaos())

    # Setup Retry
    setup_retry_configs()

    ##############
    yield Services
    ##############

    ## Cleanup
    Services.clear()
    await db.close()


def load_app_settings() -> AppSettings:
    """Load app settings from the local test directory."""
    test_dir = Path(__file__).parent
    settings_path = test_dir / "data" / "app_settings.json"
    
    with open(settings_path) as f:
        settings = AppSettings(**json.load(f))
    
    return settings


async def configure_plugin_manager(app_settings: AppSettings) -> PluginManager:
    plugins = PluginManager(app_settings.plugin_settings)
    _ = await plugins.load_plugin(MockJsonDatasourceProvider(str(Path(__file__).parent)))
    _ = await plugins.load_plugin(MockTransformProvider())
    _ = await plugins.load_plugin(MockGeneratedDatasourceProvider())
    _ = await plugins.load_plugin(AnkiProvider())
    _ = await plugins.load_plugin(OllamaProvider())
    _ = await plugins.load_plugin(AnthropicProvider())
    return plugins


def configure_echo() -> Echo:
    # logging.basicConfig(
    #     level="INFO",
    #     format="[%(levelname)s] %(filename)s:%(lineno)d - %(message)s",
    #     datefmt="%H:%M:%S"
    # )
    # logger = logging.getLogger()
    echo = create_echo("print", None)
    return echo


async def initialize_database(tmp_path: Path) -> Database:
    temporary_path = str(tmp_path) 
    temp_db = Database(temporary_path, "default", "test-db")
    await temp_db.initialize()
    
    migrations = DatabaseMigrations(temp_db)
    await migrations.perform_migrations()
    await temp_db.close()

    global_db = Database(temporary_path, "default", "test-db")
    await global_db.initialize()
    dbm = DatabaseManager(global_db)
    Services.register_singleton(DatabaseManager, dbm)
    
    Services.register_transient(DatabaseProtocol, 
        lambda path=temporary_path: Database(path, "default", "test-db"))
    
    return global_db


def register_types() -> TypeRegistry:
    registry = TypeRegistry()
    registry.register_type("pipeline-node", PipelineNode)
    registry.register_type("step-node", StepNode)
    registry.register_type("transform-node", TransformNode)
    return registry

def setup_retry_configs():
    TransformNode.retry_config = RetryConfig.for_testing()
    StepNode.retry_config = RetryConfig.for_testing()
    PipelineNode.retry_config = RetryConfig.for_testing()

chaos_variants: list[ChaosConfig] = [
    ChaosConfig(enabled=False),
    ChaosConfig(enabled=True, probability=0.05),
    ChaosConfig(enabled=True, probability=0.15),
    ChaosConfig(enabled=True, probability=1.0)
]

@pytest.fixture(params=chaos_variants, ids=["no-chaos", "low-chaos", "extreme-chaos", "hell"])
def chaos_config(request) -> ChaosConfig:
    """The Chaos Config controls the level of 'chaos' introduced within certain tests."""
    return request.param

