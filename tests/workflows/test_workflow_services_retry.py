from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyZ3950 import zoom

from app.workflows.workflow_services import LLMAdapter, WorkflowServices


def _retryable_error() -> zoom.ConnectionError:
    return zoom.ConnectionError("temporary connection failure")


def _structured_completion(parsed: object) -> SimpleNamespace:
    return SimpleNamespace(
        usage=SimpleNamespace(total_tokens=42),
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    parsed=parsed,
                    refusal=None,
                )
            )
        ],
    )


def _make_llm_adapter(parse_mock: Mock) -> LLMAdapter:
    client = SimpleNamespace(
        beta=SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    parse=parse_mock,
                )
            )
        )
    )
    adapter = LLMAdapter(openai_client=client)  # type: ignore[arg-type]
    adapter.STRUCTURED_OUTPUT_RETRY_DELAY_SECONDS = 0.0
    return adapter


def test_with_z3950_retry_succeeds_after_retryable_failures():
    services = WorkflowServices.__new__(WorkflowServices)
    operation = Mock(
        side_effect=[
            _retryable_error(),
            _retryable_error(),
            "ok",
        ]
    )

    result = services.with_z3950_retry(
        operation=operation,
        max_retries=2,
        initial_delay=0.0,
        operation_name="test operation",
    )

    assert result == "ok"
    assert operation.call_count == 3


def test_with_z3950_retry_raises_after_exhausting_retryable_failures():
    services = WorkflowServices.__new__(WorkflowServices)
    operation = Mock(side_effect=_retryable_error())

    with pytest.raises(zoom.ConnectionError):
        services.with_z3950_retry(
            operation=operation,
            max_retries=2,
            initial_delay=0.0,
            operation_name="test operation",
        )

    assert operation.call_count == 3


def test_with_z3950_retry_does_not_retry_non_retryable_error():
    services = WorkflowServices.__new__(WorkflowServices)
    operation = Mock(side_effect=ValueError("boom"))

    with pytest.raises(ValueError, match="boom"):
        services.with_z3950_retry(
            operation=operation,
            max_retries=2,
            initial_delay=0.0,
            operation_name="test operation",
        )

    assert operation.call_count == 1


def test_chat_completion_structured_output_retries_then_succeeds():
    parse_mock = Mock(
        side_effect=[
            RuntimeError("transient parse failure"),
            RuntimeError("transient parse failure"),
            _structured_completion(parsed={"value": "ok"}),
        ]
    )
    adapter = _make_llm_adapter(parse_mock)

    result = adapter.chat_completion_structured_output(
        model="dummy-model",
        messages=[],
        response_format=SimpleNamespace,  # type: ignore[arg-type]
    )

    assert result == {"value": "ok"}
    assert parse_mock.call_count == 3


def test_chat_completion_structured_output_raises_after_exhausting_retries():
    parse_mock = Mock(side_effect=RuntimeError("always fails"))
    adapter = _make_llm_adapter(parse_mock)

    with pytest.raises(RuntimeError, match="always fails"):
        adapter.chat_completion_structured_output(
            model="dummy-model",
            messages=[],
            response_format=SimpleNamespace,  # type: ignore[arg-type]
        )

    assert parse_mock.call_count == 3
