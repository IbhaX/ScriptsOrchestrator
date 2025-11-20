"""Unit tests for Loki service.

Validates log pushing, querying, and error handling.
"""
import pytest
from unittest.mock import Mock, patch
from app.services.loki import LokiService
from datetime import datetime, timezone


@pytest.fixture
def loki_svc():
    """Provide a LokiService instance."""
    return LokiService()


def test_push_logs_success(mocker, loki_svc):
    """Test successful log push to Loki."""
    mock_post = mocker.patch("httpx.Client.post")
    mock_post.return_value.raise_for_status = Mock()
    labels = {"run_id": "abc", "script_id": "def"}
    lines = [(datetime.now(timezone.utc), "log line")]
    loki_svc.push_logs(labels, lines)
    mock_post.assert_called_once()


def test_push_logs_failure(mocker, loki_svc, capsys):
    """Test that log push failures are logged but do not raise."""
    mock_post = mocker.patch("httpx.Client.post", side_effect=Exception("fail"))
    labels = {"run_id": "abc"}
    lines = [(datetime.now(timezone.utc), "log")]
    loki_svc.push_logs(labels, lines)
    captured = capsys.readouterr()
    assert "Loki push failed" in captured.out


def test_get_logs_for_run_success(mocker, loki_svc):
    """Test successful log query from Loki."""
    mock_get = mocker.patch("httpx.Client.get")
    mock_get.return_value.raise_for_status = Mock()
    mock_get.return_value.json.return_value = {
        "data": {
            "result": [
                {
                    "stream": {"stream": "stdout"},
                    "values": [["1704067200000000000", "msg"]],
                }
            ]
        }
    }
    entries = loki_svc.get_logs_for_run("run-123", limit=10)
    assert len(entries) == 1
    assert entries[0].message == "msg"


def test_get_logs_for_run_failure(mocker, loki_svc, capsys):
    """Test that query failures return empty list and log errors."""
    mock_get = mocker.patch("httpx.Client.get", side_effect=Exception("fail"))
    entries = loki_svc.get_logs_for_run("run-123")
    assert entries == []
    captured = capsys.readouterr()
    assert "Loki query failed" in captured.out
