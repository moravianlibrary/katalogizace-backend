from app.workflows.books.tasks.query_catalogues import query_DNB


class _FakeResponse:
    def __init__(self, content: bytes) -> None:
        self.content = content

    def raise_for_status(self) -> None:
        return


def _valid_response_xml() -> bytes:
    return b"""<?xml version="1.0" encoding="UTF-8"?>
<sru:searchRetrieveResponse
    xmlns:sru="http://www.loc.gov/zing/srw/"
    xmlns:MARC="http://www.loc.gov/MARC21/slim">
  <sru:numberOfRecords>1</sru:numberOfRecords>
  <sru:records>
    <sru:record>
      <sru:recordData>
        <MARC:record>
          <MARC:leader>00000nam a2200000 a 4500</MARC:leader>
        </MARC:record>
      </sru:recordData>
    </sru:record>
  </sru:records>
</sru:searchRetrieveResponse>
"""


def _unsafe_xml() -> bytes:
    return b"""<?xml version="1.0"?>
<!DOCTYPE foo [
  <!ELEMENT foo ANY >
  <!ENTITY xxe "boom" >
]>
<foo>&xxe;</foo>
"""


def test_search_for_existing_records_dnb_sets_http_timeout(monkeypatch) -> None:
    captured_timeout = None

    def fake_get(url, params, timeout):
        nonlocal captured_timeout
        captured_timeout = timeout
        return _FakeResponse(_valid_response_xml())

    monkeypatch.setattr(query_DNB.requests, "get", fake_get)
    monkeypatch.setattr(
        query_DNB,
        "convert_MARCxml_to_existing_record_model",
        lambda record, source, namespaces: {"source": source},
    )

    records = query_DNB.search_for_existing_records_DNB(query_str='dc.title="X*"')

    assert captured_timeout == query_DNB.DNB_HTTP_TIMEOUT_SECONDS
    assert records == [{"source": "DNB"}]


def test_search_for_existing_records_all_dnb_sets_http_timeout(monkeypatch) -> None:
    captured_timeout = None

    def fake_get(url, params, timeout):
        nonlocal captured_timeout
        captured_timeout = timeout
        return _FakeResponse(_valid_response_xml())

    monkeypatch.setattr(query_DNB.requests, "get", fake_get)
    monkeypatch.setattr(
        query_DNB,
        "search_for_existing_records_DNB",
        lambda query_str, base_url, source, maximum_records: [],
    )

    records = query_DNB.search_for_existing_records_all_DNB(title="Kniha")

    assert captured_timeout == query_DNB.DNB_HTTP_TIMEOUT_SECONDS
    assert records == []


def test_search_for_existing_records_paginated_sets_http_timeout(monkeypatch) -> None:
    captured_timeout = None

    def fake_get(url, params, timeout):
        nonlocal captured_timeout
        captured_timeout = timeout
        return _FakeResponse(_valid_response_xml())

    monkeypatch.setattr(query_DNB.requests, "get", fake_get)
    monkeypatch.setattr(
        query_DNB,
        "convert_MARCxml_to_existing_record_model",
        lambda record, source, namespaces: {"source": source},
    )

    records, query_str, total = query_DNB.search_for_existing_records_DNB_paginated(
        title="Kniha",
        page=1,
        limit=10,
    )

    assert captured_timeout == query_DNB.DNB_HTTP_TIMEOUT_SECONDS
    assert query_str
    assert total == 1
    assert records == [{"source": "DNB"}]


def test_search_for_existing_records_dnb_rejects_unsafe_xml(monkeypatch) -> None:
    def fake_get(url, params, timeout):
        return _FakeResponse(_unsafe_xml())

    monkeypatch.setattr(query_DNB.requests, "get", fake_get)

    def fail_if_called(record, source, namespaces):
        raise AssertionError("Converter should not be called for unsafe XML")

    monkeypatch.setattr(
        query_DNB,
        "convert_MARCxml_to_existing_record_model",
        fail_if_called,
    )

    records = query_DNB.search_for_existing_records_DNB(query_str='dc.title="X*"')

    assert records == []
