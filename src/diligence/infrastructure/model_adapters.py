from dataclasses import dataclass
from datetime import datetime, timezone
import importlib
import json
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


@dataclass(frozen=True)
class ModelExecution:
    mode: str
    provider: str
    model: str
    response: str
    status: str
    latency_ms: int


class ScriptedModelAdapter:
    """Deterministic offline model adapter for M1 smoke tests."""

    def complete(self, prompt: str) -> str:
        if "workload" in prompt.lower():
            return "SCRIPTED: workload parsed; evidence and calculation tools are not invoked in M1."
        return "SCRIPTED: no autonomous action requested."


class ConfiguredModelAdapter:
    def complete(self, prompt: str) -> ModelExecution:
        provider = os.getenv("DILIGENCE_MODEL", "scripted").strip().lower()
        started = datetime.now(timezone.utc)

        if provider == "scripted":
            response = ScriptedModelAdapter().complete(prompt)
            return ModelExecution(
                mode="offline",
                provider="scripted",
                model="deterministic-scripted-v1",
                response=response,
                status="success",
                latency_ms=int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
            )

        if provider == "openai":
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                return self._blocked("openai", "OPENAI_API_KEY")
            try:
                openai = importlib.import_module("openai")
                client = openai.OpenAI(api_key=api_key)
                model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
                completion = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0,
                )
                return ModelExecution(
                    mode="live",
                    provider="openai",
                    model=model,
                    response=completion.choices[0].message.content or "",
                    status="success",
                    latency_ms=int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
                )
            except Exception as error:
                return self._blocked("openai", f"provider_error:{type(error).__name__}", started)

        if provider == "ollama":
            base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
            model = os.getenv("OLLAMA_MODEL", "qwen3.5:9b")
            timeout_seconds = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
            context_window = int(os.getenv("OLLAMA_CONTEXT_WINDOW", "8192"))
            temperature = float(os.getenv("OLLAMA_TEMPERATURE", "0"))
            payload = {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "think": False,
                "format": {
                    "type": "object",
                    "properties": {
                        "action": {"enum": ["retrieve_evidence", "calculate_sizing", "escalate", "finish"]},
                        "arguments": {"type": "object"},
                        "decision_summary": {"type": "string"},
                    },
                    "required": ["action", "arguments", "decision_summary"],
                    "additionalProperties": False,
                },
                "options": {
                    "temperature": temperature,
                    "num_ctx": context_window,
                    "num_predict": 512,
                },
            }
            request = Request(
                f"{base_url}/api/generate",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urlopen(request, timeout=timeout_seconds) as response:
                    data = json.loads(response.read().decode("utf-8"))
                return ModelExecution(
                    mode="live",
                    provider="ollama",
                    model=model,
                    response=str(data.get("response", "")),
                    status="success",
                    latency_ms=int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
                )
            except HTTPError as error:
                if error.code == 404:
                    return self._blocked("ollama", "blocked:model_not_found", started)
                return self._blocked("ollama", f"blocked:http_{error.code}", started)
            except URLError:
                return self._blocked("ollama", "blocked:ollama_unavailable", started)
            except Exception as error:
                return self._blocked("ollama", type(error).__name__, started)

        if provider == "anthropic":
            api_key = os.getenv("ANTHROPIC_API_KEY")
            if not api_key:
                return self._blocked("anthropic", "ANTHROPIC_API_KEY")
            try:
                anthropic = importlib.import_module("anthropic")
                client = anthropic.Anthropic(api_key=api_key)
                model = os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest")
                completion = client.messages.create(
                    model=model,
                    max_tokens=1200,
                    temperature=0,
                    messages=[{"role": "user", "content": prompt}],
                )
                text = "".join(
                    block.text for block in completion.content
                    if getattr(block, "type", None) == "text"
                )
                return ModelExecution(
                    mode="live",
                    provider="anthropic",
                    model=model,
                    response=text,
                    status="success",
                    latency_ms=int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
                )
            except Exception as error:
                return self._blocked("anthropic", f"provider_error:{type(error).__name__}", started)

        return self._blocked(provider, "unsupported provider")

    def _blocked(self, provider: str, reason: str, started=None) -> ModelExecution:
        started = started or datetime.now(timezone.utc)
        return ModelExecution(
            mode="live",
            provider=provider,
            model=os.getenv(
                "OLLAMA_MODEL",
                os.getenv("OPENAI_MODEL", os.getenv("ANTHROPIC_MODEL", "not-configured")),
            ),
            response="",
            status=f"blocked:{reason}",
            latency_ms=int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
        )
