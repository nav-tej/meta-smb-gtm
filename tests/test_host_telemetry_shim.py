"""The app must keep serving when the host installs its own OpenTelemetry logging (Dec 4).

Vercel's Python runtime, as vendored into builds from Dec 4, registers a logger provider whose
module-level `opentelemetry._logs.get_logger` takes one argument. FastAPI's native telemetry
then calls it with four and every request answered 500 (preview `dpl_G8TdEspwQzQE4WreQAK58W8vhwN6`:
"get_logger() takes 1 positional argument but 3 positional arguments ... were given").
We don't use FastAPI's native telemetry, so `src/api/main.py` turns it off.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from opentelemetry import _logs

from src.api.main import app


class _HostLoggerProvider(_logs.LoggerProvider):
    def get_logger(self, *args: Any, **kwargs: Any) -> _logs.Logger:
        return _logs.NoOpLogger("host")


def _one_arg_get_logger(name: str) -> _logs.Logger:
    return _logs.NoOpLogger(name)


def test_requests_survive_a_host_logging_shim(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_logs, "get_logger_provider", lambda: _HostLoggerProvider())
    monkeypatch.setattr(_logs, "get_logger", _one_arg_get_logger)
    client = TestClient(app)
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/").status_code == 200
