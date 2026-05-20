from types import SimpleNamespace
from unittest.mock import Mock

from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.workflow.title_normalization import TitleNormalization
from app.workflows.books.tasks.assign_bib_info.helpers import llm_helpers


def test_normalize_publisher_name_llm_returns_stripped_value() -> None:
    llm_client = Mock()
    llm_client.chat_completion_structured_output.return_value = SimpleNamespace(
        normalized_publisher="  Nakladatel  "
    )

    result = llm_helpers.normalize_publisher_name_llm(
        "nakladatele", llm_client, "model"
    )

    assert result == "Nakladatel"


def test_normalize_publisher_name_llm_falls_back_on_error() -> None:
    llm_client = Mock()
    llm_client.chat_completion_structured_output.side_effect = RuntimeError("boom")

    result = llm_helpers.normalize_publisher_name_llm("Original", llm_client, "model")

    assert result == "Original"


def test_normalize_publishing_place_llm_returns_stripped_value() -> None:
    llm_client = Mock()
    llm_client.chat_completion_structured_output.return_value = SimpleNamespace(
        normalized_place="  Praha  "
    )

    result = llm_helpers.normalize_publishing_place_llm("V Praze", llm_client, "model")

    assert result == "Praha"


def test_normalize_title_llm_falls_back_to_original_values() -> None:
    llm_client = Mock()
    llm_client.chat_completion_structured_output.side_effect = RuntimeError("boom")

    result = llm_helpers.normalize_title_llm(
        "původní název",
        "podnázev",
        "originální název",
        "originální podnázev",
        llm_client,
        "model",
        "cs",
    )

    assert result == TitleNormalization(
        title="původní název",
        subtitle="podnázev",
        original_title="originální název",
        original_subtitle="originální podnázev",
    )


def test_normalize_series_name_llm_falls_back_on_error() -> None:
    llm_client = Mock()
    llm_client.chat_completion_structured_output.side_effect = RuntimeError("boom")

    result = llm_helpers.normalize_series_name_llm("Edice X", llm_client, "model")

    assert result == "Edice X"


def test_prepare_extraction_content_builds_text_and_images() -> None:
    content = llm_helpers.prepare_extraction_content("Extract this", ["abc", "def"])

    assert content[0] == {"type": "text", "text": "Extract this"}
    assert content[1]["image_url"]["url"] == "data:image/jpeg;base64,abc"
    assert content[2]["image_url"]["url"] == "data:image/jpeg;base64,def"


def test_extract_bib_info_calls_structured_llm_with_bibliography_record() -> None:
    llm_client = Mock()
    expected = BibliographyRecord(title="Title")
    llm_client.chat_completion_structured_output.return_value = expected

    result = llm_helpers.extract_bib_info(
        llm_client=llm_client,
        model="vision-model",
        prompt="extract",
        base64_images=["img-a"],
    )

    assert result == expected
    llm_client.chat_completion_structured_output.assert_called_once()
    call_kwargs = llm_client.chat_completion_structured_output.call_args.kwargs
    assert call_kwargs["model"] == "vision-model"
    assert call_kwargs["response_format"] is BibliographyRecord
    assert call_kwargs["temperature"] == 0.1
    assert call_kwargs["messages"][0]["role"] == "user"


def test_clean_record_parses_llm_response(monkeypatch) -> None:
    llm_client = Mock()
    llm_client.chat_completion.return_value = '{"title": "Parsed title"}'
    monkeypatch.setattr(
        llm_helpers,
        "try_and_parse_response",
        lambda _: {"title": "Parsed title"},
    )

    result = llm_helpers.clean_record(llm_client, "text-model", "clean this")

    assert isinstance(result, BibliographyRecord)
    assert result.title == "Parsed title"
    llm_client.chat_completion.assert_called_once()
