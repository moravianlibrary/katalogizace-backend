from pwdlib import PasswordHash
from fastapi.security import (
    HTTPBearer,
    OAuth2PasswordBearer,
)
from app.workflows.tasks.query_catalogues.z39_50_helpers import (
    configure_utf8_connection,
)
from PyZ3950.zoom import Connection
from app.core.dependencies import get_db
bearer = HTTPBearer(auto_error=False)
password_hash = PasswordHash.recommended()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/login")
require_token = oauth2_scheme


def get_AUT_zoom_connection():
    connection = Connection("aleph.nkp.cz", 9991)
    connection.databaseName = "AUT"
    # Configure UTF-8
    configure_utf8_connection(connection)
    return connection


def get_NKC_zoom_connection():
    connection = Connection("aleph.nkp.cz", 9991)
    connection.databaseName = "NKC"
    # Configure UTF-8
    configure_utf8_connection(connection)
    return connection


def get_SKC_zoom_connection():
    connection = Connection("aleph.nkp.cz", 9991)
    connection.databaseName = "SKC"
    # Configure UTF-8
    configure_utf8_connection(connection)
    return connection


def get_LOC_zoom_connection():
    connection = Connection("lx2.loc.gov", 210)
    connection.databaseName = "LCDB"
    connection.elementSetName = "F"
    # Configure UTF-8
    configure_utf8_connection(connection)
    return connection


def get_SUDOC_zoom_connection():
    connection = Connection("carmin.sudoc.abes.fr", 210)
    connection.databaseName = "abes-z39-public"
    connection.elementSetName = "F"
    configure_utf8_connection(connection)
    return connection
