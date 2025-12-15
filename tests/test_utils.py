from app.utils import try_and_parse_response, compare_levenshtein
import pytest


def test_try_and_parse_response_valid_json():
    response = '{"key": "value"}'
    assert try_and_parse_response(response) == {"key": "value"}


def test_try_and_parse_response_markdown_json():
    response = '```json\n{"key": "value"}\n```'
    assert try_and_parse_response(response) == {"key": "value"}


def test_try_and_parse_response_invalid_json():
    response = "invalid json"
    with pytest.raises(ValueError):
        try_and_parse_response(response)


def test_compare_levenshtein():
    assert compare_levenshtein("hello", "hello") == 1.0
    assert compare_levenshtein("hello", "helo") > 0.8
    assert compare_levenshtein("abc", "xyz") < 0.5
