import json
from pydantic import BaseModel, Field
from ailine.core.plugin_manager import PluginSettingsSection 

class AppSettings(BaseModel):
    debug: bool = False
    plugin_settings: PluginSettingsSection = Field(default_factory=PluginSettingsSection)

    @classmethod
    def from_file(cls, file: str):
        with open(file) as f:
            return AppSettings(**json.load(f))