import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Import models so metadata is complete, and honour DATABASE_URL (postgres:// -> postgresql+psycopg://)
from app.config import settings as app_settings
import app.db as _db_models  # noqa: F401  (defines Base + all tables)
from app.db import Base

_url = _db_models._db_url if hasattr(_db_models, "_db_url") else app_settings.database_url
config.set_main_option("sqlalchemy.url", _url)
target_metadata = Base.metadata

def run_migrations_offline():
    context.configure(url=_url, target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online():
    connectable = engine_from_config(config.get_section(config.config_ini_section, {}), prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
