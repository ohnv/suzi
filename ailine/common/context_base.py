import traceback

from types import TracebackType
from typing import Protocol, override

from ailine.common.database import DatabaseManager, DatabaseProtocol, DatabaseSerializableProtocol
from ailine.common.services import Services

class ContextBaseProtocol[T: DatabaseSerializableProtocol](Protocol):

    async def __aenter__(self) -> ContextBaseProtocol[T]: ...
    async def __aexit__(self, exc_type, exc_val, exc_tb): ... #type: ignore

    async def create(self, model: T) -> T | None: ...
    async def read_all(self) -> list[T]: ...
    async def read(self, id: int) -> T | None: ...
    async def update(self, model: T) -> None: ...

class ContextBase[T: DatabaseSerializableProtocol](ContextBaseProtocol[T]):
    """
    Provides higher level access to models which implement the
    DatabaseSerializableProtocol. Calls can be chained together using Python
    'Context Managers' which will automatically create and commit/rollback a
    transaction.

    It is also possible to work directly with the contained 'db' property when you need
    lower level access in a convenient location - this also works with the context
    manager functionality.
    """

    # Locking happens here on the transaction level
    _transient_db: DatabaseProtocol | None
    _db_manager: DatabaseManager
    _type: type[T]

    @property
    def db(self) -> DatabaseProtocol:
        assert self._transient_db is not None, "_transient_db is None. Ensure to use within 'async with' context."
        return self._transient_db

    def __init__(self, type: type[T]):
        self._db_manager = Services.get(DatabaseManager)
        self._transient_db = None
        self._type = type


    async def __aenter__(self):
        self._transient_db = await self._db_manager.acquire()
        await self._transient_db.begin_transaction()
        return self

    async def __aexit__(self, 
                        exc_type: type[BaseException] | None,
                        exc_val: BaseException | None,
                        exc_tb: TracebackType | None):
        assert self._transient_db is not None, "self._transient_db was NONE. Did you manually dispose it by accident?"

        try:
            if exc_type is None:
                await self._transient_db.commit()
            else:
                print(f"__aexit__: Exception encountered: {exc_type.__name__}: {exc_val}")
                print(f"Exception traceback:\n{''.join(traceback.format_tb(exc_tb))}")
                await self._transient_db.rollback()
        except Exception as e:
            # Catch errors during commit/rollback themselves
            print(f"__aexit__: ERROR during commit/rollback: {type(e).__name__}: {e}")
            print(f"Traceback:\n{traceback.format_exc()}")
            raise
        finally:
            self._transient_db = None
            await self._db_manager.release()

    @override
    async def create(self, model: T) -> T | None:
        assert self._transient_db is not None, "self._transient_db was None. Must use 'async with'"
        res = await self._transient_db.insert_single(self._type, model)
        return res

    @override
    async def read_all(self) -> list[T]:
        assert self._transient_db is not None, "self._transient_db was None. Must use 'async with'"
        return await self._transient_db.query(
            self._type,
            f"SELECT * FROM {self._type.table_name()}")

    @override
    async def read(self, id: int) -> T | None:
        assert self._transient_db is not None, "self._transient_db was None. Must use 'async with'"
        return await self._transient_db.query_single(
            self._type,
            f"SELECT * FROM {self._type.table_name()} WHERE id = ?",
            parameters=[id])

    @override
    async def update(self, model: T) -> None:
        assert self._transient_db is not None, "self._transient_db was None. Must use 'async with'"
        return await self._transient_db.update_single(model)
