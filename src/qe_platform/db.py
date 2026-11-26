import uuid
from datetime import datetime

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import CheckConstraint, DateTime, String, Uuid, create_engine, func, text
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


def database_ready() -> bool:
    engine = create_engine(Settings().database_url, connect_args={"connect_timeout": 2})
    try:
        with engine.connect() as connection:
            return (
                connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
                == "0003"
            )
    except Exception:
        return False
    finally:
        engine.dispose()
