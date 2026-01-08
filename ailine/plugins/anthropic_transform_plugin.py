from dataclasses import asdict, dataclass
from typing import Any, Literal, override
import httpx
from pydantic import BaseModel, Field
from textual.widget import Widget
from ailine.core.plugin_interface.base_plugin_interface import PluginInitializationResult, PluginState, PluginType
from ailine.core.plugin_interface.transform_provider_plugin import TransformProviderPlugin
import requests

# TODO: Need to allow plugins a way to update their own settings section, but
# not to modify others (ideally)
# TODO: This is just a minimal implementation of the Anthropic API for now.
# Could use their official SDK but it's overkill atm.


@dataclass
class AnthropicProviderSettings(BaseModel):
    api_url: str = "https://api.anthropic.com/v1"
    api_key: str | None = Field("http://localhost:11434/api/")

@dataclass
class ContentBlock:
    ...

@dataclass
class TextBlock(ContentBlock):
    text: str
    type: str

@dataclass
class ThinkingConfig:
    type: Literal["enabled", "disabled"]
    budget_tokens: int | None

    @classmethod
    def enabled(cls, max_tokens: int = 1024) -> ThinkingConfig:
        return ThinkingConfig(type="enabled", budget_tokens=max_tokens)

    @classmethod
    def disabled(cls):
        return ThinkingConfig(type="disabled", budget_tokens=None)

@dataclass
class MessageParam:
    role: Literal["user", "assistant"]
    content: str

@dataclass
class RequestUsage:
    input_tokens: int
    output_tokens: int

@dataclass
class AnthropicMessageRequest:
    model: str
    messages: list[MessageParam]
    system: str | None = None
    """Optional system prompt."""
    max_tokens: int = 1024
    thinking: ThinkingConfig | None = None

    def __init__(self,
        model: str,
        prompt: str,
        max_tokens: int = 1024,
        thinking: ThinkingConfig | None = None):
        self.model = model
        self.messages = [MessageParam(role="user", content=prompt)]
        self.max_tokens = max_tokens
        self.thinking = thinking

    def to_dict(self):
        data = asdict(self)

        if self.thinking is None:
            del data["thinking"]

        if self.system is None:
            del data["system"]

        return data

@dataclass
class AnthropicMessageResponse:
    content: list[TextBlock]
    usage: RequestUsage

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> AnthropicMessageResponse:
        content = [TextBlock(**f) for f in d["content"]]
        usage = RequestUsage(d["usage"]["input_tokens"], d["usage"]["output_tokens"])
        return cls(content, usage)

class AnthropicProvider(TransformProviderPlugin[AnthropicProviderSettings]):

    api_url: str
    api_key: str | None

    _model_cache: list[str] | None
    _state: PluginState

    def __init__(self):
        self._state = "uninitialized"

    @override
    async def initialize(self, settings: AnthropicProviderSettings) -> PluginInitializationResult:
        self.api_url = settings.api_url
        self.api_key = settings.api_key
        self._model_cache = None

        try:
            _ = await self.get_model_list()
        except Exception as ex:
            self._state = "error"
            return PluginInitializationResult(False, str(ex))

        self._state = "ready"
        return PluginInitializationResult(True, None)
    
    @override
    def default_settings(self) -> AnthropicProviderSettings:
        return AnthropicProviderSettings(api_key="http://localhost:11434/api/")

    @property
    @override
    def name(self) -> str:
        return "anthropic"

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
        return AnthropicProviderSettings

    @override
    def render_settings_ui(self) -> Widget:
        # TODO: Render Textual-based settings UI
        ...

    @override
    async def query(self, prompt: str, model: str):
        """Call Anthropic API and return the response"""
        try:
            data = AnthropicMessageRequest(model, prompt)
            json_data = data.to_dict()

            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.api_url + "/messages",
                    json=json_data,
                    timeout=120.0,
                    headers={
                        "x-api-key": self.api_key,
                        "anthropic-version": "2023-06-01",
                    },
                )

                # TODO: I believe thinking and non-thinking responses differ.
                _ = response.raise_for_status()
                result_json = response.json()
                result = AnthropicMessageResponse.from_dict(result_json)
                return result.content[0].text

        except requests.exceptions.ConnectionError:
            raise Exception("Could not connect to Anthropic. Is it running?")
        except requests.exceptions.Timeout:
            raise Exception("Connection to Anthropic timed out")
        except requests.exceptions.RequestException as e:
            raise Exception(f"Error querying Anthropic model: {e}")
        except Exception as e:
            print("Unknown exception encountered when processing Anthropic request.")
            print(e)
            raise


    async def get_model_list(self) -> list[str]:
        """Get list of available Anthropic models"""

        if self._model_cache is not None:
            return self._model_cache

        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    self.api_url + "/models", 
                    timeout=2,
                    headers={
                        "x-api-key": self.api_key,
                        "anthropic-version": "2023-06-01",
                    })
                _ = response.raise_for_status()
                result = response.json()
                models = [model['id'] for model in result.get('data', [])]
                self._model_cache = models if models else []
                return self._model_cache
        except requests.exceptions.ConnectionError:
            raise Exception("Could not connect to Anthropic.")
        except requests.exceptions.Timeout:
            raise Exception("Connection to Anthropic timed out")
        except requests.exceptions.RequestException as e:
            raise Exception(f"Error fetching Anthropic models: {e}")
