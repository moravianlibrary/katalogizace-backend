from PyZ3950 import  zoom
from typing import Dict, Any, Union
import logging
from app.catalogue.query_records_caslin import search_for_existing_records
from rich import print


logger = logging.getLogger(__name__)
FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]



conn = zoom.Connection("z3950.mokka.hu", 2210)
conn.databaseName = "MOKKA"

from app.catalogue.z39_50_helpers import (
    configure_utf8_connection,
)

configure_utf8_connection(conn)

# query_str = '@attr 1=4 @attr 4=2 @attr 5=1 "Ostrava"'
#
# query = zoom.Query("pqf", query_str)
#
# res = conn.search(query)
# print(res)
#
# for result in res:
#     record = parse_raw_record(result.data, encoding="latin-1")
#     print(record)
#

records = search_for_existing_records(conn, "Ostrava", source="RSL01")
print(records)
