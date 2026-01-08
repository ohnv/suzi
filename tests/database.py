from pathlib import Path
from ailine.common.database import Database, DatabaseMigrations


async def test_initialize_db():
    """Tests initializing an empty database and closing it."""
    db = Database("tests/user_data", "default", "test-db")
    await db.initialize()
    await db.close()

async def test_run_db_migration(tmp_path: Path) -> None:
    """
    Specifically tests running the initial schema migrations without needing any other 
    fixtures. Do not use in combination with the db fixture!
    """
    database = Database(str(tmp_path), "default", "test-db")
    await database.initialize()
    migrations = DatabaseMigrations(database)
    await migrations.perform_migrations()