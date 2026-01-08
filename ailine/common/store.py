from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Annotated
from uuid import uuid4

from ailine.common.echo import Echo
from ailine.common.file_manager import FileCatalog, LocalFileManager
from ailine.common.serialization import JsonSerializable, NoRead, NoWrite
from ailine.common.services import Services

# TODO: Improve error handling (e.g. difference between file not found, file
# malformed etc)

@dataclass
class StoreModel(JsonSerializable):
    internal_id: str
    """Used to track file-to-file references in the event the user renames a file."""

    filename: Annotated[str, NoRead, NoWrite] = field(default="")
    """The current filename of the loaded model. Not intended to be overwritten."""


class StoreBase[T: StoreModel](ABC):
    """
    Provides CRUD-functions for file-based classes. Wraps some additional functionality
    around general file operations, like tracking an internal id within an in-memory
    file catalog. Intended to be a base class.
    """

    _root_dir: str
    _type: type[T]
    _project: str

    _files: LocalFileManager
    _file_catalog: FileCatalog

    _echo: Echo

    def __init__(self, root_dir: str, type: type[T], project: str):
        self._root_dir = root_dir
        self._type = type
        self._project = project
        self._files = LocalFileManager(root_dir)
        self._echo = Services.get(Echo)
        self._file_catalog = Services.get(FileCatalog)

    @classmethod
    @abstractmethod
    def _directory(cls) -> str:
        """Subclass override: Relative dir for this type (e.g., 'transforms')."""
        raise NotImplementedError

    def load_all(self) -> list[T]:
        files_models = self._files.load_json_in_directory(
            self._inner_path(),
            self._type
        )

        models_only: list[T] = []
        for fm in files_models:
            model = fm.model
            model.filename = fm.file_name
            models_only.append(model)

        s = sorted(models_only, key=lambda m: m.filename)

        return s

    def load(self, filename: str) -> T | None:
        """
        Attempts to load the file. If it does not exist, or the data was malformed such
        that it could not be transformed into the required object, will return 'None'
        """
        res = self._files.load_file(
            self._type,
            self.final_path(filename))

        if not isinstance(res, self._type):
            return None

        res.filename = filename
        return res

    def save(self, model: T, filename: str) -> None:
        final_path = self.final_path(filename)
        _ = self._files.write_out(model, final_path)
        self._file_catalog.set_reference(final_path, model.internal_id)

    def clone(self, model: T, filename: str) -> None:
        clone = self._type.from_dict(model.to_dict())
        assert clone is not None
        clone.internal_id = str(uuid4())
        clone.filename = filename
        self.save(clone, filename)

    def delete(self, filename: str) -> None:
        self._files.delete_file(self.final_path(filename))
        self._file_catalog.delete_reference(self.final_path(filename))

    def rename(self, old_filename: str, new_filename: str):
        """
        Renames the original file. If needed, re-links underlying referenced data shared
        between Actions, Pipelines and so on[1].

        [1]: Note that inheriting classes must implement this behavior as required, it
             is not automatic!
        """
        self._files.rename_file(
            self.final_path(old_filename),
            self.final_path(new_filename),
        )

        self._file_catalog.update_reference(
            self.final_path(old_filename),
            self.final_path(new_filename))

    def already_exists(self, filename: str) -> bool:
        return self._files.exists(self.final_path(filename))

    def _inner_path(self):
        return f"/user_data/{self._project}/{self._directory()}"

    def final_path(self, filename: str) -> str:
        return f"{self._inner_path()}/{filename}"
