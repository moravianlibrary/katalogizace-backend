from collections.abc import Generator

from pwdlib import PasswordHash
from fastapi.security import (
    HTTPBearer,
    OAuth2PasswordBearer,
)
from app.workflows.tasks.query_catalogues.z39_50_helpers import (
    configure_utf8_connection,
)
from PyZ3950.zoom import Connection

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
            # Best-effort cleanup; do not fail request teardown on close errors.
            pass


def get_AUT_zoom_connection(
    provider: str,
    backend: str = "z3950",
) -> Generator[Connection | None, None, None]:
    connection = None
    needs_connection = provider == "aut" and backend == "z3950"
    if needs_connection:
        connection = Connection("aleph.nkp.cz", 9991)
        connection.databaseName = "AUT"
        # Configure UTF-8
        configure_utf8_connection(connection)
    try:
        yield connection
    finally:
        _close_zoom_connection(connection)


def get_NKC_zoom_connection(provider: str) -> Generator[Connection | None, None, None]:
    connection = None
    if provider == "nkc":
        connection = Connection("aleph.nkp.cz", 9991)
        connection.databaseName = "NKC"
        # Configure UTF-8
        configure_utf8_connection(connection)
    try:
        yield connection
    finally:
        _close_zoom_connection(connection)


def get_SKC_zoom_connection(provider: str) -> Generator[Connection | None, None, None]:
    connection = None
    if provider == "skc":
        connection = Connection("aleph.nkp.cz", 9991)
        connection.databaseName = "SKC"
        # Configure UTF-8
        configure_utf8_connection(connection)
    try:
        yield connection
    finally:
        _close_zoom_connection(connection)


def get_LOC_zoom_connection(provider: str) -> Generator[Connection | None, None, None]:
    connection = None
    if provider == "loc":
        connection = Connection("lx2.loc.gov", 210)
        connection.databaseName = "LCDB"
        connection.elementSetName = "F"
        # Configure UTF-8
        configure_utf8_connection(connection)
    try:
        yield connection
    finally:
        _close_zoom_connection(connection)


def get_SUDOC_zoom_connection(
    provider: str,
) -> Generator[Connection | None, None, None]:
    connection = None
    if provider == "sudoc":
        connection = Connection("carmin.sudoc.abes.fr", 210)
        connection.databaseName = "abes-z39-public"
        connection.elementSetName = "F"
        configure_utf8_connection(connection)
    try:
        yield connection
    finally:
        _close_zoom_connection(connection)
