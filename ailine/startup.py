import asyncio
from pathlib import Path
import textual
from ailine.common.channel import BroadcastMessage, Channel
from ailine.common.chaos import Chaos
from ailine.common.echo import Echo, create_echo
from ailine.common.database import Database, DatabaseManager, DatabaseMigrations
from ailine.common.file_manager import FileCatalog
from ailine.common.services import Services
from ailine.common.type_registry import TypeRegistry
from ailine.constants import ROOT_DIR
from ailine.core.action.store import ActionStore
from ailine.core.app_settings import AppSettings
from ailine.core.pipeline.store import PipelineStore
from ailine.core.plugin_manager import PluginManager
from ailine.core.queue_node.master_context import MasterNodeContext
from ailine.core.queue_node.protocols import QueueNodeContextProtocol
from ailine.core.pipeline.context import QueueNodeExecutionContext
from ailine.core.queue_node.context import QueueNodeContext
from ailine.core.run.models import PipelineNode, StepNode, TransformNode
from ailine.plugins.anki_provider_plugin import AnkiProvider
from ailine.plugins.anthropic_transform_plugin import AnthropicProvider
from ailine.plugins.mock_generated_datasource_provider import MockGeneratedDatasourceProvider
from ailine.plugins.mock_transform_plugin import MockTransformProvider
from ailine.plugins.ollama_transform_plugin import OllamaProvider


async def initialize_services() -> None:
    """Initialize all async resources. Call once at app startup."""

    # Register Echo for debug logging, even outside of Textual widgets.
    Services.register_singleton(Echo, create_echo("textual", textual.log))
    Services.register_singleton(Chaos, Chaos())

    # Register Channel class, used to broadcast and receive across classes.
    Services.register_singleton(Channel, Channel[BroadcastMessage[object]](), "node-processor")
    Services.register_singleton(Channel, Channel[BroadcastMessage[str]](), "navigation")
    Services.register_singleton(Channel, Channel[BroadcastMessage[str]](auto_flush=False), "plugins")

    # Load & register app-wide settings.
    app_settings = AppSettings.from_file(ROOT_DIR + '/app_settings.json')
    Services.register_singleton(AppSettings, app_settings)

    # Register temp DB instance to run migrations
    shared_db = Database(ROOT_DIR, "default", "master")
    await shared_db.initialize()
    migrations = DatabaseMigrations(shared_db)
    await migrations.perform_migrations()

    # Register DB manager
    dbm = DatabaseManager(shared_db)
    Services.register_singleton(DatabaseManager, dbm)

    # Initialize plugin manager (synchronous, fine at module level)
    async def load_plugins(pm: PluginManager):
        _ = await pm.load_plugin(AnkiProvider())
        _ = await pm.load_plugin(OllamaProvider())
        _ = await pm.load_plugin(AnthropicProvider())
        _ = await pm.load_plugin(MockGeneratedDatasourceProvider())
        _ = await pm.load_plugin(MockTransformProvider())

    plugin_manager = PluginManager(app_settings.plugin_settings)
    Services.register_singleton(PluginManager, plugin_manager)
    asyncio.create_task(load_plugins(plugin_manager))

    # Register QueueNode contexts.
    Services.register_singleton(MasterNodeContext, MasterNodeContext())
    Services.register_transient(QueueNodeContextProtocol, lambda: QueueNodeContext())

    # Initialize item contexts
    Services.register_transient(QueueNodeExecutionContext, lambda: QueueNodeExecutionContext())

    # Initialize stores
    file_catalog = FileCatalog(ROOT_DIR, "default")
    file_catalog.scan_folder(Path(""))
    Services.register_singleton(FileCatalog, file_catalog)
    Services.register_singleton(ActionStore, ActionStore(ROOT_DIR, "default"))
    Services.register_singleton(PipelineStore, PipelineStore(ROOT_DIR, "default"))

    # Initialize type registry
    registry = TypeRegistry()
    registry.register_type("pipeline-node", PipelineNode)
    registry.register_type("step-node", StepNode)
    registry.register_type("transform-node", TransformNode)
    Services.register_singleton(TypeRegistry, registry)

async def cleanup_services() -> None:
    """Clean up all resources. Call at app shutdown."""
    dbm = Services.get(DatabaseManager)
    db = await dbm.acquire()
    await db.close()
