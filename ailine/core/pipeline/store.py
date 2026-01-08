from pathlib import Path
from typing import override

from ailine.common.services import Services
from ailine.common.store import StoreBase
from ailine.core.action.store import ActionStore
from ailine.core.pipeline.models import Pipeline


class PipelineStore(StoreBase[Pipeline]):

    _action_store: ActionStore

    def __init__(self, root_dir: str, project: str):
        super().__init__(root_dir, Pipeline, project)
        self._action_store = Services.get(ActionStore)

    @override
    @classmethod
    def _directory(cls) -> str:
        return "pipelines"
    
    @override
    def save(self, model: Pipeline, filename: str) -> None:
        if not filename.endswith(".json"):
            filename += ".json"
        super().save(model, filename)

    @override
    def load(self, filename: str) -> Pipeline | None:
        """
        Attempts to load the file. If it does not exist, or the data was malformed such 
        that it could not be transformed into the required object, will return 'None'
        """
        res = self._files.load_file(
            self._type, 
            f"/user_data/{self._project}/{self._directory()}/{filename}")
    
        if not isinstance(res, self._type):
            return None

        # Reload (from file) the actions within each step
        print("PipelineStore: Pipeline is being loaded...")
        for i, step in enumerate(res.steps):
            if step.action is None:
                continue
            try:
                # Note: Only the action, NOT the batch, is updated. This is by design.
                if step.action.filename == "":
                    self._echo.info("There was an action with a null filename. Skipping reference check.")
                    continue

                loaded_action = self._action_store.load(step.action.filename)

                # Step was able to be loaded from disk, meaning reference is intact.
                if loaded_action is not None:
                    res.steps[i].action = loaded_action
                    continue

                # File not found. Check to see if we have a match within our catalog.
                self._echo.info("Probably found a step whose external file has been renamed.")
                ext_id = step.action.internal_id
                match = self._file_catalog.id_to_path.get(ext_id)
                if match is None:
                    self._echo.warning("Unable to find current match. Leaving snapshot as-is.")
                    continue
                    
                self._echo.info("Found match", match)
                filename = Path(match).name
                loaded_action = self._action_store.load(filename)

                if loaded_action is not None:
                    res.steps[i].action = loaded_action
                    self._echo.info("Relinked successfully.")
                    continue

                self._echo.warning("Even the found match was None. Leaving as is...")
   
            except Exception as ex:
                print(ex)
                raise
                
        res.filename = filename
        return res