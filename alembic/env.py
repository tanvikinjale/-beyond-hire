"""Connects Alembic to this app: which database to change, and which models to compare it with."""
from logging.config import fileConfig

from alembic import context

from app.core.database import get_engine
from app.core.models import Base

fileConfig(context.config.config_file_name, disable_existing_loggers=False)

if context.is_offline_mode():
    raise SystemExit("Offline (--sql) mode is not set up. Run against a real database.")


def include_name(name, kind, parents):
    """Leave LangGraph's tables alone: they aren't in our models, but they aren't a mistake either."""
    return not (kind == "table" and name.startswith("checkpoint"))


with get_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_server_default=True,
                      include_name=include_name)
    with context.begin_transaction():
        context.run_migrations()
