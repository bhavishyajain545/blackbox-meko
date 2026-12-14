"""Browser test of the real UI against the API, using the offline stand-in
for Meko and the scripted model (no accounts needed).

    python -m pytest tests/e2e -q        (needs: cd web && npm run build)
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
pytestmark = pytest.mark.skipif(not (ROOT / "web" / "dist" / "index.html").exists(), reason="web/dist is not built")


@pytest.fixture(scope="module")
def base_url():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "BLACKBOX_FAKE": "1"}
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "blackbox.server:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env=env)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                if httpx.get(url + "/api/meta", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.2)
        else:
            raise RuntimeError("server did not start")
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture(scope="module")
def page(base_url):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base_url)
        page.errors = errors
        yield page
        browser.close()


def run(page, incident, crash=""):
    page.get_by_label("Incident to run").select_option(incident)
    page.get_by_label("Simulate a crash").select_option(crash)
    page.get_by_test_id("run").click()
    page.get_by_test_id("busy").wait_for(state="detached", timeout=30_000)


def test_run_an_incident_and_read_its_decision(page):
    page.get_by_test_id("run-panel").wait_for()
    assert "Offline stand-in" in page.get_by_test_id("meta").inner_text()
    run(page, "INC-204")
    detail = page.get_by_test_id("detail")
    detail.get_by_test_id("step-outcome").wait_for()
    assert detail.get_by_test_id("status").first.inner_text() == "Sent to a human"
    assert "bad deploy" in detail.get_by_test_id("step-triage").get_by_test_id("headline").inner_text()
    assert "Escalated to a human" in detail.get_by_test_id("step-reviewer").get_by_test_id("headline").inner_text()
    assert detail.get_by_test_id("step-triage").locator('[data-testid=retrieval][data-used=true]').count() >= 1
    assert "INC-204" in detail.get_by_test_id("memory-write").inner_text()
    assert page.get_by_test_id("incident-row").count() == 1


def test_replay_reveals_steps_one_at_a_time(page):
    page.get_by_test_id("replay").click()
    page.wait_for_function("document.querySelector('[data-testid=cursor]').innerText.startsWith('step 1 of 4')", timeout=5000)
    assert page.get_by_test_id("step-triage").count() == 1 and page.get_by_test_id("step-reviewer").count() == 0
    page.wait_for_function("document.querySelector('[data-testid=cursor]').innerText.startsWith('step 4 of 4')", timeout=15_000)
    page.get_by_test_id("step-outcome").wait_for()


def test_explanation_and_audit_report(page):
    page.get_by_test_id("tab-explain").click()
    text = page.get_by_test_id("explain").inner_text()
    assert "What happened" in text and "Review: sent to a human" in text and "Outcome" in text
    page.get_by_test_id("tab-report").click()
    report = page.get_by_test_id("report")
    report.get_by_role("heading", name="Audit report: INC-204").wait_for()
    assert report.locator("table").count() >= 3
    assert "Stored in Meko as an artifact" in report.inner_text()


def test_crash_then_resume_from_trace(page):
    run(page, "INC-203", "reviewer")
    detail = page.get_by_test_id("detail")
    detail.get_by_test_id("interrupted").wait_for()
    assert detail.get_by_test_id("status").first.inner_text() == "Interrupted"
    assert detail.get_by_test_id("step-fixer").count() == 1 and detail.get_by_test_id("step-reviewer").count() == 0
    page.get_by_test_id("resume").click()
    detail.get_by_test_id("step-outcome").wait_for(timeout=30_000)
    assert detail.get_by_test_id("status").first.inner_text() == "Fixed by the crew"
    assert detail.get_by_test_id("resumed-badge").count() == 2  # reviewer and outcome ran after the resume
    assert page.get_by_test_id("incident-row").count() == 2


def test_benchmark_and_health_pages_render(page):
    page.get_by_test_id("nav-bench").click()
    page.get_by_test_id("bench").or_(page.get_by_text("No benchmark results yet")).first.wait_for()
    page.get_by_test_id("nav-health").click()
    page.get_by_test_id("health").wait_for()
    assert page.errors == []


def test_a_person_promotes_a_lesson(page):
    page.get_by_test_id("nav-incidents").click()
    page.get_by_test_id("promote").click()
    page.get_by_test_id("promoted").wait_for()
    assert page.get_by_test_id("promote").count() == 0


def test_a_promoted_lesson_is_shown_as_collective_memory_on_the_next_run(page):
    run(page, "INC-203")  # the same failure again, after its lesson was promoted
    detail = page.get_by_test_id("detail")
    detail.get_by_test_id("step-outcome").wait_for(timeout=30_000)
    shared = detail.get_by_test_id("step-reviewer").locator('[data-testid=retrieval][data-source=collective]')
    assert shared.count() >= 1
    assert "Collective memory: approved by a person, written by the Reviewer agent" in shared.first.inner_text()


def test_crash_after_the_fix_is_applied_resumes_with_the_same_key(page):
    run(page, "INC-207", "record")
    detail = page.get_by_test_id("detail")
    detail.get_by_test_id("pending-intent").wait_for()
    assert "restart_service" in detail.get_by_test_id("pending-intent").inner_text()
    assert detail.get_by_test_id("step-reviewer").count() == 1 and detail.get_by_test_id("step-outcome").count() == 0
    page.get_by_test_id("resume").click()
    detail.get_by_test_id("step-outcome").wait_for(timeout=30_000)
    assert detail.get_by_test_id("status").first.inner_text() == "Fixed by the crew"
    assert detail.get_by_test_id("resumed-badge").count() == 1  # only the outcome ran after the resume


def test_a_slow_answer_for_another_decision_does_not_replace_the_one_on_screen(page, base_url):
    """Regression: pick decision A, whose answer is slow, then B. A's late answer must not replace B."""
    listing = httpx.get(base_url + "/api/incidents").json()["incidents"]
    slow_id = next(i["conversation_id"] for i in listing if i["incident"]["id"] == "INC-203")
    rows = page.get_by_test_id("incident-row")
    rows.filter(has_text="INC-204").first.click()  # start somewhere else, so picking INC-203 fetches it
    page.get_by_test_id("detail").get_by_text("INC-204").first.wait_for()
    held = []
    page.route(f"**/api/incidents/{slow_id}*", lambda route: held.append(route))
    rows.filter(has_text="INC-203").first.click()
    page.wait_for_timeout(300)
    rows.filter(has_text="INC-204").first.click()
    detail = page.get_by_test_id("detail")
    detail.get_by_text("INC-204").first.wait_for()
    assert len(held) == 1
    held[0].continue_()  # the slow answer arrives only now
    page.wait_for_timeout(1000)
    page.unroute(f"**/api/incidents/{slow_id}*")
    assert "INC-204" in detail.inner_text() and "INC-203" not in detail.inner_text()
