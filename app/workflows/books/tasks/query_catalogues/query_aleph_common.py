from PyZ3950 import zoom
from typing import Optional
import logging

from app.schemas.MARC.records import ExistingMARCRecord


from app.workflows.books.tasks.query_catalogues.format_convertors import (
    parse_raw_record,
)

logger = logging.getLogger(__name__)


def search_by_record_id(
    connection: zoom.Connection, record_id: str, source: str
) -> Optional[ExistingMARCRecord]:
    query_str = f"@attr 1=12 {record_id}"  # 1=12 is for record ID (001)
    query = zoom.Query("PQF", query_str)
    logger.info(f"PQF query ({source} by record ID): {query_str}")

    try:
        res = connection.search(query)
        logger.info(
            f"Found {len(res)} entries in {source} catalogue for record ID {record_id}"
        )

        if len(res) > 0:
            record = res[0]
            raw_data = record.data
            existing_MARC_record = parse_raw_record(raw_data, "latin-1", source=source)
            return existing_MARC_record

        return None

    except Exception as e:
        logger.error(f"Error searching by record ID {record_id}: {e}")
        return None
