import pytest
from shared.utils import try_and_parse_response


class TestTryAndParseResponse:
    """Test suite for try_and_parse_response function."""

    def test_parse_valid_json(self):
        """Test parsing valid JSON string."""
        json_str = '{"key": "value", "number": 42}'
        result = try_and_parse_response(json_str)

        assert result == {"key": "value", "number": 42}
        assert isinstance(result, dict)

    def test_parse_json_with_markdown_code_block(self):
        """Test parsing JSON wrapped in markdown code block."""
        markdown_json = """```json
        {
            "title": "Test",
            "year": 2024
        }
        ```"""

        result = try_and_parse_response(markdown_json)

        assert result == {"title": "Test", "year": 2024}

    def test_parse_json_with_plain_code_block(self):
        """Test parsing JSON wrapped in plain code block."""
        code_block_json = """```
        {"author": "John Doe"}
        ```"""

        result = try_and_parse_response(code_block_json)

        assert result == {"author": "John Doe"}

    def test_parse_json_with_extra_text(self):
        """Test parsing JSON with extra text before/after."""
        text_with_json = """Here is the result:
        {"status": "success"}
        That's the answer."""

        with pytest.raises(ValueError, match="Response is not valid JSON"):
            try_and_parse_response(text_with_json)

    def test_parse_invalid_json_raises_error(self):
        """Test that invalid JSON raises ValueError."""
        invalid_json = "This is not JSON at all"

        with pytest.raises(ValueError, match="Response is not valid JSON"):
            try_and_parse_response(invalid_json)

    def test_parse_nested_json(self):
        """Test parsing nested JSON structures."""
        nested_json = """{
            "book": {
                "title": "Test",
                "authors": ["Author 1", "Author 2"],
                "metadata": {
                    "year": 2024
                }
            }
        }"""

        result = try_and_parse_response(nested_json)

        assert result["book"]["title"] == "Test"
        assert len(result["book"]["authors"]) == 2
        assert result["book"]["metadata"]["year"] == 2024
