from collections.abc import Generator

from pwdlib import PasswordHash
from fastapi.security import (
    HTTPBearer,
    OAuth2PasswordBearer,
)
from app.workflows.books.tasks.query_catalogues.z39_50_helpers import (
    configure_utf8_connection,
)
from PyZ3950.zoom import Connection
from app.services.catalogue_service import AuthorityProvider, BibliographicProvider

bearer = HTTPBearer(auto_error=False)
password_hash = PasswordHash.recommended()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/login")
require_token = oauth2_scheme


def _close_zoom_connection(connection: Connection | None) -> None:
    if connection is None:
        return
    close_method = getattr(connection, "close", None)
    if callable(close_method):
        try:
            close_method()
        except Exception:
            pass


def get_AUT_zoom_connection(
    provider: AuthorityProvider,
    backend: str = "z3950",
) -> Generator[Connection | None, None, None]:
    connection = None
    needs_connection = provider == AuthorityProvider.AUT and backend == "z3950"
    if needs_connection:
        connection = Connection("aleph.nkp.cz", 9991)
        connection.databaseName = "AUT"
        # Configure UTF-8
        configure_utf8_connection(connection)
    try:
        yield connection
    finally:
        _close_zoom_connection(connection)


def get_bibliographic_zoom_connection(
    provider: BibliographicProvider,
) -> Generator[Connection | None, None, None]:
    connection = None
    provider = provider.value

    if provider == "SKC":
        connection = Connection("aleph.nkp.cz", 9991)
        connection.databaseName = "SKC"
        configure_utf8_connection(connection)
    elif provider == "MZK01":
        connection = Connection("aleph.mzk.cz", 9991)
        connection.databaseName = "MZK01-UTF"
        configure_utf8_connection(connection)
    elif provider == "MZK03":
        connection = Connection("aleph.mzk.cz", 9991)
        connection.databaseName = "MZK03-UTF"
        configure_utf8_connection(connection)
    elif provider == "NKC":
        connection = Connection("aleph.nkp.cz", 9991)
        connection.databaseName = "NKC"
        configure_utf8_connection(connection)
    elif provider == "LOC":
        connection = Connection("lx2.loc.gov", 210)
        connection.databaseName = "LCDB"
        connection.elementSetName = "F"
        configure_utf8_connection(connection)
    elif provider == "SUDOC":
        connection = Connection("carmin.sudoc.abes.fr", 210)
        connection.databaseName = "abes-z39-public"
        connection.elementSetName = "F"
        configure_utf8_connection(connection)

    try:
        yield connection
    finally:
        _close_zoom_connection(connection)
