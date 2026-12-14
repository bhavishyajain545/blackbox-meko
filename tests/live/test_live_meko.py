"""Browser test of the built UI against the REAL Meko datapack. It only reads.

The other tests use an in-memory stand-in. This one checks the claim the project rests on:
that everything on screen is rebuilt from what Meko returns, and nothing else.

Needs MEKO_API_KEY and MEKO_DATAPACK_ID in .env, pointing at a datapack that already holds
incident traces (for example after `python -m blackbox.bench`), and a built UI (web/dist).
It starts no run, resume or promotion, and it checks at the end that the datapack's
counters did not move. It is skipped unless asked for, so it never runs in CI by accident:

    BLACKBOX_LIVE=1 python -m pytest tests/live -q
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = [
    pytest.mark.skipif(os.environ.get("BLACKBOX_LIVE") != "1", reason="set BLACKBOX_LIVE=1 to run against real Meko"),
    pytest.mark.skipif(not (ROOT / "web" / "dist" / "index.html").exists(), reason="web/dist is not built"),
]


def start_server():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k != "BLACKBOX_FAKE"}  # the real thing, not the stand-in
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "blackbox.server:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env=env)
    url = f"http://127.0.0.1:{port}"
    for _ in range(150):
        try:
            if httpx.get(url + "/api/scenarios", timeout=2).status_code == 200:
                return process, url
        except httpx.HTTPError:
            time.sleep(0.2)
    process.terminate()
    raise RuntimeError("server did not start")


@pytest.fixture(scope="module")
def meko():
    from blackbox.meko import MekoClient

    return MekoClient()


@pytest.fixture(scope="module")
def stored(meko):
    """What Meko itself holds, read directly over MCP, independently of the app."""
    from blackbox import trace
    from blackbox.crew import CREW_AGENT

    listed = meko.call("conversation_list", agent_id=CREW_AGENT, limit=100)["conversations"]
    out = {}
    for row in listed:
        conversation = meko.call("conversation_get", conversation_id=row["id"], agent_id=CREW_AGENT, include_messages=True, limit=50)
        if not str(conversation.get("title", "")).startswith("INC-"):
            continue  # discarded or housekeeping conversations are not decisions
        out[row["id"]] = {"title": conversation["title"], "steps": trace.steps_from_conversation(conversation), "raw": conversation}
    assert out, "the datapack holds no incident traces; run the benchmark or an incident first"
    return out


@pytest.fixture(scope="module")
def counters(meko, stored):
    anchor = next(iter(stored))
    before = meko.call("datapack_describe", conversation_id=anchor, include_status=False)
    yield
    after = meko.call("datapack_describe", conversation_id=anchor, include_status=False)
    for key in ("memory_count", "collective_memory_count", "knowledge_base_file_count", "knowledge_chunk_count"):
        assert after.get(key) == before.get(key), f"the test changed {key} in the datapack"


@pytest.fixture(scope="module")
def server(counters):
    process, url = start_server()
    yield url
    process.terminate()
    process.wait(timeout=10)


@pytest.fixture(scope="module")
def page(server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.goto(server)
        page.get_by_test_id("incident-row").first.wait_for(timeout=120_000)
        yield page
        browser.close()


def test_the_page_says_it_is_live_and_lists_what_meko_holds(page, stored):
    assert "Live on Meko" in page.get_by_test_id("meta").inner_text()
    rows = page.get_by_test_id("incident-row")
    assert rows.count() == len(stored)
    shown = sorted(rows.nth(i).inner_text().split("\n")[0] for i in range(rows.count()))
    assert shown == sorted(item["title"].split(" ")[0] for item in stored.values())


def test_a_decision_on_screen_matches_the_turns_stored_in_meko(page, server, stored):
    from blackbox import trace

    cid, item = next((c, i) for c, i in stored.items() if trace.status_of(i["steps"]) in ("approved", "escalated"))
    incident_id = item["title"].split(" ")[0]
    # open exactly this conversation (an incident can have more than one run)
    listing = httpx.get(server + "/api/incidents", timeout=120).json()["incidents"]
    position = [row["conversation_id"] for row in listing].index(cid)
    page.get_by_test_id("incident-row").nth(position).click()
    detail = page.get_by_test_id("detail")
    detail.get_by_test_id("step-outcome").wait_for(timeout=60_000)
    assert incident_id in detail.inner_text()

    for step in item["steps"]:
        card = detail.get_by_test_id(f"step-{step['step']}")
        text = card.inner_text()
        # the Meko message id on the card is the id Meko returned for that turn
        assert step["message_id"][:10] in text
        # every item the agent retrieved is on the card, with the same used / set-aside split
        rows = card.get_by_test_id("retrieval")
        assert rows.count() == len(step["retrievals"])
        assert card.locator('[data-testid=retrieval][data-used=true]').count() == sum(1 for r in step["retrievals"] if r.get("used"))
        if step["step"] != "outcome":
            assert step["reasoning"][:60] in text  # the agent's own words, as stored
    decisions = {k: v for s in item["steps"] for k, v in s["decision"].items()}
    assert decisions["action"].replace("_", " ") in detail.inner_text()
    assert page.errors == []


def test_the_audit_report_is_built_from_the_same_trace(page, stored):
    page.get_by_test_id("tab-report").click()
    report = page.get_by_test_id("report")
    report.get_by_role("heading", name="Audit report").wait_for(timeout=60_000)
    text = report.inner_text()
    assert "Trace source: Meko conversation" in text and "Evidence by step" in text
    page.get_by_test_id("tab-timeline").click()


def test_a_second_server_process_with_no_history_shows_the_same_decisions(server, stored):
    """Nothing is kept locally: a brand new process answers the same from Meko alone."""
    first = httpx.get(server + "/api/incidents", timeout=120).json()["incidents"]
    process, url = start_server()
    try:
        second = httpx.get(url + "/api/incidents", timeout=120).json()["incidents"]
    finally:
        process.terminate()
        process.wait(timeout=10)
    key = lambda rows: sorted((r["conversation_id"], r["status"], r["tokens"], r["steps_done"]) for r in rows)
    assert key(first) == key(second) and len(first) == len(stored)
    assert not [p for p in ROOT.rglob("*") if p.suffix in (".db", ".sqlite", ".sqlite3") and "node_modules" not in p.parts]
