from PyZ3950 import  zoom
from typing import Dict, Any, Union
import logging
from app.catalogue.query_records_caslin import search_for_existing_records
from rich import print


logger = logging.getLogger(__name__)
FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]



conn = zoom.Connection("aleph.nkp.cz", 9991)
conn.databaseName = "SKC"

from app.catalogue.z39_50_helpers import (
    configure_utf8_connection,
)

configure_utf8_connection(conn)

records = search_for_existing_records(conn, "Heinrich Cotta's Grundriß der Forstwissenschaft", authors=["Heinrich Cotta"], source="SKC")
print(records)
