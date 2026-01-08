import asyncio
import aiosqlite
from pathlib import Path
from typing import ClassVar, Protocol, Self, TypeAlias, cast, override
from collections.abc import Iterable
from warnings import deprecated

from ailine.common.echo import Echo
from ailine.common.serialization import JsonValue, remove_no_read, remove_no_write
from ailine.common.services import Services
from ailine.common.utils import jitter
from ailine.constants import ROOT_DIR

SqliteRowDict: TypeAlias = dict[str, JsonValue]

class DatabaseSerializationException(Exception):
    row_id: int
    inner_exception: Exception
    def __init__(self, id: int, ex: Exception):
        self.row_id = id
        self.inner_exception = ex
        super().__init__()

class DatabaseSerializableProtocol(Protocol):

    id: int | None # Can be None before insertion when using autoincrement ID's

    @classmethod
    def table_name(cls) -> str: ...

    @classmethod
    def from_row(cls, sqlite_row: SqliteRowDict) -> Self: ...

    def to_row(self) -> SqliteRowDict: ...


class DatabaseProtocol(Protocol):

    conn: aiosqlite.Connection | None

    @property
    def sqlite_file(self) -> str:
        ...

    async def initialize(self) -> None: ...
    async def close(self) -> None: ...
    """!!! DO NOT CLOSE MANUALLY IF USING WITH ContextBase !!!"""

    async def begin_transaction(self): ...
    async def commit(self): ...
    async def rollback(self): ...

    async def execute(self, query: str, parameters: Iterable[JsonValue] | None = None) -> int: ...
    async def executescript(self, query: str): ...

    @deprecated("Use the SQL utility class (sql_import) to load files as plain strings instead.")
    async def execute_file(self, file_name: str): ...
    async def query[T: DatabaseSerializableProtocol](
            self,
            type: type[T],
            query: str,
            parameters: Iterable[JsonValue] | None = None) -> list[T]:
        ...

    async def query_single[T: DatabaseSerializableProtocol](
            self,
            type: type[T],
            query: str,
            parameters: Iterable[JsonValue] | None = None) -> T | None:
        ...

    async def query_single_scalar[T: int | str | float | bool](
            self,
            type: type[T],
            query: str,
            parameters: Iterable[JsonValue] | None = None) -> T | None:
        ...

    async def insert_single[T: DatabaseSerializableProtocol](self, type: type[T], data: T) -> T | None:
        """
        Executes an INSERT query, returns the model instance with the auto-generated ID.
        """
        ...

    async def insert_multiple[T: DatabaseSerializableProtocol](
            self, type: type[T], models: list[T]) -> list[T] | None:
        """
        Executes a series of INSERT queries within a transaction, and returns all
        inserted models (having been retrieved from the database post-insert)
        """
        ...

    async def update_single(self, data: DatabaseSerializableProtocol) -> None: # type: ignore
        ...


class Database(DatabaseProtocol):

    _root_dir: str
    _project: str
    _database: str
    echo: Echo
    _sqlite_file: Path
    conn: aiosqlite.Connection | None

    RETRY_ATTEMPTS: ClassVar[int] = 5

    @property
    @override
    def sqlite_file(self) -> str:
        return str(self._sqlite_file)

    def __init__(self, root_dir: str, project: str, database: str):
        self._root_dir = root_dir
        self._project = project
        self._database = database

        full_path = root_dir + f"/user_data/{project}/db/{database}.db"
        self._sqlite_file = Path(full_path)

        self.echo = Services.get(Echo)
        self.echo.info(f"harlequin -a sqlite \"{self._sqlite_file}\" --theme gruvbox")

        # Create directory if it doesn't exist
        self._sqlite_file.parent.mkdir(parents=True, exist_ok=True)

        self.conn = None

    @override
    async def initialize(self, attempt: int = 0) -> None:
        """
        Initialize the underlying database connection and set some defaults.
        """
        # Required to be called before using the database, as aiosqlite async methods do
        # not work within the non-async __init__ function (unlike it C# where we can
        # just manually wait for them in sync code).
        try:
            self.conn = await aiosqlite.connect(self._sqlite_file)
        except aiosqlite.OperationalError as ops_ex:
            # In the event we have issues connecting to the DB (too many file
            # handlers etc) we go into a backoff loop.
            self.echo.warning("Unable to connect to database, retrying...")
            if ops_ex.sqlite_errorcode == 14 and attempt < self.RETRY_ATTEMPTS:
                await jitter(0.5*attempt, 1*attempt)
                await self.initialize(attempt + 1)
                return
            else:
                ops_ex.add_note(f"Attempted to re-initialize {self.RETRY_ATTEMPTS} times. Failing...")
                raise ops_ex

        # ref: https://sqlite.org/pragma.html#pragma_foreign_keys
        _ = await self.conn.execute('PRAGMA foreign_keys = ON')  # Enable FK's

        # ref: https://sqlite.org/wal.html
        _ = await self.conn.execute("PRAGMA journal_mode = WAL") # Write-Ahead-Logging

        # ref: https://sqlite.org/c3ref/busy_timeout.html
        _ = await self.conn.execute('PRAGMA busy_timeout=30000')  # cumulative ms

        # ref: https://sqlite.org/pragma.html#pragma_synchronous
        _ = await self.conn.execute("PRAGMA synchronous = OFF")  # Least-strict

        self.conn.row_factory = aiosqlite.Row

    @override
    async def close(self) -> None:
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        await self.conn.close()

    @override
    async def begin_transaction(self):
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        _ = await self.conn.execute('BEGIN')

    @override
    async def commit(self):
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        await self.conn.commit()

    @override
    async def rollback(self):
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        await self.conn.rollback()

    @override
    async def execute(self, query: str, parameters: Iterable[JsonValue] | None = None) -> int:
        """
        Executes the given code. Returns the number of rows affected by the
        query (if any). Use 'query' if you are doing a SELECT etc.
        """
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        res = await self.conn.execute(query, parameters)
        return res.rowcount

    @override
    async def executescript(self, query: str):
        """
        Similar to 'execute' except:
            - Works with multi-statement SQL queries
            - Doesn't accept parameters
        """
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        _ = await self.conn.executescript(query)

    @override
    @deprecated("Use the SQL utility class (sql_import) to load files as plain strings instead.")
    async def execute_file(self, file_name: str):
        """Execute the code in the given SQL file. """
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"

        # We do not use self.directory here because db_scripts is always relative to the
        # root of the 'ailine' app itself - which is what the ROOT_DIR constant points
        # to. This means even for tests, we want to run the real db_scripts folder!
        directory = ROOT_DIR + "/db_scripts"
        file_path = Path(directory) / file_name
        with open(file_path, 'r', encoding='utf-8') as f:
            sql = f.read()
            _ = await self.conn.executescript(sql) # type: ignore

    @override
    async def query[T: DatabaseSerializableProtocol](
            self,
            type: type[T],
            query: str,
            parameters: Iterable[JsonValue] | None = None) -> list[T]:
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        cursor = await self.conn.cursor()
        res = await cursor.execute(query, parameters)
        rows = await res.fetchall()

        return [type.from_row(remove_no_read(type, dict(row))) for row in rows]

    @override
    async def query_single[T: DatabaseSerializableProtocol](
            self,
            type: type[T],
            query: str,
            parameters: Iterable[JsonValue] | None = None) -> T | None:
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        curr = await self.conn.cursor()
        res = await curr.execute(query, parameters)
        row = await res.fetchone()

        if row is None:
            return None

        as_dict = dict(row)
        slim = remove_no_read(type, as_dict)
        return type.from_row(slim)

    @override
    async def query_single_scalar[T: int | str | float | bool](
            self,
            type: type[T],
            query: str,
            parameters: Iterable[JsonValue] | None = None) -> T | None:
        """Use when you want to specifically return a singular scalar value."""
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        curr = await self.conn.cursor()
        res = await curr.execute(query, parameters)
        row = await res.fetchone()

        if row is None:
            return None

        return cast(T, row[0])

    @override
    async def insert_single[T: DatabaseSerializableProtocol](self, type: type[T], data: T) -> T | None:
        """
        Executes an INSERT query, returns the model instance with the auto-generated ID.
        """
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        values = TypeMapper.get_insert_values(data)
        query = TypeMapper.generate_sql_insert(data)

        cursor = await self.conn.cursor()
        _ = await cursor.execute(query, values)
        new_id = cast(int, cursor.lastrowid)

        # Retrieve the just selected model
        fetch_query = f"SELECT * FROM {type.table_name()} WHERE id = {new_id}"
        full_row = await self.query_single(type, fetch_query)
        return full_row

    @override
    async def insert_multiple[T: DatabaseSerializableProtocol](
            self, type: type[T], models: list[T]) -> list[T] | None:
        """
        Executes a series of INSERT queries within a transaction, and returns all
        inserted models (having been retrieved from the database post-insert)
        """
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        cursor = await self.conn.cursor()

        # Insert all models and retrieve autoincrement'ed id
        # Note: At this point we are not using 'executemany' with a list because the array
        # of values to insert can change depending on the individual models (e.g. due to
        # certain nullable properties). Given that we don't insert that much, it should
        # not be a huge performance issue.
        created_ids: list[int] = []
        for model in models:
            values = TypeMapper.get_insert_values(model)
            query = TypeMapper.generate_sql_insert(model)

            _ = await cursor.execute(query, values)
            new_id = cast(int, cursor.lastrowid)
            created_ids.append(new_id)

        # Retrieve all inserted models
        placeholders = ','.join('?' * len(created_ids))
        fetch_query = f"SELECT * FROM {type.table_name()} WHERE id IN({placeholders})"
        model_list = await self.query(type, fetch_query, parameters=created_ids)
        return model_list

    @override
    async def update_single(self, data: DatabaseSerializableProtocol) -> None: # type: ignore
        assert isinstance(self.conn, aiosqlite.Connection), "Database not initialized"
        values = TypeMapper.get_update_values(data)
        query = TypeMapper.generate_sql_update(data)

        # Add WHERE clause with parameterized id
        query_with_where = query + f" WHERE id = {data.id}"

        curr = await self.conn.cursor()
        _ = await curr.execute(query_with_where, values)


class DatabaseMigrations:
    """
    Used purely to run migrations (when required) before any actual databases are
    created.
    """
    _db: Database

    def __init__(self, db: Database):
        self._db = db

    async def perform_migrations(self):
        await self._db.begin_transaction()
        current_version = await self._get_schema_version()
        await self._perform_migrations(current_version)
        await self._db.commit()

    async def _get_schema_version(self) -> int:
        try:
            current_version = await self._db.query_single_scalar(
                int,
                "SELECT version FROM schema_version ORDER BY version DESC LIMIT 1"
                )

            if current_version is None:
                return 0

            return current_version

        except aiosqlite.OperationalError:
            # Table doesn't exist, this is a new database.
            # Create schema_version table and return 0
            _ = await self._db.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            return 0

    async def _set_schema_version(self, version: int):
        _ = await self._db.execute(
            """INSERT INTO schema_version (version) VALUES (?)""",
            (version,))

    async def _perform_migrations(self, current_version: int) -> None:
        # Upgrade schema as needed
        if current_version < 1:
            # Database doesn't exist, create V1 schema
            await self._db.execute_file("migrations/create_schema_v1.sql")
            await self._set_schema_version(1)


class TypeMapper:
    """
    Generates various "default" SQL insert/select/etc queries for types that implement
    the DatabaseSerializableProtocol.

    Supports the usage of NoRead and NoWrite annotations on classes to further specify
    which data should be read & written.
    """

    # TODO: Determine per-class fields upon first encounter, store in a map
    # (e.g. _type_map[type, fields]) for later quick retrieval instead of always 
    # checking annotations.

    @classmethod
    def generate_sql_insert(cls, model: DatabaseSerializableProtocol) -> str:
        """
        Generate an INSERT SQL statement for the given model, only including
        fields that are not None. Excludes any properties with the 'no_write'
        annotation.
        """
        # Get the row representation from the model (transformed data)
        row_data = model.to_row()
        row_data = remove_no_write(type(model), row_data)

        # Get all fields that have non-None values
        non_none_fields = [
            key for key, value in row_data.items()
            if value is not None
        ]

        # Build column names and placeholders
        columns = ', '.join(non_none_fields)
        placeholders = ', '.join(['?' for _ in non_none_fields])

        return f"INSERT INTO {model.table_name()} ({columns}) VALUES ({placeholders})"

    @classmethod
    def get_insert_values(cls, model: DatabaseSerializableProtocol) -> tuple[JsonValue, ...]:
        """
        Extract non-None values from model for use in conjunction with
        generate_sql_inserts(). Excludes any properties with the 'no_write'
        annotation.
        """
        row_data = model.to_row()
        row_data = remove_no_write(type(model), row_data)
        return tuple(
            value for value in row_data.values()
            if value is not None
        )

    @classmethod
    def get_update_values(cls, model: DatabaseSerializableProtocol) -> tuple[JsonValue, ...]:
        """
        Extract non-None values from model for use in conjunction with
        generate_sql_inserts(). For updates, we don't include the id, as this
        allows the user to supply their own 'WHERE ? = ?'-type clause.

        Excludes any properties with the 'no_write' annotation.
        """
        row_data = model.to_row()
        row_data = remove_no_write(type(model), row_data)
        return tuple(
            value for key, value in row_data.items()
            if value is not None and key != 'id'
        )

    @classmethod
    def generate_sql_update(cls, model: DatabaseSerializableProtocol) -> str:
        """
        Generate an UPDATE SQL statement for the given model, only including
        fields that are not None.

        Does not include the WHERE portion of the clause. Excludes any properties
        with the 'no_write' annotation.
        """
        # Get the row representation from the model (transformed data)
        row_data = model.to_row()
        row_data = remove_no_write(type(model), row_data)

        # Get all fields that have non-None values
        non_none_fields = [
            key for key, value in row_data.items()
            if value is not None
                and key != 'id' # We never want to update the ID by default...
        ]

        # Build column names and placeholders
        columns = ' = ?, '.join(non_none_fields)
        return f"UPDATE {model.table_name()} SET {columns} = ?"


class DatabaseManager:
    """
    Centrally handles passing access to a Sqlite Connection (e.g. to Contexts).

    Utilizes locking to deal with the highly parallel nature of the background
    'QueueNode' processing.
    """
    _db: DatabaseProtocol
    _lock: asyncio.Lock

    def __init__(self, db: DatabaseProtocol):
        self._db = db
        self._lock = asyncio.Lock()

    async def acquire(self) -> DatabaseProtocol:
        while self._lock.locked():
            await jitter(0.01, 0.02)

        _ = await self._lock.acquire()
        assert self._db.conn is not None, "Must initialize Database manually."
        return self._db

    async def release(self):
        self._lock.release()

    @property
    def sqlite_file(self) -> str:
        return self._db.sqlite_file


def for_in_clause[T](
        prefix: str,
        values: set[T] |
                list[T]) -> tuple[str, dict[str, T]]:
    """
    Helper function to create SQL IN clause placeholders and parameters.

    Usage:
    ```
        placeholders, params = for_in_clause("state", {'PENDING', 'ACTIVE'})

        params =
        {
            "target_id" : target_id,
            **params                    # Keyword-based unravel
        }
    ```
    """
    placeholders = ', '.join(f':{prefix}_{i}' for i in range(len(values)))
    params = {f'{prefix}_{i}': value for i, value in enumerate(values)}
    return placeholders, params
