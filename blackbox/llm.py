"""The model. Gemini on Vertex AI through its OpenAI-compatible endpoint.

Any OpenAI-compatible chat endpoint works: set BLACKBOX_LLM_URL and
BLACKBOX_LLM_KEY to use one instead of Vertex.
"""

from __future__ import annotations

import json
import os
import time

import httpx

from . import config, observe


class LLMError(RuntimeError):
    pass


class VertexLLM:
    def __init__(self, model: str | None = None):
        self.model = model or config.MODEL
        # A call now and then hangs without an answer; give up after 45 s and ask again.
        self._http = httpx.Client(timeout=httpx.Timeout(45.0, connect=15.0))
        self.stalled_ms = 0  # time lost to calls that timed out, so a benchmark can leave it out
        self._custom_url = os.environ.get("BLACKBOX_LLM_URL")
        self._creds = None
        self._project = config.GCP_PROJECT

    def _auth(self) -> tuple[str, str]:
        if self._custom_url:
            return self._custom_url, os.environ.get("BLACKBOX_LLM_KEY", "")
        import google.auth
        import google.auth.transport.requests

        if self._creds is None:
            self._creds, project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
            self._project = self._project or project or os.environ.get("GOOGLE_CLOUD_PROJECT", "")
        if not self._creds.valid:
            self._creds.refresh(google.auth.transport.requests.Request())
        if not self._project:
            raise LLMError("Set GCP_PROJECT in .env (the project with Vertex AI enabled).")
        host = "aiplatform.googleapis.com" if config.GCP_LOCATION == "global" else f"{config.GCP_LOCATION}-aiplatform.googleapis.com"
        url = f"https://{host}/v1/projects/{self._project}/locations/{config.GCP_LOCATION}/endpoints/openapi/chat/completions"
        return url, self._creds.token

    def complete_json(self, system: str, user: str) -> tuple[dict, dict, int]:
        """Return (parsed JSON answer, token usage, milliseconds)."""
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            "temperature": 0,
            "max_tokens": 4000,  # an answer is ~150 tokens; this stops a runaway "thinking" loop
        }
        if config.REASONING and not self._custom_url:
            body["reasoning_effort"] = config.REASONING
        last = None
        for attempt in range(5):
            try:
                url, token = self._auth()
            except LLMError:
                raise
            except Exception as error:  # no credentials at all, or a token refresh that failed
                if type(error).__name__ == "DefaultCredentialsError":
                    raise LLMError("no Google credentials: run `gcloud auth application-default login`") from error
                last = f"sign-in to Vertex AI failed: {type(error).__name__}: {str(error)[:200]}"
                time.sleep(2 * (attempt + 1))
                continue
            with observe.chat(self.model, system, user, attempt, body.get("reasoning_effort")) as span:
                started = time.perf_counter()
                try:
                    response = self._http.post(url, json=body, headers={"Authorization": f"Bearer {token}"})
                except httpx.TransportError as error:
                    last = error
                    self.stalled_ms += round((time.perf_counter() - started) * 1000)
                    span.fail(error)
                    continue
                ms = round((time.perf_counter() - started) * 1000)
                if response.status_code in (429, 500, 502, 503, 504):
                    last = f"HTTP {response.status_code}: {response.text[:200]}"
                    span.fail(LLMError(last))
                    time.sleep(3 * (attempt + 1))
                    continue
                if response.status_code != 200:
                    span.fail(LLMError(f"HTTP {response.status_code}"))
                    raise LLMError(f"HTTP {response.status_code}: {response.text[:400]}")
                try:
                    data = response.json()
                except ValueError:
                    last = f"HTTP 200 with a body that is not JSON: {response.text[:120]}"
                    span.fail(LLMError(last))
                    continue
                usage = data.get("usage", {})
                tokens = {
                    "input": usage.get("prompt_tokens", 0),
                    "output": usage.get("total_tokens", 0) - usage.get("prompt_tokens", 0),  # includes thinking tokens
                    "total": usage.get("total_tokens", 0),
                    "reasoning": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0),
                }
                try:
                    text = data["choices"][0]["message"]["content"]
                    answer = parse_json(text)
                except (KeyError, IndexError, TypeError, ValueError) as error:
                    last = f"unreadable answer: {error}"
                    span.fail(LLMError(last))
                    continue
                span.set(gen_ai__response__model=data.get("model") or self.model, gen_ai__response__id=data.get("id"),
                         gen_ai__usage__input_tokens=tokens["input"], gen_ai__usage__output_tokens=tokens["output"],
                         gen_ai__usage__reasoning__output_tokens=tokens["reasoning"], gen_ai__usage__total_tokens=tokens["total"],
                         gen_ai__output__messages=[{"role": "assistant", "content": text[:6000]}],
                         gen_ai__response__finish_reasons=[str(data["choices"][0].get("finish_reason"))])
                return answer, tokens, ms
        raise LLMError(f"model call failed after retries: {last}")


def parse_json(text: str) -> dict:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("no JSON object in the model's answer")
    value = json.loads(text[start:end + 1])
    if not isinstance(value, dict):
        raise ValueError("the model's answer is not a JSON object")
    return value


class ScriptedLLM:
    """A stand-in model for tests: answers come from a function of (role, prompt)."""

    def __init__(self, answer):
        self.answer = answer
        self.calls: list[dict] = []

    def complete_json(self, system: str, user: str) -> tuple[dict, dict, int]:
        role = "triage" if "TRIAGE" in system else "fixer" if "FIXER" in system else "reviewer"
        self.calls.append({"role": role, "system": system, "user": user})
        tokens_in = (len(system) + len(user)) // 4
        return self.answer(role, system, user), {"input": tokens_in, "output": 60, "total": tokens_in + 60}, 5
