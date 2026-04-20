from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.auth_operations import get_current_user
from app.api.deps import (
    get_AUT_zoom_connection,
    get_bibliographic_zoom_connection,
)
from app.api.main import app
from app.domain.enums.user import UserRole
from app.schemas.user.user import UserInfo
from app.services.catalogue_service import (
    AuthorityProvider,
    BibliographicProvider,
    CatalogueService,
)


def make_record(record_id: str, source: str) -> dict:
    return {
        "record_id": record_id,
        "leader": "00000nam a2200000 i 4500",
        "source": source,
        "control_fields": [],
        "data_fields": [],
    }


def make_paginated_response(source: str) -> dict:
    return {
        "records": [make_record("1", source)],
        "query": "ti=book",
        "total": 1,
        "page": 1,
        "total_pages": 1,
        "has_next": False,
        "has_prev": False,
    }


@pytest.fixture
def mocked_catalogue_router():
    catalogue_service = MagicMock(spec=CatalogueService)
    fake_user = UserInfo(
        id=1,
        email="mock@example.com",
        full_name="Mock User",
        roles=[UserRole.USER],
    )

    async def override_current_user():
        return fake_user

    skc_connection = object()
    nkc_connection = object()
    loc_connection = object()
    sudoc_connection = object()
    aut_connection = object()

    def override_bibliographic_connection(provider: str):
        provider_value = provider.value if isinstance(provider, BibliographicProvider) else str(provider)
        provider = provider_value.upper()
        if provider == "SKC":
            return skc_connection
        if provider == "NKC":
            return nkc_connection
        if provider == "LOC":
            return loc_connection
        if provider == "SUDOC":
            return sudoc_connection
        return None

    def override_aut_connection(provider: str, backend: str = "z3950"):
        provider_value = provider.value if isinstance(provider, AuthorityProvider) else str(provider)
        return aut_connection if provider_value.upper() == "AUT" and backend == "z3950" else None

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[CatalogueService] = lambda: catalogue_service
    app.dependency_overrides[get_bibliographic_zoom_connection] = (
        override_bibliographic_connection
    )
    app.dependency_overrides[get_AUT_zoom_connection] = override_aut_connection

    with TestClient(app) as client:
        yield (
            client,
            catalogue_service,
            {
                "SKC": skc_connection,
                "NKC": nkc_connection,
                "LOC": loc_connection,
                "SUDOC": sudoc_connection,
                "AUT": aut_connection,
            },
        )

    app.dependency_overrides.clear()


def test_catalogue_autocomplete_requires_auth(client: TestClient):
    response = client.get(
        "/catalogue/providers/anakon/autocomplete",
        params={"query": "tol", "field": "100", "subfield": "a"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"


def test_anakon_autocomplete_delegates_to_service(mocked_catalogue_router):
    client, catalogue_service, _ = mocked_catalogue_router
    catalogue_service.autocomplete_anakon.return_value = {
        "query": "tol",
        "field": "100",
        "subfield": "a",
        "suggestions": [{"value": "tolstoy", "count": 2}],
    }

    response = client.get(
        "/catalogue/providers/anakon/autocomplete",
        params={
            "query": "tol",
            "field": "100",
            "subfield": "a",
            "limit": 5,
            "bases": ["SKC", "NKC"],
        },
    )

    assert response.status_code == 200
    assert response.json()["suggestions"][0]["value"] == "tolstoy"
    context = catalogue_service.autocomplete_anakon.call_args.args[0]
    assert context.query == "tol"
    assert context.field == "100"
    assert context.subfield == "a"
    assert context.limit == 5
    assert context.bases == ["SKC", "NKC"]


def test_anakon_dictionary_autocomplete_delegates_to_service(mocked_catalogue_router):
    client, catalogue_service, _ = mocked_catalogue_router
    catalogue_service.autocomplete_anakon_dictionary.return_value = [
        {"a": "subject", "7": "auth-1"}
    ]

    response = client.get(
        "/catalogue/providers/anakon/autocomplete/dictionary",
        params={
            "query": "sub",
            "limit": 7,
            "dictionary": "czenas",
            "field": "df_650",
        },
    )

    assert response.status_code == 200
    assert response.json()[0]["a"] == "subject"
    context = catalogue_service.autocomplete_anakon_dictionary.call_args.args[0]
    assert context.query == "sub"
    assert context.limit == 7
    assert context.dictionary == "czenas"
    assert context.field == "df_650"


def test_search_bibliographic_records_uses_provider_connection(mocked_catalogue_router):
    client, catalogue_service, connections = mocked_catalogue_router
    catalogue_service.search_bibliographic_records.return_value = (
        make_paginated_response("SKC")
    )

    response = client.get(
        "/catalogue/providers/SKC/records:search",
        params={"title": "Book", "authors": ["Author"], "year": 1901},
    )

    assert response.status_code == 200
    assert response.json()["records"][0]["source"] == "SKC"
    catalogue_service.search_bibliographic_records.assert_called_once_with(
        provider=BibliographicProvider.SKC,
        title="Book",
        authors=["Author"],
        year=1901,
        page=1,
        limit=10,
        connection=connections["SKC"],
    )


def test_get_provider_record_uses_nkc_connection(mocked_catalogue_router):
    client, catalogue_service, connections = mocked_catalogue_router
    catalogue_service.get_bibliographic_record.return_value = {
        "record": make_record("42", "NKC")
    }

    response = client.get("/catalogue/providers/NKC/records/42")

    assert response.status_code == 200
    assert response.json()["record"]["record_id"] == "42"
    catalogue_service.get_bibliographic_record.assert_called_once_with(
        provider=BibliographicProvider.NKC,
        record_id="42",
        connection=connections["NKC"],
    )


def test_search_bibliographic_records_accepts_lowercase_provider(
    mocked_catalogue_router,
):
    client, catalogue_service, connections = mocked_catalogue_router
    catalogue_service.search_bibliographic_records.return_value = (
        make_paginated_response("SKC")
    )

    response = client.get(
        "/catalogue/providers/skc/records:search",
        params={"title": "Book"},
    )

    assert response.status_code == 200
    catalogue_service.search_bibliographic_records.assert_called_once_with(
        provider=BibliographicProvider.SKC,
        title="Book",
        authors=None,
        year=None,
        page=1,
        limit=10,
        connection=connections["SKC"],
    )


def test_search_authorities_backend_controls_aut_connection(mocked_catalogue_router):
    client, catalogue_service, connections = mocked_catalogue_router
    catalogue_service.search_authority_records.return_value = make_paginated_response(
        "AUT"
    )

    z3950_response = client.get(
        "/catalogue/providers/AUT/authorities:search",
        params={"person_name": "Jan Novak", "backend": "z3950"},
    )
    assert z3950_response.status_code == 200
    z3950_call = catalogue_service.search_authority_records.call_args_list[0]
    assert z3950_call.kwargs["aut_connection"] is connections["AUT"]

    anakon_response = client.get(
        "/catalogue/providers/AUT/authorities:search",
        params={"person_name": "Jan Novak", "backend": "anakon"},
    )
    assert anakon_response.status_code == 200
    anakon_call = catalogue_service.search_authority_records.call_args_list[1]
    assert anakon_call.kwargs["aut_connection"] is None


def test_get_provider_authority_uses_aut_connection(mocked_catalogue_router):
    client, catalogue_service, connections = mocked_catalogue_router
    catalogue_service.get_authority_record.return_value = {
        "record": make_record("aut-7", "AUT")
    }

    response = client.get("/catalogue/providers/AUT/authorities/aut-7")

    assert response.status_code == 200
    assert response.json()["record"]["record_id"] == "aut-7"
    catalogue_service.get_authority_record.assert_called_once_with(
        provider=AuthorityProvider.AUT,
        record_id="aut-7",
        aut_connection=connections["AUT"],
    )


def test_search_authorities_accepts_lowercase_provider(mocked_catalogue_router):
    client, catalogue_service, connections = mocked_catalogue_router
    catalogue_service.search_authority_records.return_value = make_paginated_response(
        "AUT"
    )

    response = client.get(
        "/catalogue/providers/aut/authorities:search",
        params={"person_name": "Jan Novak", "backend": "z3950"},
    )

    assert response.status_code == 200
    catalogue_service.search_authority_records.assert_called_once()
    call = catalogue_service.search_authority_records.call_args
    assert call.kwargs["provider"] == AuthorityProvider.AUT
    assert call.kwargs["aut_connection"] is connections["AUT"]
