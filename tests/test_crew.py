import json

import pytest

from blackbox import trace, world
from blackbox.crew import AGENT_IDS, CREW_AGENT, Crew, normalise_context
from blackbox.llm import ScriptedLLM, parse_json
from blackbox.meko import MekoError
from blackbox.server import scripted_answer


def test_full_run_writes_a_complete_trace_to_meko(meko, llm, incident):
    result = Crew(llm, meko, "meko").run(incident)
    assert result.status == "escalated"  # freeze + tier 1 rollback
    assert [s["step"] for s in result.steps] == ["triage", "fixer", "reviewer", "outcome"]

    # everything below is read back from the store, not from the run object
    _, steps = trace.fetch_steps(meko, result.conversation_id)
    assert [s["step"] for s in steps] == ["triage", "fixer", "reviewer", "outcome"]
    assert steps[0]["decision"]["root_cause"] == "bad_deploy"
    assert steps[0]["retrievals"], "triage must record what it retrieved"
    assert any(r["used"] for r in steps[0]["retrievals"])
    assert steps[0]["tools"][0]["name"] == "get_metrics"
    assert steps[0]["reasoning"]
    assert steps[2]["decision"]["verdict"] == "escalate"
    # one token record per model call, tied to the message it belongs to
    assert len(meko.token_usage) == 3
    assert {u["message_id"] for u in meko.token_usage} == {s["message_id"] for s in steps[:3]}


def test_lesson_is_written_by_the_reviewer_and_found_by_triage_next_time(meko, llm):
    first = world.get_incident("INC-201")
    Crew(llm, meko, "meko").run(first)
    lessons = [m for m in meko.memories if m["metadata"].get("kind") == "crew_lesson"]
    assert len(lessons) == 1 and lessons[0]["agent_id"] == AGENT_IDS["reviewer"]
    assert "INC-201" in lessons[0]["memory"] and "raise_redis_pool" in lessons[0]["memory"]

    again = world.get_incident("INC-208")  # same failure mode, later
    result = Crew(llm, meko, "meko").run(again)
    seen = [r for r in result.steps[0]["retrievals"] if r["source"] == "memory"]
    assert any(r["author"] == AGENT_IDS["reviewer"] and "INC-201" in r["excerpt"] for r in seen)


def test_approved_but_wrong_fix_is_escalated_and_remembered(meko):
    def wrong(role, system, user):
        answer = scripted_answer(role, system, user)
        if role == "fixer":
            answer["action"] = "restart_service"
        if role == "reviewer":
            answer["verdict"] = "approve"
        return answer

    result = Crew(ScriptedLLM(wrong), meko, "meko").run(world.get_incident("INC-201"))
    assert result.status == "escalated"
    assert "did NOT fix" in meko.memories[-1]["memory"]


def test_action_outside_the_catalogue_is_never_applied(meko):
    def invented(role, system, user):
        answer = scripted_answer(role, system, user)
        if role == "fixer":
            answer["action"] = "delete_database"
        if role == "reviewer":
            answer["verdict"] = "approve"
        return answer

    result = Crew(ScriptedLLM(invented), meko, "meko").run(world.get_incident("INC-201"))
    assert result.status == "escalated"
    assert not result.steps[-1]["tools"], "nothing may be applied"


def test_crash_then_resume_from_the_trace_does_not_repeat_finished_steps(meko, llm, incident):
    crashed = Crew(llm, meko, "meko").run(incident, fail_at="reviewer")
    assert crashed.status == "failed"
    calls_before = len(llm.calls)
    assert calls_before == 2

    _, prior = trace.fetch_steps(meko, crashed.conversation_id)
    assert trace.status_of(prior) == "interrupted" and trace.next_step(prior) == "reviewer"

    resumed = Crew(llm, meko, "meko").resume(incident, crashed.conversation_id, prior)
    assert resumed.status == "escalated"
    assert [c["role"] for c in llm.calls[calls_before:]] == ["reviewer"]
    # the reviewer was handed the earlier agents' decisions, rebuilt from the trace
    assert "rollback_deploy" in llm.calls[-1]["user"] and "bad_deploy" in llm.calls[-1]["user"]

    _, steps = trace.fetch_steps(meko, crashed.conversation_id)
    assert [s["step"] for s in steps] == ["triage", "fixer", "reviewer", "outcome"]
    assert [bool(s["resumed"]) for s in steps] == [False, False, True, True]


def test_modes_differ_only_in_context(llm, meko, incident):
    for mode in ("stuffed", "none"):
        result = Crew(llm, None, mode).run(incident)
        assert result.conversation_id is None and len(result.steps) == 4
    by_role = {}
    for call in llm.calls:
        by_role.setdefault(call["role"], []).append(call)
    stuffed, bare = by_role["triage"]
    assert stuffed["system"] == bare["system"]
    assert "Runbook: Search index corruption" in stuffed["user"] and "POL-2" in stuffed["user"]
    assert "Runbook" not in bare["user"]
    assert len(stuffed["user"]) > 10 * len(bare["user"])


def test_stuffed_mode_accumulates_lessons_like_memory_does(llm):
    crew = Crew(llm, None, "stuffed")
    before = len(crew.history_notes)
    crew.run(world.get_incident("INC-201"))
    assert len(crew.history_notes) == before + 1 and "INC-201" in crew.history_notes[-1]


def test_meko_mode_requires_a_client(llm):
    with pytest.raises(ValueError):
        Crew(llm, None, "meko")


def test_normalise_context_caps_and_orders():
    found = {"results": {"knowledge_base": [{"id": str(i), "chunk_text": f"Section: Doc {i}\n\nbody", "rerank_score": i / 10} for i in range(9)],
                         "memory": [{"id": "m", "memory": "note", "score": 0.4, "agent_id": "a", "metadata": {"kind": "x"}}],
                         "conversation": {"hits": []}}, "match_quality": "high"}
    items, info = normalise_context(found)
    assert [i["ref"] for i in items] == ["K1", "K2", "K3", "K4", "K5", "M1"]
    assert items[0]["score"] == 0.8 and items[0]["title"] == "Doc 8"
    assert info["match_quality"] == "high"
    assert normalise_context({})[0] == []


def test_fake_enforces_the_real_contract(meko):
    cid = meko.call("conversation_create", agent_id=CREW_AGENT, title="t")["id"]
    with pytest.raises(MekoError):  # another agent may not write into the conversation
        meko.call("conversation_add_message", conversation_id=cid, agent_id="someone_else", input="a", output="b")
    with pytest.raises(MekoError):  # plan must be a list
        meko.call("conversation_add_message", conversation_id=cid, agent_id=CREW_AGENT, input="a", output="b", plan="one two")


def test_parse_json_tolerates_fences_and_rejects_non_objects():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('noise {"a": {"b": 2}} tail') == {"a": {"b": 2}}
    with pytest.raises(ValueError):
        parse_json("[1, 2]")
    with pytest.raises(ValueError):
        parse_json("")


def test_crash_between_apply_and_record_resumes_with_the_same_idempotency_key(meko, llm):
    incident = world.get_incident("INC-203")  # approved: failover_replica
    crashed = Crew(llm, meko, "meko").run(incident, fail_at="record")
    assert crashed.status == "failed" and [s["step"] for s in crashed.steps] == ["triage", "fixer", "reviewer"]

    conversation, prior = trace.fetch_steps(meko, crashed.conversation_id)
    intent = trace.pending_intent(conversation)
    assert intent and intent["action"] == "failover_replica" and intent["idempotency_key"].endswith(":failover_replica")
    assert "recognises the repeat instead of acting twice" in trace.explain(incident, prior, intent)[-1]["text"]

    calls = len(llm.calls)
    resumed = Crew(llm, meko, "meko").resume(incident, crashed.conversation_id, prior, intent)
    assert resumed.status == "approved" and len(llm.calls) == calls  # no model call is repeated
    applied = resumed.steps[-1]["tools"][0]["result"]
    assert applied["idempotency_key"] == intent["idempotency_key"] and applied["resumed_with_same_key"] is True
    conversation, steps = trace.fetch_steps(meko, crashed.conversation_id)
    intents = [m for m in conversation["messages"] if m["metadata"].get("step") == "intent"]
    assert len(intents) == 1, "the intent is written once, not again on resume"
    assert trace.pending_intent(conversation) is None and [s["step"] for s in steps][-1] == "outcome"


def test_meko_outage_mid_run_leaves_a_resumable_trace(meko, llm, incident):
    real_call = meko.call
    state = {"down": False}

    def flaky(tool, **args):
        if state["down"] and tool == "context_search":
            raise MekoError(tool, "transport: connection reset")
        return real_call(tool, **args)

    meko.call = flaky
    crew = Crew(llm, meko, "meko", on_step=lambda s: state.update(down=s["step"] == "triage"))
    result = crew.run(incident)
    assert result.status == "failed" and "connection reset" in result.error
    assert [s["step"] for s in result.steps] == ["triage"]

    state["down"] = False
    _, prior = trace.fetch_steps(meko, result.conversation_id)
    resumed = Crew(llm, meko, "meko").resume(incident, result.conversation_id, prior)
    assert resumed.status == "escalated" and [s["step"] for s in resumed.steps] == ["triage", "fixer", "reviewer", "outcome"]


def test_a_failed_outcome_write_is_resumed_without_writing_the_lesson_twice(meko, llm):
    incident = world.get_incident("INC-203")
    real_call = meko.call
    state = {"fail": True}

    def flaky(tool, **args):  # the lesson is stored, then Meko stops answering before the outcome turn is written
        if state["fail"] and tool == "conversation_add_message" and (args.get("metadata") or {}).get("step") == "outcome":
            raise MekoError(tool, "transport: read timeout")
        return real_call(tool, **args)

    meko.call = flaky
    result = Crew(llm, meko, "meko").run(incident)
    assert result.status == "failed" and "read timeout" in result.error
    assert [s["step"] for s in result.steps] == ["triage", "fixer", "reviewer"], "a step whose turn was not stored is not done"
    lessons = [m for m in meko.memories if m["run_id"] == result.conversation_id]
    assert len(lessons) == 1

    state["fail"] = False
    conversation, prior = trace.fetch_steps(meko, result.conversation_id)
    resumed = Crew(llm, meko, "meko").resume(incident, result.conversation_id, prior, trace.pending_intent(conversation))
    assert resumed.status == "approved"
    assert len([m for m in meko.memories if m["run_id"] == result.conversation_id]) == 1, "the stored lesson is reused, not written again"
    assert resumed.steps[-1]["memory_writes"][0]["id"] == lessons[0]["id"]


def test_a_failed_collective_search_does_not_stop_the_agent(meko, llm):
    first = Crew(llm, meko, "meko").run(world.get_incident("INC-210"))
    meko.call("memory_promote", conversation_id=first.conversation_id, memory_ids=[first.steps[-1]["memory_writes"][0]["id"]])
    real_call = meko.call
    meko.call = lambda tool, **args: (_ for _ in ()).throw(MekoError(tool, "RATE_LIMITED")) if tool == "knowledgebase_search" else real_call(tool, **args)
    result = Crew(llm, meko, "meko").run(world.get_incident("INC-213"))
    assert result.status == "approved" and not any(r["source"] == "collective" for s in result.steps for r in s["retrievals"])


def test_losing_a_token_usage_row_does_not_lose_the_run(meko, llm, incident):
    real_call = meko.call
    meko.call = lambda tool, **args: (_ for _ in ()).throw(MekoError(tool, "quota")) if tool == "track_token_usage" else real_call(tool, **args)
    result = Crew(llm, meko, "meko").run(incident)
    assert result.status == "escalated" and "quota" in result.steps[0]["token_tracking_error"]


def test_a_promoted_lesson_reaches_the_reviewer_as_collective_memory(meko, llm):
    first = world.get_incident("INC-210")
    done = Crew(llm, meko, "meko").run(first)
    lesson = done.steps[-1]["memory_writes"][0]
    again = world.get_incident("INC-213")  # the same failure a week later

    before = Crew(llm, meko, "meko").run(again)
    assert not any(r["source"] == "collective" for s in before.steps for r in s["retrievals"])
    assert "knowledgebase_search" not in {c["tool"] for c in meko.log}, "no extra search while nothing is promoted"

    meko.call("memory_promote", conversation_id=done.conversation_id, memory_ids=[lesson["id"]], agent_id="blackbox_reviewer")
    after = Crew(llm, meko, "meko").run(again)
    shared = [r for r in after.steps[2]["retrievals"] if r["source"] == "collective"]
    assert shared and shared[0]["ref"] == "P1" and shared[0]["author"] == "blackbox_reviewer" and shared[0]["id"] == lesson["id"]
    assert "INC-210" in shared[0]["excerpt"]
    assert "collective memory: a lesson a person approved" in llm.calls[-1]["user"]
    assert shared[0]["used"] is True
