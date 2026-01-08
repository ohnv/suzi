from dataclasses import dataclass, field
import re
from typing import Literal
import uuid
from ailine.common.serialization import JsonDict, JsonSerializable
from ailine.common.store import StoreModel
from ailine.core.plugin_interface.datasource_provider_plugin import DataSourceItem

# TODO:
# Long-term, want to make 'Actions' more generic and also able to use a Plugin system.
# Basically instead of everything just being a 'Transform' (transforming an input to
# an output) you could have other types of Actions. I am not entirely sure what those
# actions might be just yet, but it could be anything like connecting to a server,
# posting a comment to a social media site, hitting a different API... whatever.
# Designed to be flexible and, ultimately, also plugin-based. But that is for the
# future - for now, just getting the naming somewhat consistent.
#
# This is a fairly significant refactor.


ProcessMode = Literal["insert", "append-start", "append-end", "overwrite"]


@dataclass
class SourceConfig(JsonSerializable):
    source_provider_id: str = ""
    source_id: str = ""

    def change_source_provider(self, provider: str) -> bool:
        """
        Changes the underlying source provider if the incoming value actually 
        differs. Nullifies the source if a change occurred, as sources are 
        provider-specific.
        """
        provider_changed = provider != self.source_provider_id
        if provider_changed:
            self.source_provider_id = provider
            self.source_id = ""
            return True
        
        return False # No change required

# TODO: Add a "description" prop so users can document their own actions.
@dataclass
class TransformAction(StoreModel): 
   
    internal_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    """Internal ID used if file name is modified to re-link dependant data"""

    transform_provider_id: str = ""
    transform_model_id: str = ""

    field_to_modify: str = ""
    instruction_template: str = ""
    process_mode: ProcessMode = "insert"

    preview_source: SourceConfig = field(default_factory=lambda: SourceConfig("", ""))

    @classmethod
    def from_dict(cls, data: JsonDict | None) -> TransformAction:
        if data is None:
            return TransformAction()

        data["preview_source"] = SourceConfig.from_dict(data["preview_source"])
        return super().from_dict(data)

    def change_transform_provider(self, provider: str) -> bool:
        """
        Changes the underlying transform provider if the incoming value actually 
        differs. Nullifies the model if a change occurred, as models are 
        provider-specific.
        """
        provider_changed = provider != self.transform_provider_id
        if provider_changed:
            self.transform_provider_id = provider
            self.transform_model_id = ""
            return True
        
        return False # No change required
    
    def change_model(self, model: str) -> bool:
        changed = self.transform_model_id != model
        self.transform_model_id = model
        return changed
    
    def instruction_for_item(self, item: DataSourceItem) -> str:
        """
        Creates a concrete instruction by checking for templated values (surrounded by
        {{ }}) and replacing them with the given fields within the DataSourceItem
        """
        instruction = self.instruction_template
        for field_name in item.props:
            pattern = r'\{\{' + re.escape(field_name) + r'\}\}'
            field_value = item.props[field_name].value if field_name in item.props else ""
            instruction = re.sub(pattern, field_value, instruction, flags=re.IGNORECASE)
        
        return instruction