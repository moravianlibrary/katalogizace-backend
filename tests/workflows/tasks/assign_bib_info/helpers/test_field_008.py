from unittest.mock import Mock

from app.MARC.country_code_f044.country_code import (
    CountryCodePlacesAssignment,
    assign_country_codes,
)


def test_assign_country_codes_returns_none_for_missing_places() -> None:
    llm_client = Mock()

    result = assign_country_codes(None, llm_client=llm_client, model="test-model")

    assert result is None
    llm_client.chat_completion_structured_output.assert_not_called()


def test_assign_country_codes_uses_structured_output() -> None:
    llm_client = Mock()
    expected = CountryCodePlacesAssignment(
        places_assignment=[
            {"place": "Praha", "marc_code": "xr "},
            {"place": "Paris", "marc_code": "fr "},
        ]
    )
    llm_client.chat_completion_structured_output.return_value = expected

    result = assign_country_codes(
        ["Praha", "Paris"], llm_client=llm_client, model="test-model"
    )

    assert result == expected
    llm_client.chat_completion_structured_output.assert_called_once()


def test_assign_country_codes_returns_none_when_llm_fails() -> None:
    llm_client = Mock()
    llm_client.chat_completion_structured_output.side_effect = RuntimeError("boom")

    result = assign_country_codes(["Praha"], llm_client=llm_client, model="test-model")

    assert result is None
