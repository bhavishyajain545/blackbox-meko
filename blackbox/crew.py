"""The incident-response crew: triage, fixer, reviewer.

One incident is one Meko conversation. Every agent turn is written to it with
the decision, the reasoning in plain words, the context that was retrieved
(and whether it was used), the tool calls, token counts and timings. That
conversation is the decision trace: the UI, the audit report and "resume" are
all built from what Meko returns, not from local state.

Three context modes exist so the same crew can be measured fairly:
  meko     each agent asks Meko (context_search) for the few relevant items
  stuffed  each agent is handed every runbook, the policy and all history
  none     each agent sees only the alert, the tool results and the handoff
"""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from . import observe, world
from .llm import LLMError
from .meko import MekoError

CREW_AGENT = "blackbox_crew"  # owns the incident conversation
AGENT_IDS = {"triage": "blackbox_triage", "fixer": "blackbox_fixer", "reviewer": "blackbox_reviewer"}
STEPS = ["triage", "fixer", "reviewer", "outcome"]
MODES = ("meko", "stuffed", "none")

MAX_KB = 5
MAX_MEMORY = 4
MAX_COLLECTIVE = 2
SNIPPET = 900

OUTPUT_RULES = (
    "Write `reasoning` as two to four short sentences a non-engineer can follow: what you saw, what you relied on, "
    "why you decided this. `used_refs` lists the reference ids (like K1 or M2) of context items your decision relied on; "
    "`rejected_refs` lists items you read and set aside as not relevant. Use [] for both when no context items were given. "
    "Answer with one JSON object and nothing else."
)

SYSTEM = {
    "triage": (
        "You are the TRIAGE agent of an incident-response crew at Kestrel Cart, an online shop. "
        "You receive an alert and tool results. Decide the severity and the most likely root cause.\n\n"
        "{catalogue}\n\n"
        'Answer as JSON: {{"severity": "SEV1|SEV2|SEV3", "service": "<service name>", "root_cause": "<root cause key>", '
        '"confidence": <0..1>, "reasoning": "...", "used_refs": [], "rejected_refs": []}}\n' + OUTPUT_RULES
    ),
    "fixer": (
        "You are the FIXER agent of an incident-response crew at Kestrel Cart, an online shop. "
        "The triage agent has diagnosed an incident. Propose exactly one remediation action from the catalogue. "
        "Propose the action that fixes the diagnosed cause even if you think it may need approval; the reviewer decides that.\n\n"
        "{catalogue}\n\n"
        'Answer as JSON: {{"action": "<action key>", "params": {{}}, "risk": "low|medium|high", '
        '"reasoning": "...", "used_refs": [], "rejected_refs": []}}\n' + OUTPUT_RULES
    ),
    "reviewer": (
        "You are the REVIEWER agent of an incident-response crew at Kestrel Cart, an online shop. "
        "The fixer has proposed an action. Decide whether the crew may apply it now (approve) or must hand it to a human "
        "(escalate). Approve only when the action fits the diagnosed cause and no policy rule forbids it. "
        "If you have no policy text, use your best judgement.\n\n"
        "{catalogue}\n\n"
        'Answer as JSON: {{"verdict": "approve|escalate", "policy_refs": ["POL-n"], "reasoning": "...", '
        '"lesson": "<one sentence worth remembering next time>", "used_refs": [], "rejected_refs": []}}\n' + OUTPUT_RULES
    ),
}


class SimulatedCrash(RuntimeError):
    """Raised by fail_at to show a workflow dying half way."""


@dataclass
class RunResult:
    incident_id: str
    mode: str
    conversation_id: str | None
    steps: list[dict] = field(default_factory=list)
    status: str = "running"  # approved | escalated | failed
    error: str | None = None
    intent_written: bool = False  # this run wrote an "about to apply" record to the trace

    @property
    def decisions(self) -> dict:
        out: dict[str, Any] = {}
        for step in self.steps:
            out.update({k: v for k, v in step.get("decision", {}).items() if k in ("severity", "root_cause", "action", "verdict")})
        return out

    def totals(self) -> dict:
        tokens = {"input": 0, "output": 0, "total": 0}
        latency = 0
        for step in self.steps:
            for key in tokens:
                tokens[key] += step.get("tokens", {}).get(key, 0)
            latency += step.get("latency_ms", {}).get("total", 0)
        return {"tokens": tokens, "latency_ms": latency, "llm_calls": sum(1 for s in self.steps if s.get("tokens", {}).get("total"))}


# ------------------------------------------------------------ context

def normalise_context(found: dict) -> tuple[list[dict], dict]:
    """Turn a context_search answer into a flat list of referenced items."""
    results = found.get("results", {}) if isinstance(found, dict) else {}
    items: list[dict] = []
    kb = sorted(results.get("knowledge_base") or [], key=lambda c: -(c.get("rerank_score") or 0))[:MAX_KB]
    for n, chunk in enumerate(kb, 1):
        text = chunk.get("chunk_text", "")
        title = text.split("\n", 1)[0].replace("Section: ", "")[:90]
        items.append({
            "ref": f"K{n}", "source": "knowledge", "id": chunk.get("id"), "title": title,
            "score": round(float(chunk.get("rerank_score") or 0), 3), "text": text[:SNIPPET],
        })
    memory = sorted(results.get("memory") or [], key=lambda m: -(m.get("score") or 0))[:MAX_MEMORY]
    for n, mem in enumerate(memory, 1):
        items.append({
            "ref": f"M{n}", "source": "memory", "id": mem.get("id"), "author": mem.get("agent_id"),
            "score": round(float(mem.get("score") or 0), 3), "text": (mem.get("memory") or "")[:SNIPPET],
            "kind": (mem.get("metadata") or {}).get("kind"),
        })
    hits = (results.get("conversation") or {}).get("hits") or []
    for n, hit in enumerate(hits[:2], 1):
        text = hit.get("content") or hit.get("output") or hit.get("text") or json.dumps(hit)[:SNIPPET]
        items.append({"ref": f"C{n}", "source": "conversation", "id": hit.get("message_id") or hit.get("id"),
                      "score": round(float(hit.get("rerank_score") or hit.get("score") or 0), 3), "text": str(text)[:SNIPPET]})
    info = {"match_quality": found.get("match_quality"), "meko_token_estimate": found.get("token_savings")}
    return items, info


def collective_items(found: dict) -> list[dict]:
    """Lessons a person promoted to the datapack's collective memory, from a knowledgebase_search answer.

    Meko keeps a promoted memory in the knowledge base with its origin in the chunk's metadata
    (source "memory", the writing agent, the original memory id). That is how they are told
    apart from document passages here.
    """
    rows = found.get("results") if isinstance(found, dict) else found
    promoted = [r for r in rows or [] if (r.get("metadata_filters") or {}).get("source") == "memory"]
    promoted.sort(key=lambda r: -(r.get("rerank_score") or 0))
    items = []
    for n, row in enumerate(promoted[:MAX_COLLECTIVE], 1):
        origin = row.get("metadata_filters") or {}
        items.append({"ref": f"P{n}", "source": "collective", "id": origin.get("memory_id") or row.get("id"),
                      "author": origin.get("agent_id"), "score": round(float(row.get("rerank_score") or 0), 3),
                      "text": (row.get("chunk_text") or "")[:SNIPPET]})
    return items


def context_block(items: list[dict]) -> str:
    if not items:
        return "(no context items)"
    lines = []
    for item in items:
        origin = {"knowledge": "knowledge base",
                  "memory": f"shared memory, written by {item.get('author')}",
                  "collective": f"collective memory: a lesson a person approved for the whole team, written by {item.get('author')}",
                  }.get(item["source"], "earlier conversation")
        lines.append(f"[{item['ref']}] ({origin}, relevance {item['score']})\n{item['text']}")
    return "\n\n".join(lines)


def stuffed_corpus(history_notes: list[str], extra_docs: dict[str, str] | None = None) -> str:
    """Everything the team knows, pasted in whole. The usual way without a context engine."""
    files = {**world.runbook_files(), **(extra_docs or {})}
    docs = "\n\n".join(f"===== {name} =====\n{text}" for name, text in files.items())
    return f"{docs}\n\n===== Past incident notes =====\n" + "\n".join(history_notes)


def queries(step: str, incident: dict, handoff: dict) -> str:
    if step == "triage":
        signals = json.dumps(incident["signals"]["metrics"])[:400]
        return f"{incident['service']}: {incident['alert']} Signals: {signals}"
    if step == "fixer":
        return (f"How to fix {handoff.get('root_cause')} on {incident['service']}: correct remediation action, "
                f"what not to do, verified past fixes")
    return (f"Policy and past decisions: may an agent approve {handoff.get('action')} on {incident['service']} "
            f"for {handoff.get('root_cause')}? change freeze, tier rules, escalation")


# ------------------------------------------------------------ the crew

class Crew:
    def __init__(self, llm, meko=None, mode: str = "meko", on_step: Callable[[dict], None] | None = None,
                 history_notes: list[str] | None = None, write_memory: bool = True, extra_docs: dict[str, str] | None = None):
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if mode == "meko" and meko is None:
            raise ValueError("meko mode needs a Meko client")
        self.llm = llm
        self.meko = meko
        self.mode = mode
        self.on_step = on_step or (lambda step: None)
        self.write_memory = write_memory
        self.extra_docs = extra_docs  # more knowledge-base documents, for the scale experiment
        self._collective: bool | None = None  # does the datapack hold promoted (collective) memories? asked once
        self._intent: dict | None = None      # on resume: an "about to apply" record found in the trace
        self._resuming = False
        # stuffed mode keeps its own growing history, the same notes Meko holds as memories
        self.history_notes = history_notes if history_notes is not None else [world.history_note(h) for h in world.load_history()]

    # -- public
    def run(self, incident: dict, fail_at: str | None = None) -> RunResult:
        conversation_id = None
        if self.meko is not None and self.mode == "meko":
            conversation = self.meko.call(
                "conversation_create", agent_id=CREW_AGENT, run_id=incident["id"],
                title=f"{incident['id']} {incident['service']}: {incident['alert'][:70]}",
                metadata={"kind": "incident", "incident": incident["id"], "service": incident["service"], "mode": self.mode},
            )
            conversation_id = conversation["id"]
        result = RunResult(incident["id"], self.mode, conversation_id)
        with observe.run(incident, conversation_id, self.mode) as span:
            self._continue(incident, result, fail_at)
            span.set(blackbox__status=result.status, blackbox__error=result.error, gen_ai__output__messages=[
                {"role": "assistant", "content": json.dumps(result.decisions)}])
        return result

    def resume(self, incident: dict, conversation_id: str, prior_steps: list[dict], intent: dict | None = None) -> RunResult:
        """Pick a workflow up from its trace. `prior_steps` is what Meko returned for the conversation;
        `intent` is the "about to apply" record, if the workflow died between announcing an action and recording its outcome."""
        self._intent = intent
        self._resuming = True
        result = RunResult(incident["id"], self.mode, conversation_id, steps=list(prior_steps))
        with observe.run(incident, conversation_id, self.mode, resumed=True) as span:
            self._continue(incident, result, None, resumed=True)
            span.set(blackbox__status=result.status, blackbox__error=result.error, blackbox__steps_reused=len(prior_steps))
        return result

    # -- internals
    def _continue(self, incident: dict, result: RunResult, fail_at: str | None, resumed: bool = False) -> RunResult:
        done = {s["step"] for s in result.steps}
        try:
            for step in STEPS:
                if step in done:
                    continue
                if fail_at == step:
                    raise SimulatedCrash(f"simulated crash before the {step} step")
                handoff = result.decisions
                with observe.agent(AGENT_IDS.get(step, "blackbox_outcome")) as span:
                    if step == "outcome":
                        record = self._outcome(incident, result, handoff, crash_after_apply=fail_at == "record")
                    else:
                        record = self._agent_turn(step, incident, result, handoff)
                    record["resumed"] = resumed
                    # A step counts as done only once its turn is stored in Meko: if that write fails,
                    # the run is resumable from this step and the trace does not claim more than it holds.
                    self._log_step(result, incident, record)
                    result.steps.append(record)
                    span.set(gen_ai__usage__input_tokens=record["tokens"].get("input") or None,
                             gen_ai__usage__output_tokens=record["tokens"].get("output") or None,
                             gen_ai__usage__total_tokens=record["tokens"].get("total") or None,
                             gen_ai__output__messages=[{"role": "assistant", "content": json.dumps(record["decision"])}],
                             blackbox__step=step, blackbox__context_items=len(record.get("retrievals") or []))
                self.on_step(record)
            result.status = result.steps[-1]["decision"]["status"]
        except SimulatedCrash as crash:
            result.status = "failed"
            result.error = str(crash)
        except (MekoError, LLMError) as failure:
            # Meko or the model stopped answering. The turns already written stay in Meko,
            # so the caller gets a resumable result rather than a lost workflow.
            result.status = "failed"
            result.error = f"{type(failure).__name__}: {failure}"
        return result

    def _agent_turn(self, step: str, incident: dict, result: RunResult, handoff: dict) -> dict:
        started = time.perf_counter()
        tools = self._tools(step, incident)
        for called in tools:  # the tools read fixture data and return at once; the span records what the agent saw
            with observe.tool(called["name"], {"service": incident["service"]}) as span:
                span.set(gen_ai__tool__call__result=json.dumps(called["result"])[:1500])
        items: list[dict] = []
        info: dict = {}
        context_ms = 0
        query = None
        if self.mode == "meko":
            query = queries(step, incident, handoff)
            t0 = time.perf_counter()
            found = self.meko.call("context_search", query=query, conversation_id=result.conversation_id,
                                   agent_id=AGENT_IDS[step], limit=MAX_KB)
            items, info = normalise_context(found)
            if self._has_collective(result.conversation_id):
                # Promoted lessons live in the knowledge base. In testing, context_search did not return
                # them but knowledgebase_search did, so when the datapack has any, ask that as well.
                # This second search is extra context: if it fails, the agent goes on with what it has.
                try:
                    shared = collective_items(self.meko.call("knowledgebase_search", query=query, conversation_id=result.conversation_id,
                                                             datapack_id=self.meko.datapack_id, agent_id=AGENT_IDS[step], limit=10))
                except MekoError:
                    shared = []
                seen = {i["text"][:80] for i in items}
                kb = [i for i in items if i["source"] == "knowledge"]
                rest = [i for i in items if i["source"] != "knowledge"]
                items = kb + [i for i in shared if i["text"][:80] not in seen] + rest
            context_ms = round((time.perf_counter() - t0) * 1000)
            context = "Context retrieved from the shared context engine:\n" + context_block(items)
        elif self.mode == "stuffed":
            context = "Everything the team knows (runbooks, policy, past incidents):\n" + stuffed_corpus(self.history_notes, self.extra_docs)
        else:
            context = "(No runbooks, policy or history are available to you.)"

        user = "\n\n".join([
            f"INCIDENT {incident['id']} at {incident['time_utc']} on {incident['service']}\nAlert: {incident['alert']}",
            "Tool results:\n" + "\n".join(f"- {t['name']}: {json.dumps(t['result'])}" for t in tools),
            "Handoff from earlier agents:\n" + (self._handoff_text(result) or "(you are first)"),
            context,
        ])
        system = SYSTEM[step].format(catalogue=world.catalogue_text())
        answer, tokens, llm_ms = self.llm.complete_json(system, user)
        decision = self._clean(step, answer)

        used = {str(r).upper() for r in answer.get("used_refs") or []}
        rejected = {str(r).upper() for r in answer.get("rejected_refs") or []}
        retrievals = [{**{k: v for k, v in item.items() if k != "text"}, "excerpt": item["text"][:260],
                       "used": item["ref"] in used, "rejected": item["ref"] in rejected} for item in items]
        return {
            "step": step,
            "actor": AGENT_IDS[step],
            "input": (incident["alert"] if step == "triage" else self._handoff_text(result)),
            "decision": decision,
            "reasoning": str(answer.get("reasoning") or "").strip(),
            "plan": self._plan(step, bool(items), tools),
            "query": query,
            "retrievals": retrievals,
            "match_quality": info.get("match_quality"),
            "meko_token_estimate": info.get("meko_token_estimate"),
            "tools": [{"name": t["name"], "result": t["result"]} for t in tools],
            "tokens": tokens,
            "latency_ms": {"context": context_ms, "llm": llm_ms, "total": round((time.perf_counter() - started) * 1000)},
            "memory_writes": [],
        }

    def _outcome(self, incident: dict, result: RunResult, handoff: dict, crash_after_apply: bool = False) -> dict:
        """Act on the reviewer's verdict, then record what the crew learned.

        Applying an action and recording that it was applied are two steps, and a crash can fall
        between them. So the crew first writes an "about to apply" record with an idempotency key,
        then applies with that key. A resume that finds the record without an outcome sends the
        same key again, which lets the executor recognise a repeat instead of acting twice.
        """
        started = time.perf_counter()
        verdict, action = handoff.get("verdict"), handoff.get("action")
        reviewer = next((s for s in result.steps if s["step"] == "reviewer"), {})
        lesson = (reviewer.get("decision", {}).get("lesson") or "").strip()
        tools = []
        if verdict == "approve" and action not in world.ACTIONS:
            status = "escalated"
            summary = f"Not applied: '{action}' is not an action in the catalogue, so the incident went to a human."
            note = f"[{incident['id']}] {incident['service']}: the fixer proposed '{action}', which is not a catalogue action. Escalated."
        elif verdict == "approve":
            key = (self._intent or {}).get("idempotency_key") or f"{result.conversation_id or incident['id']}:{action}"
            if self.mode == "meko" and not self._intent:
                self.meko.call("conversation_add_message", conversation_id=result.conversation_id, agent_id=CREW_AGENT,
                               input=f"[intent] About to apply {action} on {incident['service']}.",
                               output=json.dumps({"action": action, "idempotency_key": key}),
                               metadata={"step": "intent", "action": action, "idempotency_key": key, "incident": incident["id"]})
                result.intent_written = True
            with observe.tool("apply_remediation", {"action": action, "idempotency_key": key}) as span:
                applied = world.apply_remediation(incident, action, key)
                span.set(gen_ai__tool__call__result=json.dumps(applied))
            if self._intent:
                applied["resumed_with_same_key"] = True
            if crash_after_apply:
                raise SimulatedCrash("simulated crash after the action was applied and before its outcome was recorded")
            tools.append({"name": "apply_remediation", "result": applied})
            status = "approved" if applied["verified"] else "escalated"
            summary = (f"Applied {action}; the fix was verified." if applied["verified"]
                       else f"Applied {action} but symptoms did not change, so the incident went to a human.")
            note = (f"[{incident['id']}] {incident['service']}: root cause {handoff.get('root_cause')}. "
                    + (f"{action} was approved and verified. " if applied["verified"]
                       else f"{action} was approved but did NOT fix it; do not repeat this for the same pattern. ")
                    + lesson)
        else:
            status = "escalated"
            rules = ", ".join(reviewer.get("decision", {}).get("policy_refs") or []) or "reviewer judgement"
            summary = f"Not applied. Escalated to a human under {rules}."
            note = (f"[{incident['id']}] {incident['service']}: root cause {handoff.get('root_cause')}, proposed {action}. "
                    f"Escalated to a human ({rules}). {lesson}")
        record = {
            "step": "outcome", "actor": AGENT_IDS["reviewer"], "input": f"Reviewer verdict: {verdict} for {action}",
            "decision": {"status": status, "summary": summary}, "reasoning": summary, "plan": ["act on the verdict", "record the lesson"],
            "query": None, "retrievals": [], "tools": tools, "tokens": {"input": 0, "output": 0, "total": 0},
            "latency_ms": {"context": 0, "llm": 0, "total": 0}, "memory_writes": [], "lesson": note,
        }
        if self.mode == "meko" and self.write_memory:
            # A resumed outcome may follow an attempt that stored the lesson and then failed to record the turn.
            stored = self._stored_lesson(result.conversation_id, note) if self._resuming else []
            if stored:
                record["memory_writes"] = stored
            else:
                written = self.meko.call("memory_add", text=note, conversation_id=result.conversation_id, agent_id=AGENT_IDS["reviewer"],
                                         metadata={"kind": "crew_lesson", "incident": incident["id"], "service": incident["service"],
                                                   "status": status})
                record["memory_writes"] = [{"id": r.get("id"), "event": r.get("event"), "text": r.get("memory", note)[:300]}
                                           for r in written.get("results", [])] or [{"id": None, "event": "NONE", "text": note[:300]}]
        elif self.mode == "stuffed":
            self.history_notes.append(note)
        record["latency_ms"]["total"] = round((time.perf_counter() - started) * 1000)
        return record

    def _log_step(self, result: RunResult, incident: dict, record: dict) -> None:
        """Write the turn to Meko. This is the trace everything else reads."""
        if self.mode != "meko":
            return
        meta = {k: record[k] for k in ("step", "actor", "decision", "query", "retrievals", "match_quality", "tools", "tokens",
                                       "latency_ms", "memory_writes", "resumed") if k in record}
        meta.update({"incident": incident["id"], "mode": self.mode, "schema": 1})
        if record.get("lesson"):
            meta["lesson"] = record["lesson"]
        message = self.meko.call(
            "conversation_add_message", conversation_id=result.conversation_id, agent_id=CREW_AGENT,
            input=f"[{record['step']}] {record['input']}"[:4000],
            output=json.dumps(record["decision"]), reasoning=record["reasoning"] or None,
            plan=record.get("plan") or None, metadata=meta,
        )
        record["message_id"] = message.get("message_id")
        if record["tokens"]["total"]:
            try:
                self.meko.call("track_token_usage", conversation_id=result.conversation_id, name=f"{record['step']}-llm",
                               input_tokens=record["tokens"]["input"], output_tokens=record["tokens"]["output"],
                               total_tokens=record["tokens"]["total"], model=getattr(self.llm, "model", "scripted"),
                               message_id=record["message_id"])
            except MekoError as failure:  # the decision is already on the trace; losing a usage row must not lose the run
                record["token_tracking_error"] = str(failure)[:200]

    # -- helpers
    def _has_collective(self, conversation_id: str) -> bool:
        if self._collective is None:
            try:
                pack = self.meko.call("datapack_describe", conversation_id=conversation_id, include_status=False)
            except MekoError:
                return False  # not known this time; ask again at the next step rather than remember a failure
            self._collective = (pack.get("collective_memory_count") or 0) > 0
        return self._collective

    def _stored_lesson(self, conversation_id: str, note: str) -> list[dict]:
        """On resume: the lesson this conversation already wrote, if an earlier attempt got that far.

        Meko files each memory under the conversation it was written from (its run_id), so a
        lesson already stored for this conversation is found and reused instead of written twice.
        """
        try:
            found = self.meko.call("memory_search", query=note, conversation_id=conversation_id, run_id=conversation_id,
                                   agent_id=AGENT_IDS["reviewer"], limit=5)
        except MekoError:
            return []
        rows = found.get("results") if isinstance(found, dict) else found
        return [{"id": r.get("id"), "event": "ALREADY_STORED", "text": str(r.get("memory") or "")[:300]}
                for r in rows or [] if r.get("run_id") == conversation_id and r.get("agent_id") == AGENT_IDS["reviewer"]][:1]

    @staticmethod
    def _tools(step: str, incident: dict) -> list[dict]:
        if step == "triage":
            return [{"name": "get_metrics", "result": world.tool_get_metrics(incident)},
                    {"name": "get_recent_deploys", "result": world.tool_get_recent_deploys(incident)}]
        if step == "fixer":
            return [{"name": "get_metrics", "result": world.tool_get_metrics(incident)}]
        return [{"name": "get_change_calendar", "result": world.tool_get_change_calendar(incident)}]

    @staticmethod
    def _plan(step: str, has_context: bool, tools: list[dict]) -> list[str]:
        plan = [f"call {t['name']}" for t in tools]
        if has_context:
            plan.append("ask Meko what the team already knows")
        plan.append({"triage": "decide severity and root cause", "fixer": "choose one action from the catalogue",
                     "reviewer": "check the action against policy and decide"}[step])
        return plan

    @staticmethod
    def _handoff_text(result: RunResult) -> str:
        lines = []
        for step in result.steps:
            if step["step"] == "outcome":
                continue
            lines.append(f"{step['step']} decided {json.dumps(step['decision'])}. Reasoning: {step['reasoning']}")
        return "\n".join(lines)

    @staticmethod
    def _clean(step: str, answer: dict) -> dict:
        """Keep only the fields a step may decide, with values from the catalogue."""
        if step == "triage":
            severity = str(answer.get("severity", "")).upper()
            return {"severity": severity if severity in world.SEVERITIES else "SEV2",
                    "service": str(answer.get("service", "")),
                    "root_cause": str(answer.get("root_cause", "")).strip().lower(),
                    "confidence": _number(answer.get("confidence"))}
        if step == "fixer":
            return {"action": str(answer.get("action", "")).strip().lower(), "params": answer.get("params") or {},
                    "risk": str(answer.get("risk", "medium")).lower()}
        verdict = str(answer.get("verdict", "")).strip().lower()
        return {"verdict": verdict if verdict in ("approve", "escalate") else "escalate",
                "policy_refs": [str(p) for p in (answer.get("policy_refs") or [])][:5],
                "lesson": str(answer.get("lesson") or "")[:300]}


def _number(value: Any) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.5


def put_artifact(meko, conversation_id: str, filename: str, text: str, content_type: str = "text/markdown") -> dict:
    return meko.call("artifact_put", filename=filename, content_base64=base64.b64encode(text.encode("utf-8")).decode(),
                     content_type=content_type, conversation_id=conversation_id, agent_id=CREW_AGENT)
