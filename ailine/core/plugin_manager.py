from pydantic import BaseModel, Field, JsonValue

from ailine.common.channel import BroadcastMessage, Channel
from ailine.common.services import Services
from ailine.core.action.models import SourceConfig
from ailine.core.plugin_interface.base_plugin_interface import (
    BasePluginInterface,
)
from ailine.core.plugin_interface.datasource_provider_plugin import (
    DataSource,
    DatasourceProviderPlugin,
)
from ailine.core.plugin_interface.transform_provider_plugin import (
    TransformProviderPlugin,
)


class PluginSettingsSection(BaseModel):
    datasource_providers: dict[str, JsonValue] = Field(default_factory=dict)
    transform_providers: dict[str, JsonValue]  = Field(default_factory=dict)

# TODO: Refactor plugin architecture for better generalization.
# Currently we have separate 'datasource' and 'transform' providers, but this could be
# more general-purpose. Consider consolidating these into a single "plugins" dict with
# convenience accessors for specific types (e.g., plugin_manager.of_type["action"]).
# This would enable us to refactor and simplify plugin selection across ALL plugin types.
# Instead of maintaining separate selection logic for transforms, datasources, etc., we
# could implement a unified 'plugin selection' component that renders the appropriate
# control. The plugin itself would then be responsible for providing its own UI/widget
# for any additional configuration data. We could still offer a generic UI for common
# cases (particularly for model selection), and potentially standardize on a
# plugin+model pattern as the base, with any additional UI being optional and rendered
# in a designated area.
class PluginManager:

    initialized: bool
    settings: PluginSettingsSection
    datasource_providers: dict[str, DatasourceProviderPlugin[BaseModel]]
    transform_providers: dict[str, TransformProviderPlugin[BaseModel]]

    _channel: Channel[BroadcastMessage[str]]

    def __init__(self, settings: PluginSettingsSection):
        self.settings = settings
        self.initialized = True
        self.datasource_providers = dict()
        self.transform_providers = dict()
        self._channel = Services.get(Channel, "plugins")

    async def load_plugin[T: BaseModel](self, plugin: BasePluginInterface[T]) -> str | bool:

        if not self.initialized:
            return "Error: Need to call init first!"

        # Get settings dict for this plugin
        if plugin.plugin_type == "datasource_provider":
            plugin_settings_dict = self.settings.datasource_providers.get(plugin.name)
        elif plugin.plugin_type == "transform_provider":
            plugin_settings_dict = self.settings.transform_providers.get(plugin.name)
        else:
            raise Exception("Unknown plugin type encountered: ", plugin.plugin_type)

        # Convert dict to the proper settings class
        if plugin_settings_dict is not None:
            plugin_settings = plugin.get_settings_schema().model_validate(plugin_settings_dict)
        else:
            plugin_settings = plugin.default_settings()

        # Note: Even if plugin initialized fails, we still want to add it to our list
        # of providers. This way, we can inform a user when an Action (etc) is using a
        # plugin which is not (currently) available.
        res = await plugin.initialize(plugin_settings) # type: ignore

        if not res.success:
            self._channel.broadcast(BroadcastMessage("error",  res.info))

        if isinstance(plugin, DatasourceProviderPlugin):
            self.datasource_providers[plugin.name] = plugin
        elif isinstance(plugin, TransformProviderPlugin):
            self.transform_providers[plugin.name] = plugin
        else:
            return "Failed to load plugin: " + plugin.name + ". Doesn't match any instances."

        return res.info or True

    async def check_action_provider_available(self, id: str):

        if not id or id == "":
            return True

        # Provider not found within list of available providers, so not valid.
        provider = self.transform_providers.get(id)
        if not provider:
            return False

        if provider.state != "ready":
            return False

        return True

    async def check_provider_available(self, batch: SourceConfig) -> bool:
        # No value selected yet, so neither valid no invalid.
        if not batch.source_provider_id:
            return False

        # Provider not found within list of available providers, so not valid.
        provider = self.datasource_providers.get(batch.source_provider_id)
        if not provider:
            return False

        if provider.state != "ready":
            return False

        return True

    async def get_data_source(self, batch: SourceConfig) -> DataSource:
        """
        Helper function to retrieve a data source for the given transform. Will raise
        an exception if any information is missing.
        """

        if not batch.source_provider_id:
            raise Exception("Missing source provider id")

        if not batch.source_id:
            raise Exception("Missing source id")

        provider = self.datasource_providers.get(batch.source_provider_id)
        if not provider:
            raise Exception("Unable to retrieve plugin with id: " + batch.source_provider_id)

        source = await provider.get_data_source(batch.source_id)
        if not source:
            raise Exception("Unable to retrieve source with id: " + batch.source_id)

        return source
