from dataclasses import asdict, dataclass
from typing import override
import httpx
from pydantic import BaseModel, Field
from textual.widget import Widget
from ailine.core.plugin_interface.base_plugin_interface import PluginInitializationResult, PluginState, PluginType
from ailine.core.plugin_interface.transform_provider_plugin import TransformProviderPlugin
import requests

class OllamaProviderSettings(BaseModel):
    api_url: str = Field("http://localhost:11434/api/")

@dataclass
class OllamaPromptData:
    model: str
    prompt: str
    stream: bool = False

    def __init__(self, model: str, prompt: str, stream: bool = False):
        self.model = model
        self.prompt = prompt
        self.stream = stream

    def to_dict(self):
        data = asdict(self)
        return data

class OllamaProvider(TransformProviderPlugin[OllamaProviderSettings]):

    api_url: str
    _model_cache: list[str] | None

    def __init__(self):
        self._state: PluginState = "uninitialized"

    @override
    async def initialize(self, settings: OllamaProviderSettings) -> PluginInitializationResult:
        self.api_url = settings.api_url
        self._model_cache = None

        try:
            # Failure here will indicate Ollama is not running.
            _ = await self.get_model_list()
        except Exception as ex:
            self._state = "error"
            return PluginInitializationResult(False, str(ex))

        self._state = "ready"
        return PluginInitializationResult(True, None)

    @override
    def default_settings(self) -> OllamaProviderSettings:
        return OllamaProviderSettings(api_url="http://localhost:11434/api/")

    @property
    @override
    def name(self) -> str:
        return "ollama"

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
        return OllamaProviderSettings

    @override
    def render_settings_ui(self) -> Widget:
        # TODO: Render Textual-based settings UI
        ...

    @override
    async def query(self, prompt: str, model: str) -> str:
        """Call Ollama API and return the response"""
        try:
            data = OllamaPromptData(model, prompt)
            json_data = data.to_dict()

            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.api_url + "generate",
                    json=json_data,
                    timeout=120.0
                )
                _ = response.raise_for_status()
                result = response.json()
                return result.get('response', '').strip()

        except requests.exceptions.ConnectionError:
            raise Exception("Could not connect to Ollama. Is it running?")
        except requests.exceptions.Timeout:
            raise Exception("Connection to Ollama timed out")
        except requests.exceptions.RequestException as e:
            raise Exception(f"Error querying Ollama model: {e}")

    @override
    async def get_model_list(self) -> list[str]:
        """Get list of available Ollama models"""
        if self._model_cache is not None:
            return self._model_cache

        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(self.api_url + "tags", timeout=2)
                _ = response.raise_for_status()
                result = response.json()
                models = [model['name'] for model in result.get('models', [])]
                self._model_cache = models if models else []
                return self._model_cache
        except requests.exceptions.ConnectionError:
            raise Exception("Could not connect to Ollama. Is it running?")
        except requests.exceptions.Timeout:
            raise Exception("Connection to Ollama timed out")
        except requests.exceptions.RequestException as e:
            raise Exception(f"Error fetching Ollama models: {e}")
