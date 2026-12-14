"""Read decision traces back from Meko and turn them into things people read:
a timeline, a plain-language explanation and an audit report.

Nothing here calls a model. Every sentence is assembled from fields the agents
wrote to the trace at the time, so the explanation cannot drift from the record.
"""

from __future__ import annotations

import ast
import json
import time

from . import world
from .crew import CREW_AGENT, STEPS

AGENT_NAMES = {"triage": "Triage agent", "fixer": "Fixer agent", "reviewer": "Reviewer agent", "outcome": "Outcome"}


def _as_dict(value) -> dict:
    """Meko returns metadata as a dict, a JSON string or a Python-repr string depending on the call."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        for parse in (json.loads, ast.literal_eval):
            try:
                parsed = parse(value)
                if isinstance(parsed, dict):
                    return parsed
            except (ValueError, SyntaxError):
                continue
    return {}


def _tidy(item: dict) -> dict:
    """Early traces stored conversation hits as raw JSON; show their text and relevance instead."""
    excerpt = item.get("excerpt") or ""
    if item.get("source") == "conversation" and excerpt.startswith('{"content"'):
        import re
        body = re.match(r'\{"content": "((?:[^"\\]|\\.)*)', excerpt)
        score = re.search(r'"rerank_score": ([0-9.]+)', excerpt)
        if body:
            try:
                text = json.loads('"' + body.group(1).rstrip("\\") + '"')
            except ValueError:
                text = body.group(1)
            item = {**item, "excerpt": text, "score": round(float(score.group(1)), 3) if score else item.get("score", 0)}
    return item


def steps_from_conversation(conversation: dict) -> list[dict]:
    """Rebuild the crew's steps from a Meko conversation, in workflow order."""
    steps = []
    promoted = False
    for message in conversation.get("messages") or []:
        meta = _as_dict(message.get("metadata"))
        if meta.get("step") == "promotion":
            promoted = True
        if meta.get("step") not in STEPS:
            continue
        step = {k: meta.get(k) for k in ("step", "actor", "decision", "query", "retrievals", "match_quality", "tools", "tokens",
                                        "latency_ms", "memory_writes", "resumed", "lesson")}
        step["decision"] = step["decision"] or {}
        step["retrievals"] = [_tidy(r) for r in step["retrievals"] or []]
        step["tools"] = step["tools"] or []
        step["tokens"] = step["tokens"] or {"input": 0, "output": 0, "total": 0}
        step["latency_ms"] = step["latency_ms"] or {"context": 0, "llm": 0, "total": 0}
        step["memory_writes"] = step["memory_writes"] or []
        step["reasoning"] = message.get("reasoning") or ""
        step["plan"] = message.get("plan") or []
        text = message.get("input") or ""
        step["input"] = text.split("] ", 1)[1] if text.startswith("[") and "] " in text else text
        step["message_id"] = message.get("message_id")
        step["at"] = message.get("created_at")
        steps.append(step)
    # one record per step: the first written wins, later duplicates are ignored
    seen, ordered = set(), []
    for step in sorted(steps, key=lambda s: (STEPS.index(s["step"]), str(s["at"]))):
        if step["step"] not in seen:
            seen.add(step["step"])
            step["promoted"] = promoted and step["step"] == "outcome"
            ordered.append(step)
    return ordered


def pending_intent(conversation: dict) -> dict | None:
    """The crew's "about to apply" record, if it announced an action and no outcome followed."""
    intent, has_outcome = None, False
    for message in conversation.get("messages") or []:
        meta = _as_dict(message.get("metadata"))
        if meta.get("step") == "intent":
            intent = {"action": meta.get("action"), "idempotency_key": meta.get("idempotency_key"), "message_id": message.get("message_id")}
        if meta.get("step") == "outcome":
            has_outcome = True
    return None if has_outcome else intent


def newest_write(conversation: dict) -> str | None:
    """When the newest stored turn was written. (The conversation's own updated_at is no use for
    this: Meko moves it when the conversation is read, not only when it is written.)"""
    stamps = [str(m["created_at"]) for m in conversation.get("messages") or [] if m.get("created_at")]
    return max(stamps) if stamps else None


def fetch_steps(meko, conversation_id: str, expect: int | None = None, wait_s: float = 25.0,
                expect_intent: bool = False) -> tuple[dict, list[dict]]:
    """Read one incident's trace. Meko writes turns in the background, so when
    the caller knows how many steps to expect (and whether an "about to apply"
    record was written) this waits briefly for them."""
    deadline = time.time() + wait_s
    while True:
        conversation = meko.call("conversation_get", conversation_id=conversation_id, agent_id=CREW_AGENT,
                                 include_messages=True, limit=50)
        steps = steps_from_conversation(conversation)
        complete = (expect is None or len(steps) >= expect) and (
            not expect_intent or pending_intent(conversation) is not None or any(s["step"] == "outcome" for s in steps))
        if complete or time.time() > deadline:
            return conversation, steps
        time.sleep(1.5)


def status_of(steps: list[dict]) -> str:
    done = [s["step"] for s in steps]
    if "outcome" in done:
        return steps[-1]["decision"].get("status", "unknown")
    return "interrupted"


def next_step(steps: list[dict]) -> str | None:
    done = {s["step"] for s in steps}
    return next((s for s in STEPS if s not in done), None)


def summarise(conversation_id: str, incident: dict, steps: list[dict], intent: dict | None = None) -> dict:
    """The whole incident in one object, as the UI and the report use it."""
    tokens = sum(s["tokens"].get("total", 0) for s in steps)
    latency = sum(s["latency_ms"].get("total", 0) for s in steps)
    decisions: dict = {}
    for step in steps:
        decisions.update({k: v for k, v in step["decision"].items() if k in ("severity", "root_cause", "action", "verdict")})
    return {
        "conversation_id": conversation_id,
        "incident": {k: incident[k] for k in ("id", "time_utc", "service", "alert")},
        "status": status_of(steps),
        "next_step": next_step(steps),
        "decisions": decisions,
        "tokens": tokens,
        "latency_ms": latency,
        "steps": steps,
        "pending_intent": intent,
        "explanation": explain(incident, steps, intent),
    }


# ------------------------------------------------------------ plain language

def _source_phrase(item: dict) -> str:
    if item.get("source") == "memory":
        who = {"blackbox_reviewer": "the Reviewer agent after an earlier incident",
               "blackbox_oncall_history": "the on-call team's past-incident notes"}.get(item.get("author"), f"{item.get('author')}")
        return f"a shared memory written by {who}"
    if item.get("source") == "collective":
        who = {"blackbox_reviewer": "the Reviewer agent"}.get(item.get("author"), f"{item.get('author')}")
        return f"the team's collective memory (a lesson written by {who} and approved by a person)"
    if item.get("source") == "knowledge":
        return f"the knowledge base ({item.get('title', 'a runbook')})"
    return "an earlier conversation"


def explain(incident: dict, steps: list[dict], intent: dict | None = None) -> list[dict]:
    """A walkthrough for a non-technical reader: one short paragraph per step."""
    out = [{"title": "What happened", "who": "Alert",
            "text": f"At {incident['time_utc'].replace('T', ' ').replace('Z', ' UTC')} an alert arrived for {incident['service']}: {incident['alert']}"}]
    for step in steps:
        d = step["decision"]
        used = [r for r in step["retrievals"] if r.get("used")]
        looked = len(step["retrievals"])
        context = ""
        if looked:
            context = f" It asked Meko what the team already knew and got {looked} items back; it relied on {len(used)} of them"
            if used:
                context += ", the strongest being " + _source_phrase(max(used, key=lambda r: r.get("score") or 0))
            context += "."
        if step["step"] == "triage":
            title = f"Triage: {d.get('severity')} — {d.get('root_cause', '').replace('_', ' ')}"
            text = (f"The Triage agent checked the service's metrics and recent deploys.{context} "
                    f"It rated the incident {d.get('severity')} ({world.SEVERITIES.get(d.get('severity'), '')}) "
                    f"and named the likely cause: {d.get('root_cause', '').replace('_', ' ')}. In its words: {step['reasoning']}")
        elif step["step"] == "fixer":
            title = f"Fix proposed: {d.get('action', '').replace('_', ' ')}"
            text = (f"The Fixer agent read the diagnosis from the trace.{context} It proposed one action from the approved catalogue: "
                    f"{d.get('action')} ({world.ACTIONS.get(d.get('action'), 'not a catalogue action')}) In its words: {step['reasoning']}")
        elif step["step"] == "reviewer":
            rules = ", ".join(d.get("policy_refs") or []) or "no specific rule"
            title = "Review: approved" if d.get("verdict") == "approve" else "Review: sent to a human"
            text = (f"The Reviewer agent checked the change calendar.{context} "
                    f"It decided to {'approve the action' if d.get('verdict') == 'approve' else 'escalate to a human'}, citing {rules}. "
                    f"In its words: {step['reasoning']}")
        else:
            title = "Outcome"
            text = d.get("summary", "")
            if step.get("memory_writes"):
                text += " The lesson was saved to shared memory so every agent starts the next incident knowing it."
        if step.get("resumed"):
            text += " (This step ran after the workflow was resumed from its trace.)"
        out.append({"title": title, "who": AGENT_NAMES[step["step"]], "text": text.strip(), "step": step["step"]})
    if steps and "outcome" not in {s["step"] for s in steps}:
        text = (f"The workflow stopped before the {next_step(steps)} step. Everything above is saved in Meko, "
                "so it can be resumed from this point without repeating the finished steps.")
        if intent:
            text = (f"The workflow stopped after the crew had announced it was about to apply {intent.get('action')} and before it "
                    "recorded the result. Resuming sends the same idempotency key again, so an executor that honours the key "
                    "recognises the repeat instead of acting twice.")
        out.append({"title": "Interrupted", "who": "System", "text": text})
    return out


def audit_report(summary: dict, datapack: str = "") -> str:
    """A markdown audit report for one incident, generated from trace data only."""
    inc, d = summary["incident"], summary["decisions"]
    lines = [
        f"# Audit report: {inc['id']}",
        "",
        f"- Service: {inc['service']}",
        f"- Alert time: {inc['time_utc']}",
        f"- Alert: {inc['alert']}",
        f"- Final status: **{summary['status']}**",
        f"- Decisions: severity {d.get('severity')}, root cause `{d.get('root_cause')}`, action `{d.get('action')}`, reviewer verdict {d.get('verdict')}",
        f"- Model tokens used: {summary['tokens']}; time in agent steps: {summary['latency_ms'] / 1000:.1f} s",
        f"- Trace source: Meko conversation `{summary['conversation_id']}`" + (f" in datapack `{datapack}`" if datapack else ""),
        "",
        "## Plain-language account",
        "",
    ]
    lines += [f"**{p['title']}** ({p['who']}). {p['text']}\n" for p in summary["explanation"]]
    lines += ["## Evidence by step", ""]
    for step in summary["steps"]:
        lines += [f"### {AGENT_NAMES[step['step']]}", "",
                  f"- Decision: `{json.dumps(step['decision'])}`",
                  f"- Reasoning recorded at the time: {step['reasoning']}",
                  f"- Tokens: {step['tokens'].get('total', 0)} (in {step['tokens'].get('input', 0)}, out {step['tokens'].get('output', 0)}); "
                  f"time: {step['latency_ms'].get('total', 0)} ms (context {step['latency_ms'].get('context', 0)} ms, model {step['latency_ms'].get('llm', 0)} ms)",
                  f"- Meko message id: `{step.get('message_id')}`" + ("; ran after resume" if step.get("resumed") else "")]
        if step.get("query"):
            lines.append(f"- Context query: \"{step['query']}\" (match quality reported by Meko: {step.get('match_quality')})")
        for tool in step["tools"]:
            lines.append(f"- Tool call `{tool['name']}` returned `{json.dumps(tool['result'])[:400]}`")
        if step["retrievals"]:
            lines += ["", "| Ref | Source | Written by / document | Relevance | Used | Excerpt |", "|---|---|---|---|---|---|"]
            for r in step["retrievals"]:
                origin = r.get("author") if r["source"] in ("memory", "collective") else r.get("title", "")
                mark = "yes" if r.get("used") else ("set aside" if r.get("rejected") else "no")
                excerpt = (r.get("excerpt") or "").replace("\n", " ").replace("|", "/")[:160]
                lines.append(f"| {r['ref']} | {r['source']} | {origin} | {r.get('score')} | {mark} | {excerpt} |")
        for write in step.get("memory_writes") or []:
            lines.append(f"- Memory written (id `{write.get('id')}`): {write.get('text')}")
        lines.append("")
    lines += ["---", "Generated by Blackbox from the Meko decision trace. No model was used to write this report."]
    return "\n".join(lines)


def finalise(meko, incident: dict, conversation_id: str, datapack: str = "") -> dict:
    """After a run: read the finished trace back from Meko, write the audit
    report from it, store the report as a Meko artifact and link it to the conversation."""
    from .crew import put_artifact

    _, steps = fetch_steps(meko, conversation_id, expect=len(STEPS))
    summary = summarise(conversation_id, incident, steps)
    report = audit_report(summary, datapack)
    stored = put_artifact(meko, conversation_id, f"audit-{incident['id']}-{conversation_id[:8]}.md", report)
    meko.call("conversation_update", conversation_id=conversation_id, agent_id=CREW_AGENT,
              metadata={"kind": "incident", "incident": incident["id"], "service": incident["service"], "mode": "meko",
                        "status": summary["status"], "report_hash": stored.get("content_hash")})
    summary["report"] = {"content_hash": stored.get("content_hash"), "filename": stored.get("filename"), "markdown": report}
    return summary
