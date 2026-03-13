from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.core.settings import get_common_settings

settings = get_common_settings()

engine = create_async_engine(
    settings.database_uri,
    echo=False,  # Set to False in production
    future=True,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)
