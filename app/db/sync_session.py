from contextlib import contextmanager
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

sync_engine = create_engine(
    settings.sync_database_url,
    pool_size=settings.worker_pool_size,
    max_overflow=settings.worker_max_overflow,
    pool_pre_ping=True,
    pool_recycle=settings.pool_recycle,
    connect_args={"connect_timeout": settings.connect_timeout},
)

SyncSessionFactory = sessionmaker(bind=sync_engine)


@contextmanager
def get_sync_session() -> Generator[Session, None, None]:
    with SyncSessionFactory() as session:
        yield session
