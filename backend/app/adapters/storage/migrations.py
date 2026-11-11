"""Alembic migrations run from code: `python -m app.manage migrate`, start-up check, tests."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

# backend/migrations, next to the app package
SCRIPT_LOCATION = Path(__file__).resolve().parents[3] / "migrations"


def _config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(SCRIPT_LOCATION))
    config.attributes["configure_logging"] = False
    return config


def upgrade(engine: Engine, revision: str = "head") -> None:
    """Apply the migrations up to `revision` on the engine's database."""
    config = _config()
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, revision)


def downgrade(engine: Engine, revision: str) -> None:
    """Revert the migrations down to `revision` ("base" drops every table)."""
    config = _config()
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, revision)


def head_revision() -> str | None:
    """Latest migration in backend/migrations."""
    return ScriptDirectory.from_config(_config()).get_current_head()


def current_revision(engine: Engine) -> str | None:
    """Migration the database is at; None when it was never migrated."""
    with engine.connect() as conn:
        return MigrationContext.configure(conn).get_current_revision()


def check_up_to_date(engine: Engine) -> None:
    """Raise RuntimeError when the database is behind (or ahead of) the code."""
    current, head = current_revision(engine), head_revision()
    if current != head:
        raise RuntimeError(
            f"Database schema is at {current or 'nothing'}, the code expects {head}: "
            "run `make migrate` (Docker runs it before the API starts)"
        )
