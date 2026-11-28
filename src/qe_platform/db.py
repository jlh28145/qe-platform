import uuid
from datetime import datetime

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import Request
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import CheckConstraint, DateTime, Engine, String, Uuid, create_engine, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QE_")
    database_url: str = "postgresql+psycopg://localhost/qe"


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("slug ~ '^[a-z0-9][a-z0-9-]{0,79}$'", name="ck_projects_slug"),
        CheckConstraint("length(trim(name)) > 0", name="ck_projects_name"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def application_engine() -> Engine:
    """One bounded, lazy-connecting pool per application instance/worker."""
    return create_engine(
        Settings().database_url,
        connect_args={"connect_timeout": 3},
        isolation_level="READ COMMITTED",
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=5,
    )


def pooled_engine(request: Request) -> Engine:
    engine = getattr(request.app.state, "database_engine", None)
    if not isinstance(engine, Engine):
        from qe_platform.errors import DomainError

        raise DomainError(503, "DATABASE_UNAVAILABLE", "Application database is not started")
    return engine


def database_ready(engine: Engine) -> bool:
    try:
        # Supplied server runs from the checkout/image containing the migration scripts.
        heads = set(ScriptDirectory.from_config(Config("alembic.ini")).get_heads())
        with engine.connect() as connection:
            actual: set[str] = set(
                connection.execute(text("SELECT version_num FROM alembic_version")).scalars()
            )
        return bool(heads) and actual == heads
    except Exception:
        return False
