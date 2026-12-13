"""Ollama adapter tests.

Unit tests stub the HTTP layer and assert the request contract. The live test runs only
when R1_LIVE_OLLAMA=1, so the default suite never depends on a local model server.
"""

import io
import json
import os
from urllib.error import HTTPError, URLError

import pytest

from diligence.infrastructure import model_adapters
from diligence.infrastructure.model_adapters import ConfiguredModelAdapter


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _ollama_env(monkeypatch, **overrides):
    monkeypatch.setenv("DILIGENCE_MODEL", "ollama")
    for key in ("OLLAMA_MODEL", "OLLAMA_BASE_URL", "OLLAMA_TIMEOUT_SECONDS", "OLLAMA_CONTEXT_WINDOW", "OLLAMA_MAX_RETRIES"):
        monkeypatch.delenv(key, raising=False)
    for key, value in overrides.items():
        monkeypatch.setenv(key, value)


def test_ollama_default_model_and_request_contract(monkeypatch):
    _ollama_env(monkeypatch)
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["body"] = json.loads(request.data)
        return _Response(json.dumps({"response": '{"action":"finish"}', "prompt_eval_count": 120, "eval_count": 30}).encode())

    monkeypatch.setattr(model_adapters, "urlopen", fake_urlopen)
    schema = {"type": "object"}
    result = ConfiguredModelAdapter().complete("prompt text", response_schema=schema)

    assert result.status == "success" and result.mode == "live" and result.provider == "ollama"
    assert result.model == "qwen3.5:9b"
    assert (result.prompt_tokens, result.completion_tokens) == (120, 30)
    assert captured["url"] == "http://127.0.0.1:11434/api/generate"
    assert captured["timeout"] == 600
    assert captured["body"]["model"] == "qwen3.5:9b"
    assert captured["body"]["format"] == schema
    assert captured["body"]["options"]["num_ctx"] == 8192
    assert captured["body"]["think"] is False


def test_ollama_configuration_overrides(monkeypatch):
    _ollama_env(monkeypatch, OLLAMA_MODEL="qwen3:4b", OLLAMA_BASE_URL="http://ollama:9999/",
                OLLAMA_TIMEOUT_SECONDS="30", OLLAMA_CONTEXT_WINDOW="4096")
    captured = {}

    def fake_urlopen(request, timeout):
        captured.update(url=request.full_url, timeout=timeout, body=json.loads(request.data))
        return _Response(b'{"response": "ok"}')

    monkeypatch.setattr(model_adapters, "urlopen", fake_urlopen)
    result = ConfiguredModelAdapter().complete("p")

    assert result.model == "qwen3:4b"
    assert captured["url"] == "http://ollama:9999/api/generate"
    assert captured["timeout"] == 30
    assert captured["body"]["options"]["num_ctx"] == 4096
    assert "format" not in captured["body"], "schema is only sent when the caller supplies one"


def test_transient_failures_are_retried_then_reported(monkeypatch):
    _ollama_env(monkeypatch, OLLAMA_MAX_RETRIES="2")
    calls = []

    def failing(request, timeout):
        calls.append(1)
        raise URLError(ConnectionRefusedError())

    monkeypatch.setattr(model_adapters, "urlopen", failing)
    result = ConfiguredModelAdapter().complete("p")
    assert len(calls) == 3
    assert result.status == "blocked:ollama_unavailable"
    assert result.attempts == 3


def test_retry_recovers_after_transient_failure(monkeypatch):
    _ollama_env(monkeypatch, OLLAMA_MAX_RETRIES="1")
    outcomes = iter([URLError(TimeoutError()), _Response(b'{"response": "ok"}')])

    def flaky(request, timeout):
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(model_adapters, "urlopen", flaky)
    result = ConfiguredModelAdapter().complete("p")
    assert result.status == "success" and result.attempts == 2


def test_missing_model_is_not_retried_and_not_scripted(monkeypatch):
    _ollama_env(monkeypatch, OLLAMA_MODEL="definitely-not-installed-r1")
    calls = []

    def not_found(request, timeout):
        calls.append(1)
        raise HTTPError(request.full_url, 404, "not found", {}, None)

    monkeypatch.setattr(model_adapters, "urlopen", not_found)
    result = ConfiguredModelAdapter().complete("p")
    assert len(calls) == 1
    assert result.status == "blocked:model_not_found"
    assert result.provider == "ollama" and result.mode == "live"
    assert result.model == "definitely-not-installed-r1"


@pytest.mark.live
@pytest.mark.skipif(os.getenv("R1_LIVE_OLLAMA") != "1", reason="set R1_LIVE_OLLAMA=1 to call a local Ollama server")
def test_live_ollama_returns_schema_valid_action():
    os.environ["DILIGENCE_MODEL"] = "ollama"
    from diligence.application.model_react import R1_ACTION_SCHEMA, R1_ACTIONS, parse_model_action

    result = ConfiguredModelAdapter().complete(
        'Return {"decision_summary": "test", "action": "escalate", "arguments": {"reason": "live test"}}',
        response_schema=R1_ACTION_SCHEMA,
    )
    assert result.status == "success", result.status
    decision = parse_model_action(result.response)
    assert decision is not None and decision["action"] in R1_ACTIONS
