import asyncio
import random
from typing import override

from pydantic import BaseModel
from textual.widget import Widget

from ailine.core.plugin_interface.base_plugin_interface import (
    PluginInitializationResult,
    PluginState,
    PluginType,
)
from ailine.core.plugin_interface.transform_provider_plugin import (
    TransformProviderPlugin,
)


class MockTransformProviderSettings(BaseModel):
    transform_delay_ms: int = 100


class MockTransformProvider(TransformProviderPlugin[MockTransformProviderSettings]):

    transform_delay_ms: int
    
    def __init__(self):
        super().__init__()

    @override
    async def initialize(self, settings: MockTransformProviderSettings) -> PluginInitializationResult:
        self.transform_delay_ms = settings.transform_delay_ms
        self._state: PluginState = "ready"
        return PluginInitializationResult(True, None)
    
    @override
    def default_settings(self) -> MockTransformProviderSettings:
        return MockTransformProviderSettings()
    
    @property
    @override
    def name(self) -> str:
        return "mock-transform-provider"
    
    @property
    @override
    def plugin_type(self) -> PluginType:
        return "transform_provider"
    
    @property
    @override
    def version(self) -> str:
        return "0.0.0.1-alpha"
    
    @override
    def get_settings_schema(self) -> type[BaseModel]:
        return MockTransformProviderSettings
    
    @override
    def render_settings_ui(self) -> Widget:
        # TODO: Render Textual-based settings UI
        ...
    
    @override
    async def query(self, prompt: str, model: str) -> str:
        await self._random_sleep()
        return f"Modified by mock model '{model}'."

    @override
    async def get_model_list(self) -> list[str]:
        return ["mock-transform-a", "mock-transform-b"]

    async def _random_sleep(self):
        
        halved = int(self.transform_delay_ms / 2)
        chosen = random.randint(halved, self.transform_delay_ms + halved)
        # print(f"Simulating long processing of {chosen}ms", chosen)
        await asyncio.sleep(chosen / 1000)


    