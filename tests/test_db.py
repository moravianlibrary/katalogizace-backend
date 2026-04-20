import app.models  # noqa: F401
from sqlalchemy import StaticPool, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database.base import Base
from app.domain.enums.user import UserPermission, UserRole
from app.models.user import Permission, Role


DATABASE_URL = "sqlite://"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,  # jedna in-memory DB instance pro test run
)

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

"""
Dependency chain:

endpoints get their dependencies (services) with dependency injection
FastAPI resolves them in the following way:
1. Router asks for `UserService` (Depends(UserService))
2. UserService asks UserRepository (Depends(UserRepository))
3. UserRepository asks for DB session (Depends(get_db))

nejjednodussi je udelat override get_db a nechat fastAPI at
udela zbytek pres DI
"""


class AsyncSessionAdapter:
    """
    Minimal async-like adapter over SQLAlchemy sync Session.
    """

    def __init__(self, session: Session):
        self._session = session

    async def execute(self, *args, **kwargs):
        return self._session.execute(*args, **kwargs)

    async def get(self, *args, **kwargs):
        return self._session.get(*args, **kwargs)

    def add(self, *args, **kwargs):
        return self._session.add(*args, **kwargs)

    async def flush(self, *args, **kwargs):
        self._session.flush(*args, **kwargs)

    async def commit(self):
        self._session.commit()

    async def rollback(self):
        self._session.rollback()

    async def refresh(self, *args, **kwargs):
        self._session.refresh(*args, **kwargs)

    async def delete(self, *args, **kwargs):
        self._session.delete(*args, **kwargs)


# setup pro kazdy test
def reset_database() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    with TestingSessionLocal() as session:
        session.add_all([Role(name=role.value) for role in UserRole])
        session.add_all([Permission(name=perm.value) for perm in UserPermission])
        session.commit()


# override get_db
def get_test_session():
    session = TestingSessionLocal()
    try:
        yield AsyncSessionAdapter(session)
    finally:
        session.close()
