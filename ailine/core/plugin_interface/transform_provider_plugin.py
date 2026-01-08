from abc import ABC, abstractmethod

from pydantic import BaseModel
from ailine.core.plugin_interface.base_plugin_interface import BasePluginInterface

# TODO: This will require a massive overhaul.

class TransformProviderPlugin[T: BaseModel](BasePluginInterface[T], ABC):
    """
    Interface which Transform providers must implement. A Transform provider
    is any that allows the user to convert 1+ inputs into a single output.
    E.g:
        - Ollama (Input Text -> LLM -> Output Text)
        - ElevenLabs (Input Text -> Audio AI -> Output Audio)
        - StabilityAI (Input Text -> Image AI -> Output Image)
    """

    @abstractmethod
    async def query(self, prompt: str, model: str) -> str:
        pass

    @abstractmethod
    async def get_model_list(self) -> list[str]:
        pass
