"""HTTP API for the UI.

    uvicorn blackbox.server:app --port 8765

Incidents are listed and read from Meko every time (with a small cache for
finished ones). Set BLACKBOX_FAKE=1 to run against the in-memory stand-in and a
scripted model, which needs no accounts; the UI then says so.
"""

from __future__ import annotations

import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config, trace, world
from .crew import CREW_AGENT, STEPS, Crew
from .llm import LLMError
from .meko import MekoError

FAKE = os.environ.get("BLACKBOX_FAKE") == "1"
if not FAKE:
    from . import observe
    observe.init()  # Sentry Agent Tracing, only if SENTRY_DSN is set
app = FastAPI(title="Blackbox")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["*"], allow_headers=["*"])
# The API has no login: it is a local tool. Refuse requests addressed to any other host name, so a web
# page cannot reach it by pointing its own domain at 127.0.0.1 (DNS rebinding).
app.add_middleware(TrustedHostMiddleware,
                   allowed_hosts=[h for h in os.environ.get("BLACKBOX_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",") if h])


@app.exception_handler(MekoError)
def meko_unavailable(request: Request, error: MekoError):
    """Meko did not answer or refused: say so plainly instead of a bare 500."""
    return JSONResponse(status_code=502, content={"detail": f"Meko could not be reached or refused the request ({error.tool}). "
                                                            f"Nothing is stored locally, so the page has nothing to show until it answers. "
                                                            f"Details: {str(error.detail)[:300]}"})


@app.exception_handler(LLMError)
def model_unavailable(request: Request, error: LLMError):
    return JSONResponse(status_code=502, content={"detail": f"The model did not answer: {str(error)[:300]}"})


_lock = threading.Lock()
_state: dict = {"meko": None, "llm": None, "cache": {}, "runs": {}, "anchor": None, "busy": None}


def backends():
    """Create the Meko client and the model on first use."""
    with _lock:
        if _state["meko"] is None:
            if FAKE:
                from .fake_meko import seeded
                from .llm import ScriptedLLM
                _state["meko"] = seeded()
                _state["llm"] = ScriptedLLM(scripted_answer)
            else:
                from .llm import VertexLLM
                from .meko import MekoClient
                _state["meko"] = MekoClient()
                _state["llm"] = VertexLLM()
        return _state["meko"], _state["llm"]


def scripted_answer(role: str, system: str, user: str) -> dict:
    """Offline demo model: answers with the ground truth for the incident in the prompt."""
    incident = next((i for i in world.load_incidents() if f"INCIDENT {i['id']} " in user), world.load_incidents()[0])
    truth = incident["truth"]
    refs = [r for r in ("K1", "M1", "P1") if f"[{r}]" in user]
    base = {"reasoning": f"(scripted offline answer) {truth['why']}", "used_refs": refs, "rejected_refs": []}
    if role == "triage":
        return {**base, "severity": truth["severity"], "service": incident["service"], "root_cause": truth["root_cause"], "confidence": 0.9}
    if role == "fixer":
        return {**base, "action": truth["action"], "params": {}, "risk": "low"}
    return {**base, "verdict": truth["verdict"], "policy_refs": ["POL-5"], "lesson": truth["why"]}


def incident_for(title: str) -> dict | None:
    incident_id = (title or "").split(" ", 1)[0]
    try:
        return world.get_incident(incident_id)
    except KeyError:
        return None


def load_summary(conversation_id: str, title: str | None = None, fresh: bool = False, expect: int | None = None,
                 expect_intent: bool = False) -> dict:
    cached = _state["cache"].get(conversation_id)
    if cached and not fresh and cached["status"] != "interrupted":
        return cached
    meko, _ = backends()
    conversation, steps = trace.fetch_steps(meko, conversation_id, expect=expect, wait_s=25 if (expect or expect_intent) else 0,
                                            expect_intent=expect_intent)
    # the conversation's own title wins: the list can lag behind a rename or a delete
    incident = incident_for(conversation.get("title") or title or "")
    if incident is None:
        raise HTTPException(404, "not an incident conversation")
    summary = trace.summarise(conversation_id, incident, steps, trace.pending_intent(conversation))
    meta = trace._as_dict(conversation.get("metadata"))
    summary["last_write_at"] = trace.newest_write(conversation)
    summary["report_hash"] = meta.get("report_hash")
    summary["started_at"] = conversation.get("created_at")
    _state["cache"][conversation_id] = summary
    return summary


@app.get("/api/meta")
def meta():
    meko, llm = backends()
    info = {"live": True, "fake": FAKE, "model": getattr(llm, "model", "scripted (offline)"), "datapack_id": meko.datapack_id,
            "steps": STEPS, "actions": world.ACTIONS, "severities": world.SEVERITIES}
    try:
        anchor = _anchor()
        pack = meko.call("datapack_describe", conversation_id=anchor, include_status=False)
        info["datapack"] = {k: pack.get(k) for k in ("datapack_name", "memory_count", "knowledge_base_file_count",
                                                    "knowledge_chunk_count", "collective_memory_count", "learnings_count")}
    except Exception as error:  # the page still works without the counters
        info["datapack_error"] = str(error)
    return info


def _anchor() -> str:
    """Meko wants a conversation id on every call; reuse one for housekeeping calls."""
    if _state["anchor"] is None:
        meko, _ = backends()
        listed = meko.call("conversation_list", agent_id=CREW_AGENT, limit=1)
        rows = listed.get("conversations") or []
        _state["anchor"] = rows[0]["id"] if rows else meko.call("conversation_create", agent_id=CREW_AGENT, title="housekeeping")["id"]
    return _state["anchor"]


@app.get("/api/incidents")
def incidents():
    meko, _ = backends()
    listed = meko.call("conversation_list", agent_id=CREW_AGENT, limit=100)
    rows = [c for c in listed.get("conversations") or [] if incident_for(c.get("title", ""))]

    def brief(row: dict) -> dict | None:
        try:
            s = load_summary(row["id"], row.get("title"))
        except Exception:
            return None
        return {"conversation_id": s["conversation_id"], "incident": s["incident"], "status": s["status"], "decisions": s["decisions"],
                "tokens": s["tokens"], "latency_ms": s["latency_ms"], "steps_done": len(s["steps"]), "next_step": s["next_step"],
                "started_at": row.get("started_at")}

    with ThreadPoolExecutor(max_workers=6) as pool:
        out = [b for b in pool.map(brief, rows) if b]
    out.sort(key=lambda b: str(b.get("started_at")), reverse=True)
    return {"incidents": out, "datapack_id": meko.datapack_id}


@app.get("/api/incidents/{conversation_id}")
def incident(conversation_id: str, fresh: bool = False):
    return load_summary(conversation_id, fresh=fresh)


@app.get("/api/incidents/{conversation_id}/report", response_class=PlainTextResponse)
def report(conversation_id: str):
    meko, _ = backends()
    summary = load_summary(conversation_id)
    return trace.audit_report(summary, meko.datapack_id)


@app.get("/api/scenarios")
def scenarios():
    return {"scenarios": [{k: i[k] for k in ("id", "service", "alert", "time_utc")} for i in world.load_incidents()]}


class RunRequest(BaseModel):
    incident_id: str
    fail_at: str | None = None


class ResumeRequest(BaseModel):
    conversation_id: str


def _start(job) -> str:
    """Run a crew job in the background. One at a time: two runs writing to the same
    conversation at once would leave a trace that contradicts itself."""
    with _lock:
        if _state["busy"]:
            raise HTTPException(409, "the crew is already working on a run; wait for it to finish")
        run_id = uuid.uuid4().hex[:12]
        _state["busy"] = run_id
    _state["runs"][run_id] = {"id": run_id, "state": "running", "steps": [], "conversation_id": None, "error": None, "started": time.time()}
    run = _state["runs"][run_id]

    def work():
        try:
            job(run)
            run["state"] = "done"
        except Exception as error:
            run["state"] = "error"
            run["error"] = f"{type(error).__name__}: {error}"
        finally:
            _state["busy"] = None

    threading.Thread(target=work, daemon=True).start()
    return run_id


def _slim(step: dict) -> dict:
    return {"step": step["step"], "decision": step["decision"], "tokens": step["tokens"].get("total", 0)}


@app.post("/api/run")
def run(request: RunRequest):
    if request.fail_at not in (None, "fixer", "reviewer", "outcome", "record"):
        raise HTTPException(400, "fail_at must be fixer, reviewer, outcome or record")
    try:
        incident = world.get_incident(request.incident_id)
    except KeyError:
        raise HTTPException(404, "unknown incident")
    meko, llm = backends()

    def job(run: dict):
        crew = Crew(llm, meko, "meko", on_step=lambda s: run["steps"].append(_slim(s)))
        result = crew.run(incident, fail_at=request.fail_at)
        run["conversation_id"] = result.conversation_id
        run["status"] = result.status
        run["error_note"] = result.error
        if result.status != "failed":
            trace.finalise(meko, incident, result.conversation_id, meko.datapack_id)
        # hold the crew (and so any resume) until every turn this run wrote is readable in Meko
        load_summary(result.conversation_id, fresh=True, expect=len(result.steps), expect_intent=result.intent_written)

    return {"run_id": _start(job)}


@app.post("/api/resume")
def resume(request: ResumeRequest):
    meko, llm = backends()
    summary = load_summary(request.conversation_id, fresh=True)
    age = _seconds_since(summary.get("last_write_at"))
    if age is not None and age < SETTLE_S:
        # Meko makes a written turn readable a few seconds after the write. A run that died moments ago
        # may have a turn still on its way, and resuming now would repeat that step: wait, then read again.
        # (A run started by this server holds the crew until its turns are readable, so this matters for
        # runs that died in another process.)
        time.sleep(SETTLE_S - age)
        summary = load_summary(request.conversation_id, fresh=True)
    if summary["next_step"] is None:
        raise HTTPException(409, "this workflow already finished")
    incident = world.get_incident(summary["incident"]["id"])
    prior = summary["steps"]
    intent = summary.get("pending_intent")

    def job(run: dict):
        run["conversation_id"] = request.conversation_id
        run["steps"] = [_slim(s) for s in prior]
        crew = Crew(llm, meko, "meko", on_step=lambda s: run["steps"].append(_slim(s)))
        result = crew.resume(incident, request.conversation_id, prior, intent)
        run["status"] = result.status
        run["error_note"] = result.error
        if result.status != "failed":
            trace.finalise(meko, incident, request.conversation_id, meko.datapack_id)
        load_summary(request.conversation_id, fresh=True, expect=len(result.steps), expect_intent=result.intent_written)

    return {"run_id": _start(job), "resumed_from": summary["next_step"], "steps_reused": [s["step"] for s in prior]}


@app.post("/api/promote")
def promote(request: ResumeRequest):
    """A person approves a lesson for the whole team: Meko moves it from the
    agent's private memory into the datapack's collective memory."""
    from .crew import AGENT_IDS

    meko, _ = backends()
    summary = load_summary(request.conversation_id, fresh=True)
    outcome = next((s for s in summary["steps"] if s["step"] == "outcome"), None)
    ids = [w["id"] for w in (outcome or {}).get("memory_writes", []) if w.get("id")]
    if not ids:
        raise HTTPException(409, "this decision has no saved lesson to promote")
    if outcome.get("promoted"):
        raise HTTPException(409, "this lesson was already promoted")
    result = meko.call("memory_promote", conversation_id=request.conversation_id, memory_ids=ids, agent_id=AGENT_IDS["reviewer"])
    meko.call("conversation_add_message", conversation_id=request.conversation_id, agent_id=CREW_AGENT,
              input="[promotion] A person promoted this incident's lesson to collective memory.",
              output=str(result)[:500], metadata={"step": "promotion", "memory_ids": ids})
    summary = load_summary(request.conversation_id, fresh=True)
    if not FAKE:  # Meko writes the message in the background; show the change straight away
        for step in summary["steps"]:
            if step["step"] == "outcome":
                step["promoted"] = True
    return {"promoted": ids, "result": result}


SETTLE_S = 0.0 if FAKE else 10.0  # Meko made turns readable about 5 s after the write in testing


def _seconds_since(stamp) -> float | None:
    """Age of a Meko timestamp such as '2026-12-14 16:59:46.512000+00:00', or None if there is none."""
    from datetime import datetime, timezone

    if not stamp:
        return None
    try:
        when = datetime.fromisoformat(str(stamp).replace("Z", "+00:00").replace(" ", "T", 1))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (datetime.now(timezone.utc) - when).total_seconds())


@app.get("/api/runs/{run_id}")
def run_status(run_id: str):
    run = _state["runs"].get(run_id)
    if run is None:
        raise HTTPException(404, "unknown run")
    return run


@app.get("/api/bench")
def bench():
    """The measured results: the repeated benchmark, the large-knowledge-base run and the earlier single run."""
    import json

    path = config.RESULTS / "bench.json"
    if not path.exists():
        raise HTTPException(404, "no benchmark results yet; run python -m blackbox.bench")
    data = json.loads(path.read_text(encoding="utf-8"))
    large = config.RESULTS / "bench-large.json"
    if large.exists():
        data["large"] = json.loads(large.read_text(encoding="utf-8"))
    history = []
    for old in sorted((config.RESULTS / "history").glob("*.json")) if (config.RESULTS / "history").exists() else []:
        past = json.loads(old.read_text(encoding="utf-8"))
        history.append({"file": old.name, "generated_at": past.get("generated_at"), "incidents": past.get("incidents"),
                        "arms": {m: {k: a.get(k) for k in ("runs", "tokens_per_incident", "quality", "all_four_right", "median_wall_s", "mean_wall_s")}
                                 for m, a in past.get("arms", {}).items()}, "reduction": past.get("reduction")})
    data["history"] = history
    return data


@app.get("/api/context-health")
def context_health():
    meko, _ = backends()
    status = meko.call("selflearning_status", conversation_id=_anchor())
    todos = [{k: t.get(k) for k in ("id", "state", "title", "why", "searches", "points")} |
             {"examples": [e.get("label") for e in t.get("examples") or []]} for t in status.get("todos") or []]
    return {"quality": status.get("quality"), "window": status.get("window"), "todos": todos}


DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        target = (DIST / path).resolve()
        inside = target.is_relative_to(DIST.resolve())  # never serve files outside the built UI
        return FileResponse(target if path and inside and target.is_file() else DIST / "index.html")
