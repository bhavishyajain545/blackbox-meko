import json

import pytest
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


def test_benchmark_repetitions_aggregate_with_spread(llm):
    from blackbox.fake_meko import seeded
    incidents = [i for i in world.load_incidents() if not i.get("demo_only")][:3]
    rows = []
    for rep in (1, 2):  # each repetition gets its own fresh store, as the real benchmark does
        for row in bench.run_interleaved(["meko", "stuffed", "none"], incidents, llm, seeded(), log=lambda *_: None):
            rows.append({**row, "rep": rep})
    assert [r["mode"] for r in rows[:3]] == ["meko", "stuffed", "none"] and len(rows) == 18
    summary = bench.summarise(rows, ["meko", "stuffed", "none"], 2, incidents=3)
    arms = summary["arms"]
    assert all(a["runs"] == 6 and a["errors"] == 0 and a["quality"] == 1.0 for a in arms.values())  # scripted model is always right
    assert arms["stuffed"]["total_tokens"] > arms["meko"]["total_tokens"] > arms["none"]["total_tokens"]
    assert len(summary["per_rep"]["meko"]) == 2 and summary["per_rep"]["meko"][0]["runs"] == 3
    tokens = summary["spread"]["stuffed"]["tokens_per_incident"]
    assert tokens["min"] <= tokens["mean"] <= tokens["max"] and len(tokens["values"]) == 2
    assert summary["reduction"]["factor_by_rep"]["mean"] > 1 and summary["reduction"]["cost_factor"] > 1
    assert "With Meko" in summary["table_markdown"] and "±" in summary["table_markdown"]


def test_a_meko_arm_where_every_run_failed_still_summarises(llm):
    class Down:
        datapack_id = "down"
        def call(self, tool, **args):
            from blackbox.meko import MekoError
            raise MekoError(tool, "transport: connection refused")
    incidents = [i for i in world.load_incidents() if not i.get("demo_only")][:2]
    rows = [{**r, "rep": 1} for r in bench.run_interleaved(["meko", "stuffed"], incidents, llm, Down(), log=lambda *_: None)]
    summary = bench.summarise(rows, ["meko", "stuffed"], 1, incidents=2)  # no ZeroDivisionError
    assert summary["arms"]["meko"]["errors"] == 2 and summary["reduction"]["total_tokens_factor"] is None


def test_merging_keeps_the_repetitions_of_each_input_apart(tmp_path, llm):
    from blackbox.fake_meko import seeded
    incidents = [i for i in world.load_incidents() if not i.get("demo_only")][:2]
    two = [{**r, "rep": rep} for rep in (1, 2) for r in bench.run_interleaved(["meko", "stuffed"], incidents, llm, seeded(), log=lambda *_: None)]
    first = tmp_path / "two.json"
    first.write_text(json.dumps(bench.summarise(two, ["meko", "stuffed"], 2, incidents=2, model="m", datapack_ids=["a", "b"])))
    one = tmp_path / "one.json"
    one.write_text(json.dumps([{**r, "rep": 1, "datapack_id": "c"} for r in bench.run_interleaved(["meko", "stuffed"], incidents, llm, seeded(), log=lambda *_: None)]))
    merged = bench.merge([str(first), str(one)], tmp_path / "out.json")
    assert merged["reps"] == 3 and [a["runs"] for a in merged["per_rep"]["meko"]] == [2, 2, 2]
    assert merged["datapack_ids"] == ["a", "b", "c"]
    other = tmp_path / "other.json"
    other.write_text(json.dumps({**json.loads(first.read_text()), "model": "another-model"}))
    with pytest.raises(SystemExit):
        bench.merge([str(first), str(other)], tmp_path / "out.json")


def test_spread_of_a_single_repetition_has_no_deviation():
    assert bench.spread([3.0]) == {"mean": 3.0, "sd": 0.0, "min": 3.0, "max": 3.0, "values": [3.0]}
    s = bench.spread([1.0, 2.0, 3.0])
    assert s["mean"] == 2.0 and s["sd"] == 1.0 and (s["min"], s["max"]) == (1.0, 3.0)


def test_large_scenario_only_changes_the_stuffed_corpus(llm, meko):
    from blackbox import haystack
    extra = haystack.distractor_files()
    assert len(haystack.distractor_runbooks()) == 108 and len(extra) == 12
    assert not any(name in world.runbook_files() for name in extra)
    incident = world.get_incident("INC-201")
    small = bench.run_interleaved(["stuffed", "none"], [incident], llm, None, log=lambda *_: None)
    large = bench.run_interleaved(["stuffed", "none"], [incident], llm, None, log=lambda *_: None, extra_docs=extra)
    assert large[0]["tokens"]["input"] > 5 * small[0]["tokens"]["input"]      # stuffed grows with the knowledge base
    assert large[1]["tokens"]["input"] == small[1]["tokens"]["input"]          # no-context does not
    # no distractor is about a service the crew works on
    services = set(world.SERVICES)
    assert not any(f"({service})" in title for title, _ in haystack.distractor_runbooks() for service in services)


def test_demo_only_incidents_stay_out_of_the_benchmark():
    demo = [i["id"] for i in world.load_incidents() if i.get("demo_only")]
    assert demo == ["INC-213", "INC-214"]
    assert len([i for i in world.load_incidents() if not i.get("demo_only")]) == 12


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
    assert lesson_id not in {m["id"] for m in meko.memories}
    assert lesson_id in {(c.get("metadata_filters") or {}).get("memory_id") for c in meko.chunks}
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


def test_meko_failure_becomes_a_clear_502_not_a_bare_500():
    from blackbox import server
    from blackbox.meko import MekoError

    class Down:
        datapack_id = "x"
        def call(self, tool, **_):
            raise MekoError(tool, "transport: connection refused")
    server._state.update({"meko": Down(), "llm": object(), "cache": {}, "runs": {}, "anchor": None, "busy": None})
    client = TestClient(server.app)
    answer = client.get("/api/incidents")
    assert answer.status_code == 502 and "Meko could not be reached" in answer.json()["detail"]
    assert "connection refused" in answer.json()["detail"]
    server._state.update({"meko": None, "llm": None})


def test_requests_for_another_host_name_are_refused():
    from blackbox import server
    server._state.update({"meko": None, "llm": None, "cache": {}, "runs": {}, "anchor": None, "busy": None})
    client = TestClient(server.app)
    assert client.get("/api/scenarios", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/api/scenarios").status_code == 200


def test_only_one_crew_run_at_a_time():
    from blackbox import server
    server._state.update({"meko": None, "llm": None, "cache": {}, "runs": {}, "anchor": None, "busy": "someone"})
    client = TestClient(server.app)
    assert client.post("/api/run", json={"incident_id": "INC-201"}).status_code == 409
    server._state["busy"] = None
    run = _wait(client, client.post("/api/run", json={"incident_id": "INC-201"}).json()["run_id"])
    assert run["state"] == "done" and server._state["busy"] is None
