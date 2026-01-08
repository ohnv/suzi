from typing import override
from ailine.common.store import StoreBase
from ailine.core.action.models import TransformAction


class ActionStore(StoreBase[TransformAction]):

    def __init__(self, root_dir: str, project: str):
        super().__init__(root_dir, TransformAction, project)
        
    @override
    @classmethod
    def _directory(cls) -> str:
        return "actions"
    
    @override
    def save(self, model: TransformAction, filename: str) -> None:
        if not filename.endswith(".json"):
            filename += ".json"
            
        super().save(model, filename)

    @override
    def rename(self, old_filename: str, new_filename: str):

        if not new_filename.endswith(".json"):
            new_filename += ".json"

        if old_filename == new_filename:
            return
        
        item = self.load(old_filename)
        if item is None:
            self._echo.info("Attempted to rename a file at a path which resulted in null data.")
            self._echo.info(f"Filename was: {old_filename}")
            return

        super().rename(old_filename, new_filename)
    
