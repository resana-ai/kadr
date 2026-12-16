from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session


def create_sessionmaker(
    url: str,
    *,
    pool_size: int = 10,
    max_overflow: int = 5,
    session_class: type[Session] = Session,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(
        url,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_pre_ping=True,
        pool_recycle=1800,
    )
    return engine, async_sessionmaker(
        engine, expire_on_commit=False, sync_session_class=session_class
    )
