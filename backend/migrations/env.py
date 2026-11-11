"""Alembic environment: migrates the database in V2T_DATABASE_URL, or a connection passed in."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

from app.adapters.storage.sql import build_engine
from app.adapters.storage.tables import metadata
from app.core.config import get_settings

config = context.config
if config.config_file_name is not None and config.attributes.get("configure_logging", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def run(connection: Connection) -> None:
    """Run the pending migrations on one connection."""
    context.configure(
        connection=connection,
        target_metadata=metadata,
        compare_type=True,
        # SQLite (unit tests) cannot ALTER most things; batch mode recreates the table
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline (--sql) migrations are not supported; run against a database.")

connection = config.attributes.get("connection")
if connection is not None:
    run(connection)
else:
    engine = build_engine(get_settings().database_url)
    with engine.connect() as conn:
        run(conn)
    engine.dispose()
