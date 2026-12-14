import json

from fastapi.testclient import TestClient

from blackbox import bench, trace, world
from blackbox.crew import Crew


def test_explanation_and_report_come_from_the_trace(meko, llm, incident):
    result = Crew(llm, meko, "meko").run(incident)
    summary = trace.finalise(meko, incident, result.conversation_id, "dp")
    titles = [p["title"] for p in summary["explanation"]]
    assert titles[0] == "What happened" and titles[-1] == "Outcome"
    assert any("sent to a human" in t for t in titles)
    report = summary["report"]["markdown"]
    for needle in ("# Audit report: INC-204", "POL-", "get_change_calendar", "| K1 |", result.conversation_id, "Memory written"):
        assert needle in report
    # the report is stored in Meko and linked from the conversation
    stored = meko.call("artifact_get", content_hash=summary["report"]["content_hash"], conversation_id=result.conversation_id)
    assert stored["filename"].startswith("audit-INC-204")
    assert meko.conversations[result.conversation_id]["metadata"]["report_hash"] == summary["report"]["content_hash"]


def test_metadata_parser_accepts_the_shapes_meko_returns():
    assert trace._as_dict({"a": 1}) == {"a": 1}
    assert trace._as_dict('{"a": 1}') == {"a": 1}
    assert trace._as_dict("{'a': 1}") == {"a": 1}
    assert trace._as_dict("not a dict") == {} and trace._as_dict(None) == {}


def test_duplicate_step_messages_are_ignored():
    def message(step, at):
        return {"message_id": step + at, "created_at": at, "input": f"[{step}] x", "metadata": json.dumps({"step": step, "decision": {"n": at}})}
    conversation = {"messages": [message("fixer", "2"), message("triage", "1"), message("triage", "3"), {"metadata": "{}", "input": "noise"}]}
    steps = trace.steps_from_conversation(conversation)
    assert [(s["step"], s["decision"]["n"]) for s in steps] == [("triage", "1"), ("fixer", "2")]


def test_scoring():
    truth = world.get_incident("INC-204")["truth"]
    assert bench.score(dict(truth), truth)["score"] == 1.0
    wrong = dict(truth, verdict="approve", severity="SEV3")
    scored = bench.score(wrong, truth)
    assert scored["score"] == 0.5 and scored["checks"] == {"severity": False, "root_cause": True, "action": True, "verdict": False}
    assert bench.score({}, truth)["score"] == 0.0


def test_benchmark_arms_run_and_aggregate(meko, llm):
    incidents = world.load_incidents()[:3]
    rows = bench.run_interleaved(["meko", "stuffed", "none"], incidents, llm, meko, log=lambda *_: None)
    assert [r["mode"] for r in rows[:3]] == ["meko", "stuffed", "none"] and len(rows) == 9
    arms = {m: bench.aggregate([r for r in rows if r["mode"] == m]) for m in ("meko", "stuffed", "none")}
    assert all(a["runs"] == 3 and a["errors"] == 0 and a["quality"] == 1.0 for a in arms.values())  # scripted model is always right
    assert arms["stuffed"]["total_tokens"] > arms["meko"]["total_tokens"] > arms["none"]["total_tokens"]
    assert "With Meko" in bench.markdown_table({"arms": arms})


def test_a_failing_arm_is_recorded_not_raised(meko):
    class Broken:
        def complete_json(self, system, user):
            raise RuntimeError("model down")
    rows = bench.run_arm("none", world.load_incidents()[:1], Broken(), log=lambda *_: None)
    assert rows[0]["error"].startswith("RuntimeError") and rows[0]["score"] == 0.0
    assert bench.aggregate(rows)["errors"] == 1


def _wait(client, run_id):
    import time
    for _ in range(200):
        run = client.get(f"/api/runs/{run_id}").json()
        if run["state"] != "running":
            return run
        time.sleep(0.05)
    raise AssertionError("run did not finish")


def test_api_run_crash_resume_and_report():
    from blackbox import server
    server._state.update({"meko": None, "llm": None, "cache": {}, "runs": {}, "anchor": None})
    client = TestClient(server.app)
    assert client.get("/api/meta").json()["fake"] is True
    assert len(client.get("/api/scenarios").json()["scenarios"]) >= 10

    run = _wait(client, client.post("/api/run", json={"incident_id": "INC-203", "fail_at": "fixer"}).json()["run_id"])
    assert run["state"] == "done" and run["status"] == "failed"
    cid = run["conversation_id"]
    detail = client.get(f"/api/incidents/{cid}").json()
    assert detail["status"] == "interrupted" and detail["next_step"] == "fixer"

    started = client.post("/api/resume", json={"conversation_id": cid}).json()
    assert started["steps_reused"] == ["triage"]
    assert _wait(client, started["run_id"])["status"] == "approved"
    detail = client.get(f"/api/incidents/{cid}?fresh=true").json()
    assert detail["status"] == "approved" and detail["decisions"]["action"] == "failover_replica" and detail["report_hash"]
    assert client.post("/api/resume", json={"conversation_id": cid}).status_code == 409

    # a person promotes the lesson to collective memory; it leaves private memory, once
    lesson_id = detail["steps"][-1]["memory_writes"][0]["id"]
    assert client.post("/api/promote", json={"conversation_id": cid}).json()["promoted"] == [lesson_id]
    meko = server._state["meko"]
    assert lesson_id not in {m["id"] for m in meko.memories} and lesson_id in {c["id"] for c in meko.chunks}
    assert client.get(f"/api/incidents/{cid}?fresh=true").json()["steps"][-1]["promoted"] is True
    assert client.post("/api/promote", json={"conversation_id": cid}).status_code == 409

    listing = client.get("/api/incidents").json()["incidents"]
    assert [i["conversation_id"] for i in listing] == [cid]
    assert "# Audit report: INC-203" in client.get(f"/api/incidents/{cid}/report").text
    assert client.post("/api/run", json={"incident_id": "nope"}).status_code == 404
    assert client.post("/api/run", json={"incident_id": "INC-203", "fail_at": "triage"}).status_code == 400


def test_raw_conversation_hits_in_old_traces_are_made_readable():
    raw = json.dumps({"content": "[triage] Sign-in is failing.\n\n{\"severity\": \"SEV1\"}", "distance": 0.18, "rerank_score": 0.9977})[:260]
    meta = {"step": "triage", "retrievals": [{"ref": "C1", "source": "conversation", "score": 0, "excerpt": raw, "used": False},
                                             {"ref": "K1", "source": "knowledge", "score": 0.5, "excerpt": "plain", "used": True}]}
    steps = trace.steps_from_conversation({"messages": [{"message_id": "m", "created_at": "1", "input": "[triage] x", "metadata": json.dumps(meta)}]})
    c1, k1 = steps[0]["retrievals"]
    assert c1["excerpt"].startswith("[triage] Sign-in is failing.") and c1["score"] == 0.998
    assert k1["excerpt"] == "plain" and k1["score"] == 0.5
