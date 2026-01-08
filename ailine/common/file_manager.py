import json
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from ailine.common.echo import Echo
from ailine.common.serialization import (
    JsonSerializable,
    to_dict_excluding_no_read,
    to_dict_excluding_no_write,
)
from ailine.common.services import Services


@dataclass
class FileAndModel[T]:
    """Pairs a filename with a file. Used when bulk-loading from directories."""
    file_name: str
    model: T


class LocalFileManager:

    root_dir: str

    def __init__(self, root_dir: str):
        self.root_dir = root_dir

    def write_out(self, model: JsonSerializable, file_path: str) -> bool:

        # 1. Convert existing model to json (dict), excluding 'NoWrite' props
        dict_ = to_dict_excluding_no_write(model)

        full_path = Path(f"{self.root_dir}/{file_path}")
            
        # Create directory if it doesn't exist
        full_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            with open(full_path, 'w', encoding='utf-8') as f:
                json.dump(dict_, f, indent=2, ensure_ascii=False)
            return True
                        
        except (TypeError, AttributeError, OSError) as e:
            raise Exception(f"Warning: Failed to save {full_path}: {e}")
        
    def load_file[T: JsonSerializable](self, model_type: type[T], file_path: str) -> T | None:
        path = Path(f"{self.root_dir}/{file_path}")

        if not path.exists():
            return None
        
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)  
                item =  to_dict_excluding_no_read(model_type, data)
                assert isinstance(item, model_type)
                return item
                        
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            print(f"Warning: Failed to load {file_path}: {e}")
            raise e
        
    def delete_file(self, file_path: str) -> None:
        path = Path(f"{self.root_dir}/{file_path}")
        path.unlink(missing_ok=True)

    def rename_file(self, old_file: str, new_file: str):
        old_path = Path(f"{self.root_dir}/{old_file}")
        new_path = Path(f"{self.root_dir}/{new_file}")
        
        # Check if the old file exists
        if not old_path.exists():
            raise FileNotFoundError(f"File '{old_file}' does not exist")
        
        # Check if a file with the new name already exists
        if new_path.exists():
            raise FileExistsError(f"File '{new_file}' already exists")
        
        _ = old_path.rename(new_path)

    def load_json_in_directory[T: JsonSerializable](self, path: str, model_type: type[T]) -> list[FileAndModel[T]]:
        """
        Loads all json files/models found within the given directory. Does zero 
        checks to ensure the models are of a particular format
        """   
        directory_path = Path(f"{self.root_dir}/{path}")

        # Return empty list if directory doesn't exist
        if not directory_path.exists():
            return []

        # Load all JSON files from the directory
        items: list[FileAndModel[T]] = []
        for file_path in directory_path.glob("*.json"):
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    item =  to_dict_excluding_no_read(model_type, data)
                    assert isinstance(item, model_type)
                    items.append(FileAndModel(str(file_path.name), item))
                        
            except (json.JSONDecodeError, KeyError, TypeError) as e:
                print(f"Warning: Failed to load {file_path}: {e}")
                raise e
        
        return items
    
    def exists(self, filename: str):
        exists = Path(f"{self.root_dir}/{filename}").exists()
        return exists

class FileCatalog:
    """
    Stores an in-memory cache of file names to internal ids. Used when 
    re-linking missing references. This can happen after a file is renamed 
    outside of (or even within) the app.
    """
    root_dir: str
    project: str
    full_dir: Path

    path_to_id: dict[str, str]
    id_to_path: dict[str, str]

    _echo: Echo
    
    def __init__(self, root_dir: str, project: str):
        self.root_dir = root_dir
        self.project = project
        self.full_dir = Path(f"{self.root_dir}/user_data/{self.project}")

        self.path_to_id = dict()
        self.id_to_path = dict()
        self._echo = Services.get(Echo)

    def scan(self):
        self.scan_folder(self.full_dir)

    def scan_folder(self, relative_path: Path):
        """
        Catalogs all found items (with an id) in the given folder.
        """
        full_path = self.full_dir / Path(f"{relative_path}")
        for file_path in full_path.rglob("*.json"):
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                    internal_id = cast(str | None, data.get("internal_id"))
                    if internal_id is None:
                        continue
                    
                    half_path = f"user_data/{self.project}/{file_path.name}"
                    self.set_reference(half_path, internal_id)
                        
            except (json.JSONDecodeError, KeyError, TypeError) as e:
                self._echo.info(f"Failed to scan folder at: {file_path}: {e}")
                raise

    def set_reference(self, file_path: str, internal_id: str):
        self.path_to_id[file_path] = internal_id
        self.id_to_path[internal_id] = file_path

    def delete_reference(self, path: str):

        internal_id = self.path_to_id.get(path)
        if internal_id is None:
            # Not much we can do in this situation really.
            self._echo.info(
                "Attempted to retrieve an internal_id for an item no longer in the file catalog.\n" +
                "This may indicate corruption, with the user having cloned the file outside the app.")
            return
        
        del self.path_to_id[path]
        del self.id_to_path[internal_id]

    def update_reference(self, old_path: str, new_path: str) -> None:
        internal_id = self.path_to_id.get(old_path)
        if internal_id is None:
            # Not much we can do in this situation really.
            # IDEA: We COULD supply the internal_id to this function...
            self._echo.info(
                "Attempted to retrieve an internal_id for an item no longer in the file catalog.\n" +
                "This may indicated corruption, with the user having cloned the file outside the app.")
            return

        self.delete_reference(old_path)
        self.set_reference(new_path, internal_id)

        
