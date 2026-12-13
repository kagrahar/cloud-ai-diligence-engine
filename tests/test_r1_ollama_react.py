from diligence.infrastructure.model_adapters import ConfiguredModelAdapter


def test_ollama_provider_is_explicit_and_configurable(monkeypatch):
    monkeypatch.setenv("DILIGENCE_MODEL", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:4b")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")

    result = ConfiguredModelAdapter().complete("Return the next permitted R1 action as JSON")

    assert result.provider == "ollama"
    assert result.mode == "live"
    assert result.status in {
        "success",
        "blocked:model_not_found",
        "blocked:ollama_unavailable",
        "blocked:TimeoutError",
    }


def test_missing_ollama_provider_does_not_fallback_to_scripted(monkeypatch):
    monkeypatch.setenv("DILIGENCE_MODEL", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "definitely-not-installed-r1")

    result = ConfiguredModelAdapter().complete("test")

    assert result.status.startswith("blocked:")
    assert result.provider == "ollama"
