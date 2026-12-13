from dataclasses import dataclass
from datetime import datetime, timezone
import importlib
import json
import os
import socket
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


DEFAULT_OLLAMA_MODEL = "qwen3.5:9b"
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_TIMEOUT_SECONDS = 600
DEFAULT_OLLAMA_CONTEXT_WINDOW = 8192
DEFAULT_OLLAMA_MAX_RETRIES = 2
DEFAULT_OLLAMA_NUM_PREDICT = 1024


@dataclass(frozen=True)
class ModelExecution:
    mode: str
    provider: str
    model: str
    response: str
    status: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    attempts: int = 1


class ScriptedModelAdapter:
    """Deterministic OFFLINE adapter for M1 smoke tests. It never performs model inference."""

    def complete(self, prompt: str) -> str:
        if "workload" in prompt.lower():
            return "SCRIPTED: workload parsed; evidence and calculation tools are not invoked in M1."
        return "SCRIPTED: no autonomous action requested."


def _elapsed_ms(started: datetime) -> int:
    return int((datetime.now(timezone.utc) - started).total_seconds() * 1000)


class ConfiguredModelAdapter:
    """Provider-selecting adapter.

    ``response_schema`` is an optional JSON schema for structured output. Ollama enforces it
    through its ``format`` field; other providers receive it only through the prompt.
    """

    def complete(self, prompt: str, response_schema: dict | None = None) -> ModelExecution:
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
                latency_ms=_elapsed_ms(started),
            )

        if provider == "openai":
            api_key = os.getenv("OPENAI_API_KEY")
            model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
            if not api_key:
                return self._blocked("openai", model, "OPENAI_API_KEY")
            try:
                openai = importlib.import_module("openai")
                client = openai.OpenAI(api_key=api_key)
                completion = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0,
                )
                usage = getattr(completion, "usage", None)
                return ModelExecution(
                    mode="live",
                    provider="openai",
                    model=model,
                    response=completion.choices[0].message.content or "",
                    status="success",
                    latency_ms=_elapsed_ms(started),
                    prompt_tokens=getattr(usage, "prompt_tokens", None),
                    completion_tokens=getattr(usage, "completion_tokens", None),
                )
            except Exception as error:
                return self._blocked("openai", model, f"provider_error:{type(error).__name__}", started)

        if provider == "ollama":
            return self._complete_ollama(prompt, response_schema, started)

        if provider == "anthropic":
            api_key = os.getenv("ANTHROPIC_API_KEY")
            model = os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest")
            if not api_key:
                return self._blocked("anthropic", model, "ANTHROPIC_API_KEY")
            try:
                anthropic = importlib.import_module("anthropic")
                client = anthropic.Anthropic(api_key=api_key)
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
                usage = getattr(completion, "usage", None)
                return ModelExecution(
                    mode="live",
                    provider="anthropic",
                    model=model,
                    response=text,
                    status="success",
                    latency_ms=_elapsed_ms(started),
                    prompt_tokens=getattr(usage, "input_tokens", None),
                    completion_tokens=getattr(usage, "output_tokens", None),
                )
            except Exception as error:
                return self._blocked("anthropic", model, f"provider_error:{type(error).__name__}", started)

        return self._blocked(provider, "not-configured", "unsupported provider")

    def _complete_ollama(self, prompt: str, response_schema: dict | None, started: datetime) -> ModelExecution:
        base_url = os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL).rstrip("/")
        model = os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
        timeout_seconds = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", str(DEFAULT_OLLAMA_TIMEOUT_SECONDS)))
        context_window = int(os.getenv("OLLAMA_CONTEXT_WINDOW", str(DEFAULT_OLLAMA_CONTEXT_WINDOW)))
        temperature = float(os.getenv("OLLAMA_TEMPERATURE", "0"))
        num_predict = int(os.getenv("OLLAMA_NUM_PREDICT", str(DEFAULT_OLLAMA_NUM_PREDICT)))
        max_retries = max(0, int(os.getenv("OLLAMA_MAX_RETRIES", str(DEFAULT_OLLAMA_MAX_RETRIES))))

        payload: dict = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "options": {
                "temperature": temperature,
                "num_ctx": context_window,
                "num_predict": num_predict,
            },
        }
        if response_schema is not None:
            payload["format"] = response_schema
        body = json.dumps(payload).encode("utf-8")

        last_reason = "ollama_unavailable"
        attempts = 0
        for _attempt in range(max_retries + 1):
            attempts += 1
            request = Request(
                f"{base_url}/api/generate",
                data=body,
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
                    latency_ms=_elapsed_ms(started),
                    prompt_tokens=data.get("prompt_eval_count"),
                    completion_tokens=data.get("eval_count"),
                    attempts=attempts,
                )
            except HTTPError as error:
                if error.code == 404:
                    # A missing model is not transient; retrying cannot help.
                    return self._blocked("ollama", model, "model_not_found", started, attempts)
                last_reason = f"http_{error.code}"
                if error.code < 500:
                    break
            except (TimeoutError, socket.timeout):
                last_reason = "TimeoutError"
            except URLError as error:
                last_reason = "TimeoutError" if isinstance(error.reason, TimeoutError) else "ollama_unavailable"
            except Exception as error:  # malformed response bodies and similar
                last_reason = type(error).__name__
                break
        return self._blocked("ollama", model, last_reason, started, attempts)

    def _blocked(
        self,
        provider: str,
        model: str,
        reason: str,
        started: datetime | None = None,
        attempts: int = 1,
    ) -> ModelExecution:
        started = started or datetime.now(timezone.utc)
        return ModelExecution(
            mode="live",
            provider=provider,
            model=model,
            response="",
            status=f"blocked:{reason}",
            latency_ms=_elapsed_ms(started),
            attempts=attempts,
        )
