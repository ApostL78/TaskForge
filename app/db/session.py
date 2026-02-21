from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings

async_engine = create_async_engine(
    settings.database_url,
    pool_size=settings.api_pool_size,
    max_overflow=settings.api_max_overflow,
    pool_pre_ping=True,
    pool_recycle=settings.pool_recycle,
    connect_args={
        "server_settings": {"jit": "off"},
        "timeout": settings.connect_timeout,
    },
)

AsyncSessionFactory = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionFactory() as session:
        yield session
