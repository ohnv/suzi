from pathlib import Path
import inspect

from ailine.constants import ROOT_DIR


class SQL:
    """
    A simple utility for loading SQL from files. File content is cached on first load.

    ```python
    from ailine.sql import SQL

    # Load relative to the current file
    query = SQL.relative("queries/get_users.sql")
    query = SQL.relative("../shared/common_query.sql")

    # Load relative to project root (ROOT_DIR)
    query = SQL.root("db_scripts/migrations/001_init.sql")
    query = SQL.root("db_scripts/people/query_doctors.sql")
    ```
    """
    _cache: dict[str, str] = dict()

    @classmethod
    def relative(cls, path: str) -> str:
        caller_frame = inspect.stack()[1]
        caller_dir = Path(caller_frame.filename).parent
        full_path = (caller_dir / path).resolve()
        return cls._load(full_path)

    @classmethod
    def root(cls, path: str) -> str:
        full_path = (Path(ROOT_DIR) / path).resolve()
        return cls._load(full_path)

    @classmethod
    def _load(cls, path: Path) -> str:
        key = str(path)
        if key not in cls._cache:
            cls._cache[key] = path.read_text()
        return cls._cache[key]