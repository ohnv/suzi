# pyright: reportPrivateUsage=false
import json
from uuid import uuid4
from ailine.common.file_manager import FileCatalog
from ailine.common.services import Services
from ailine.core.action.models import TransformAction
from ailine.core.action.store import ActionStore
from ailine.core.pipeline.models import Pipeline
from ailine.core.pipeline.store import PipelineStore
from tests.silo.mock_pipelines import MockPipelineSilo
from tests.silo.mock_actions import MockActionSilo

from .fixtures import startup, chaos_config # DO NOT REMOVE, MAGICALLY USED.


def test_save_action() -> None:
    item = MockActionSilo.user_action()
    store = Services.get(ActionStore)
    store.save(item, item.filename)

def test_load_action() -> TransformAction:
    item = MockActionSilo.user_action()
    store = Services.get(ActionStore)
    store.save(item, item.filename)

    loaded = store.load(item.filename)
    assert loaded is not None
    assert loaded == item
    return loaded

def test_load_action_directory():

    store = Services.get(ActionStore)
    items = store.load_all()

    assert len(items) > 0
    assert items[0].filename is not None

    item = items[0]
    store.save(item, item.filename)
    loaded = store.load(item.filename)

    assert item == loaded

def test_save_pipeline() -> None:
    item = MockPipelineSilo.user_pipeline()
    store = Services.get(PipelineStore)
    store.save(item, item.filename)

def test_load_pipeline() -> Pipeline:
    item = MockPipelineSilo.user_pipeline()
    store = Services.get(PipelineStore)
    store.save(item, item.filename)

    loaded = store.load(item.filename)
    assert loaded is not None
    return loaded

def test_load_pipeline_directory():
    store = Services.get(PipelineStore)
    items = store.load_all()
    print(items)

    assert len(items) > 0
    assert items[0].filename is not None

    item = items[0]
    store.save(item, item.filename)
    item = store.load(item.filename)

def test_update_action_reference():

    # new_filename = f"{uuid4()}.json"
    new_filename = f"action-{uuid4()}.json"
    action_store = Services.get(ActionStore)
    pipeline_store = Services.get(PipelineStore)
    file_catalog = Services.get(FileCatalog)

    try:
        action = test_load_action()
        pipeline = test_load_pipeline()
 
        print("START, within (filename/id): ")
        print(f"Action: {action.filename}/{action.internal_id}")
        print(f"Pipeline: {pipeline.steps[0].action.filename}/{pipeline.steps[0].action.internal_id}")
        print(f"CATALOG: ", json.dumps(file_catalog.id_to_path))

        # 1. Confirm the step and step within pipeline have the same id / filename
        p_action = pipeline.steps[0].action
        assert p_action is not None
        assert action.internal_id == p_action.internal_id
        assert action.filename == p_action.filename

        # 2. Update the action to be saved under a new name.
        print("RENAMING TO: ", new_filename)
        action_store.rename(action.filename, new_filename)

        # 3. Load the action again to ensure it worked and that it shares an internal id
        action = action_store.load(new_filename)
        assert action is not None
        assert action.internal_id == p_action.internal_id
        assert action.filename is not p_action.filename
        assert action.filename == new_filename

        # 3. Attempt to load the pipeline again
        pipeline = pipeline_store.load(pipeline.filename)
        assert isinstance(pipeline, Pipeline)

        print("RELOADED, within (filename/id): ")
        print(f"Action: {action.filename}/{action.internal_id}")
        print(f"Pipeline: {pipeline.steps[0].action.filename}/{pipeline.steps[0].action.internal_id}")

        # 4. Assert that the pipeline points to the new
        p_action = pipeline.steps[0].action
        assert p_action is not None
        assert action.internal_id == p_action.internal_id
        assert action.filename == p_action.filename
        assert action.filename == new_filename

    finally:
        # Cleanup
        action_store.delete(new_filename)

    