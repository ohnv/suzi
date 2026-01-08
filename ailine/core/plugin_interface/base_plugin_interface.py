from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel
from textual.widget import Widget

# TransformProviderPluginInterface <- Ollama, Anthropic, ElevenLabs, etc.
# DatasourceProviderPluginInterface <- Anki, Database, spreadsheet, etc.

PluginType = Literal["transform_provider", "datasource_provider"]

@dataclass
class PluginInitializationResult:
    success: bool
    info: str | None

PluginState = Literal[
    "ready",            # Initialized properly
    "uninitialized",    # Loaded but not initialized yet (Plugins can delay initialization?)
    "error"]            # Attempted to initialize, but failed

# All plugins must implement this interface so that their settings can be
# saved/loaded to JSON, as well as so that an interface can be rendered which
# allows users to modify the settings (Alternatively, this can be handled
# entirely through code if no UI is desired).
class BasePluginInterface[T: BaseModel](ABC):
    """Base settings interface all plugins must implement"""

    _state: PluginState

    @abstractmethod
    async def initialize(self, settings: T) -> PluginInitializationResult:
        """
        Initializes the plugin, loading any initial settings.
        Returns true if initialization was successful, otherwise false.
        """
        ...

    @property
    def state(self) -> PluginState:
        return self._state

    @abstractmethod
    def default_settings(self) -> T:
        """Returns the default settings for this plugin."""
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        """
        Unique plugin identifier. Must match the corresponding
        data_source_provider_plugin or transform_provider_plugin
        """
        pass

    @property
    @abstractmethod
    def plugin_type(self) -> PluginType:
        pass

    @property
    @abstractmethod
    def version(self) -> str:
        pass

    @abstractmethod
    def get_settings_schema(self) -> type[BaseModel]:
        """Return the Pydantic model for this plugin's settings"""
        pass

    @abstractmethod
    def render_settings_ui(self) -> Widget:
        """Return a Textual UI component for modifying settings"""
        pass
