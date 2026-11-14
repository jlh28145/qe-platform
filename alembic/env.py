from sqlalchemy import create_engine, pool

from alembic import context
from qe_platform.db import Base, Settings


def run() -> None:
    if context.is_offline_mode():
        context.configure(
            url=Settings().database_url, target_metadata=Base.metadata, literal_binds=True
        )
        with context.begin_transaction():
            context.run_migrations()
    else:
        engine = create_engine(Settings().database_url, poolclass=pool.NullPool)
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
        engine.dispose()


run()
