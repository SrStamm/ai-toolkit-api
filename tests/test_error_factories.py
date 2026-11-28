"""Focused tests for the shared API error factories."""

import pytest

from app.api.exception_handlers import error_response
from app.api.exceptions import ApiError, api_error
from app.api.retrieval_engine.schemas.response import ErrorResponse


def test_error_response_builds_error_response_envelope() -> None:
    response = error_response(503, "vector_store_error", "unavailable", True)

    assert ErrorResponse.model_validate_json(response.body) == ErrorResponse(
        code="vector_store_error",
        message="unavailable",
        retryable=True,
    )


def test_error_response_passes_status_code() -> None:
    response = error_response(404, "not_found", "missing")

    assert response.status_code == 404


def test_error_response_defaults_retryable_to_false() -> None:
    response = error_response(404, "not_found", "missing")

    assert ErrorResponse.model_validate_json(response.body).retryable is False


def test_api_error_returns_api_error_instance() -> None:
    assert isinstance(api_error(400, "bad_request", "bad"), ApiError)


def test_api_error_builds_api_error_fields() -> None:
    exc = api_error(503, "vector_store_error", "unavailable", True)

    assert (exc.status_code, exc.code, exc.message, exc.retryable) == (
        503,
        "vector_store_error",
        "unavailable",
        True,
    )


def test_api_error_accepts_keyword_arguments() -> None:
    exc = api_error(
        status_code=503,
        code="vector_store_error",
        message="unavailable",
        retryable=True,
    )

    assert exc.retryable is True


def test_api_error_defaults_retryable_to_false() -> None:
    assert api_error(404, "not_found", "missing").retryable is False


def test_api_error_supports_explicit_exception_chaining() -> None:
    cause = ValueError("boom")

    with pytest.raises(ApiError) as raised:
        try:
            raise cause
        except ValueError as exc:
            raise api_error(503, "internal_error", "unavailable") from exc

    assert raised.value.__cause__ is cause
