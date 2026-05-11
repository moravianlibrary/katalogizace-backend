from PyZ3950 import  zoom
from typing import Dict, Any, Union
import logging
from app.catalogue.query_records_caslin import search_for_existing_records
from rich import print


logger = logging.getLogger(__name__)
FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]



conn = zoom.Connection("opac.sbn.it", 3950)
conn.databaseName = "nopac"

from app.catalogue.z39_50_helpers import (
    configure_utf8_connection,
)

configure_utf8_connection(conn)

records = search_for_existing_records(conn, "London")
print(records)
