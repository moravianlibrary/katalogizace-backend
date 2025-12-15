from app.models.schemas.book import BookRecordInfo
from app.models.workflow.state import ProcessState
from datetime import datetime
import pytz


def test_book_record_info_defaults():
    book = BookRecordInfo(book_id="123")
    assert book.book_id == "123"
    assert book.created_at is not None
    assert book.process_state == ProcessState.CREATED


def test_book_record_info_timezone_conversion():
    # Create a UTC time: 2023-01-01 12:00:00 UTC
    utc_time = datetime(2023, 1, 1, 12, 0, 0, tzinfo=pytz.UTC)
    book = BookRecordInfo(book_id="123", created_at=utc_time)

    # CET is UTC+1 in winter, so it should be 13:00:00
    assert str(book.created_at.tzinfo) == "CET"
    assert book.created_at.hour == 13
    assert book.created_at.day == 1
    assert book.created_at.month == 1
    assert book.created_at.year == 2023
