"""Tests for utility functions."""

from utils import format_error_response


def test_format_error_response():
    """Test error response formatting."""
    error = ValueError("Test error")
    result = format_error_response(error, "test_function", {"param": "value"})

    assert result["code"] == "error"
    assert result["message"] == "Test error"
    assert result["function"] == "test_function"
    assert result["function_params"]["param"] == "value"
    assert "timestamp" in result
    assert "traceback" not in result
