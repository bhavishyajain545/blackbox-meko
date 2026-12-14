"""Optional Sentry Agent Tracing for the crew. Off unless SENTRY_DSN is set.

Meko holds the decision trace: what each agent knew and why it decided. This module
sends the operational trace to Sentry: one trace per incident run, with a span for
each agent, each model call (with token usage) and each tool call, including every
call to Meko. It answers a different question: where did the time and the tokens go,
and what failed on the way.

    pip install "sentry-sdk>=3.0"
    SENTRY_DSN=https://...ingest.sentry.io/...   in .env

Span names and attributes follow Sentry's manual instrumentation guide for AI agents
(gen_ai.invoke_agent, gen_ai.chat, gen_ai.execute_tool).
"""

from __future__ import annotations

import contextlib
import contextvars
import json
import os

_enabled = False
_agent: contextvars.ContextVar[str | None] = contextvars.ContextVar("blackbox_agent", default=None)


def init() -> bool:
    """Start the Sentry SDK once, if a DSN is configured. Returns whether tracing is on."""
    global _enabled
    dsn = os.environ.get("SENTRY_DSN", "").strip()
    if _enabled or not dsn:
        return _enabled
    try:
        import sentry_sdk
    except ImportError:
        return False
    sentry_sdk.init(
        dsn=dsn,
        traces_sample_rate=1.0,
        environment=os.environ.get("SENTRY_ENVIRONMENT", "local"),
        release=os.environ.get("SENTRY_RELEASE") or None,
        # prompts and answers are synthetic incident data here; turn these off for anything real
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
        # do not add sentry-trace / baggage headers to the calls to Meko and Vertex
        trace_propagation_targets=[],
    )
    _enabled = True
    return True


def enabled() -> bool:
    return _enabled


class _Off:
    """What the helpers yield when tracing is off: accepts the same calls and does nothing."""

    def set(self, **attributes):
        pass

    def fail(self, error):
        pass


class _On:
    def __init__(self, span):
        self.span = span

    def set(self, **attributes):
        for key, value in attributes.items():
            if value is None:
                continue
            if isinstance(value, (dict, list)):
                value = json.dumps(value)[:8000]
            self.span.set_attribute(key.replace("__", "."), value)

    def fail(self, error):
        self.span.status = "error"
        self.span.set_attribute("error.type", type(error).__name__)
        self.span.set_attribute("sentry.status.message", str(error)[:500])


@contextlib.contextmanager
def _span(name: str, attributes: dict):
    if not _enabled:
        yield _Off()
        return
    import sentry_sdk

    with sentry_sdk.start_span(name=name, attributes={k: v for k, v in attributes.items() if v is not None}) as span:
        handle = _On(span)
        try:
            yield handle
        except Exception as error:
            handle.fail(error)
            raise


@contextlib.contextmanager
def run(incident: dict, conversation_id: str | None, mode: str, resumed: bool = False):
    """One incident through the crew: a new trace, tied to the Meko conversation id."""
    if not _enabled:
        yield _Off()
        return
    import sentry_sdk
    import sentry_sdk.ai

    sentry_sdk.traces.new_trace()
    if conversation_id:
        sentry_sdk.ai.set_conversation_id(conversation_id)
    token = _agent.set("blackbox_crew")
    try:
        with _span("invoke_agent blackbox_crew", {
            "sentry.op": "gen_ai.invoke_agent", "gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "blackbox_crew",
            "gen_ai.pipeline.name": "incident-response", "blackbox.incident": incident["id"], "blackbox.service": incident["service"],
            "blackbox.mode": mode, "blackbox.resumed": resumed, "blackbox.meko_conversation": conversation_id,
            "gen_ai.input.messages": json.dumps([{"role": "user", "content": incident["alert"]}]),
        }) as handle:
            yield handle
    finally:
        _agent.reset(token)
        sentry_sdk.flush(timeout=5)


@contextlib.contextmanager
def agent(name: str):
    token = _agent.set(name)
    try:
        with _span(f"invoke_agent {name}", {"sentry.op": "gen_ai.invoke_agent", "gen_ai.operation.name": "invoke_agent",
                                           "gen_ai.agent.name": name}) as handle:
            yield handle
    finally:
        _agent.reset(token)


@contextlib.contextmanager
def chat(model: str, system: str, user: str, attempt: int = 0, reasoning: str | None = None):
    """One model call. A call that hangs and is retried shows up as its own failed span."""
    with _span(f"chat {model}", {
        "sentry.op": "gen_ai.chat", "gen_ai.operation.name": "chat", "gen_ai.provider.name": "gcp.vertex_ai",
        "gen_ai.request.model": model, "gen_ai.agent.name": _agent.get(), "gen_ai.request.temperature": 0.0,
        "gen_ai.request.reasoning.level": reasoning, "blackbox.attempt": attempt,
        "gen_ai.system_instructions": system[:6000],
        "gen_ai.input.messages": json.dumps([{"role": "user", "content": user[:12000]}]),
    }) as handle:
        yield handle


@contextlib.contextmanager
def tool(name: str, arguments: dict | None = None, description: str | None = None):
    with _span(f"execute_tool {name}", {
        "sentry.op": "gen_ai.execute_tool", "gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": name,
        "gen_ai.agent.name": _agent.get(), "gen_ai.tool.description": description,
        "gen_ai.tool.call.arguments": json.dumps(arguments or {})[:4000],
    }) as handle:
        yield handle
