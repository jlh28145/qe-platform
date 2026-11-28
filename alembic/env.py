from sqlalchemy import create_engine, pool

import qe_platform.evidence.models  # noqa: F401
import qe_platform.gates.models  # noqa: F401
import qe_platform.ingestion.models  # noqa: F401
from alembic import context
from qe_platform.contexts import persistence  # noqa: F401
from qe_platform.db import Base, Settings
from qe_platform.execution import attempt_models  # noqa: F401
from qe_platform.execution import models as execution_models  # noqa: F401
from qe_platform.plans import models  # noqa: F401


def run() -> None:
    supplied_connection = context.config.attributes.get("connection")
    if supplied_connection is not None:
        context.configure(connection=supplied_connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    elif context.is_offline_mode():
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
