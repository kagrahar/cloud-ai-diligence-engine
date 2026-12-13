from diligence.infrastructure.model_adapters import ConfiguredModelAdapter


def test_scripted_model_execution_is_explicitly_offline(monkeypatch):
    monkeypatch.setenv("DILIGENCE_MODEL", "scripted")
    result = ConfiguredModelAdapter().complete("gp3 baseline assessment")

    assert result.mode == "offline"
    assert result.provider == "scripted"
    assert result.status == "success"


def test_missing_openai_key_is_an_explicit_block(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("DILIGENCE_MODEL", "openai")
    result = ConfiguredModelAdapter().complete("gp3 baseline assessment")

    assert result.mode == "live"
    assert result.status == "blocked:OPENAI_API_KEY"
    assert result.response == ""
