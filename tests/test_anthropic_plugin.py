from ailine.common.services import Services
from ailine.core.plugin_interface.transform_provider_plugin import TransformProviderPlugin
from ailine.core.plugin_manager import PluginManager

from .fixtures import startup # type: ignore

async def test_get_models():

    pm = Services.get(PluginManager)

    a = pm.transform_providers.get("anthropic")
    print(a)
    assert isinstance(a, TransformProviderPlugin)

    res = await a.get_model_list()
    print("res is: ", res)

async def test_query_model():

    test_model = "claude-3-5-haiku-20241022"

    pm = Services.get(PluginManager)

    a = pm.transform_providers.get("anthropic")
    assert isinstance(a, TransformProviderPlugin)
    
    res = await a.query("Return 'test'", test_model)
    assert res == "test"