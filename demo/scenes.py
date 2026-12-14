"""The demo video's scenes: what is said and what the browser does meanwhile.

The benchmark sentence is filled in from results/bench.json, so the narration
always states the numbers that were actually measured.
"""

import json
from pathlib import Path

URL = "http://127.0.0.1:8765"
ROOT = Path(__file__).resolve().parent.parent
BENCH = json.loads((ROOT / "results" / "bench.json").read_text(encoding="utf-8"))
LARGE = json.loads((ROOT / "results" / "bench-large.json").read_text(encoding="utf-8"))
MEKO, STUFFED, BARE = (BENCH["arms"][k] for k in ("meko", "stuffed", "none"))
RED = BENCH["reduction"]
CRASH_INCIDENT = "INC-213"   # run live on camera, killed before the reviewer, then resumed
PROMOTED_INCIDENT = "INC-210"  # its lesson was approved for the whole team before recording
LEARNED_INCIDENT = "INC-214"   # a later backlog incident: its fixer used the lesson the reviewer wrote after INC-202


def say_number(n: float) -> str:
    return f"{round(n / 1000, 1)} thousand".replace(".0 ", " ")


def smooth(page, locator, block="start"):
    locator.evaluate("(el, block) => el.scrollIntoView({behavior: 'smooth', block})", block)
    page.wait_for_timeout(900)


def row(page, incident_id):
    return page.get_by_test_id("incident-row").filter(has_text=incident_id).first


def intro(page, need):
    page.wait_for_timeout(int(need * 1000 * 0.5))
    row(page, "INC-204").hover()


def decision(page, need):
    row(page, "INC-204").click()
    page.get_by_test_id("step-outcome").wait_for(timeout=60_000)
    page.wait_for_timeout(2500)
    page.get_by_test_id("replay").click()
    page.wait_for_function("document.querySelector('[data-testid=cursor]').innerText.startsWith('step 1')")
    triage = page.get_by_test_id("step-triage")
    triage.wait_for()
    page.get_by_test_id("playpause").click()  # hold the replay on the triage step while it is described
    page.wait_for_timeout(5000)
    used = triage.locator("[data-testid=retrieval][data-used=true]").first
    smooth(page, used, "center")
    used.click()
    page.wait_for_timeout(6000)


def review(page, need):
    page.get_by_test_id("playpause").click()  # continue the replay
    fixer = page.get_by_test_id("step-fixer")
    fixer.wait_for(timeout=10_000)
    smooth(page, fixer)
    reviewer = page.get_by_test_id("step-reviewer")
    reviewer.wait_for(timeout=10_000)
    page.wait_for_timeout(1500)
    smooth(page, reviewer)
    page.wait_for_timeout(8000)
    outcome = page.get_by_test_id("step-outcome")
    outcome.wait_for(timeout=10_000)
    smooth(page, outcome, "center")


def learned(page, need):
    row(page, LEARNED_INCIDENT).click()
    fixer = page.get_by_test_id("step-fixer")
    fixer.wait_for(timeout=60_000)
    page.wait_for_timeout(1500)
    smooth(page, fixer)
    page.wait_for_timeout(2500)
    by_reviewer = fixer.locator('[data-testid=retrieval][data-used=true]').filter(has_text="Written by the Reviewer agent").first
    smooth(page, by_reviewer, "center")
    page.wait_for_timeout(1000)
    by_reviewer.click()


def collective(page, need):
    row(page, PROMOTED_INCIDENT).click()
    outcome = page.get_by_test_id("step-outcome")
    outcome.wait_for(timeout=60_000)
    page.wait_for_timeout(1200)
    smooth(page, outcome, "center")
    page.wait_for_timeout(1500)
    page.get_by_test_id("promoted").hover()


def explain(page, need):
    row(page, "INC-204").click()
    page.get_by_test_id("step-outcome").wait_for(timeout=60_000)
    page.get_by_test_id("tab-explain").click()
    page.wait_for_timeout(5000)
    items = page.get_by_test_id("explain").locator("li")
    smooth(page, items.nth(3), "center")
    page.wait_for_timeout(4000)


def report(page, need):
    page.get_by_test_id("tab-report").click()
    page.get_by_test_id("report").get_by_role("heading", name="Audit report").wait_for()
    page.wait_for_timeout(4000)
    smooth(page, page.get_by_test_id("report").locator("table").first, "center")
    page.wait_for_timeout(3000)


def crash(page, need):
    page.get_by_test_id("tab-timeline").click()
    page.locator("main").evaluate("el => el.scrollTo({top: 0, behavior: 'smooth'})")
    page.get_by_label("Incident to run").select_option(CRASH_INCIDENT)
    page.wait_for_timeout(1200)
    page.get_by_label("Simulate a crash").select_option("reviewer")
    page.wait_for_timeout(1200)
    page.get_by_test_id("run").click()
    page.get_by_test_id("interrupted").wait_for(timeout=180_000)


def interrupted(page, need):
    box = page.get_by_test_id("interrupted")
    smooth(page, box, "center")
    page.wait_for_timeout(1500)
    box.hover()


def resume(page, need):
    page.wait_for_timeout(1500)
    page.get_by_test_id("resume").click()
    page.get_by_test_id("step-outcome").wait_for(timeout=180_000)


def resumed(page, need):
    # the promoted lesson, wherever the crew retrieved it on this run (the reviewer, as a rule)
    shared = None
    for step in ("reviewer", "fixer", "triage"):
        found = page.get_by_test_id(f"step-{step}").locator("[data-testid=retrieval][data-source=collective]")
        if found.count():
            shared = found.first
            break
    if shared is None:
        raise RuntimeError("no collective-memory item was retrieved on this run; the narration would not match")
    smooth(page, shared, "center")
    page.wait_for_timeout(1500)
    shared.click()
    page.wait_for_timeout(int(need * 1000 * 0.6))
    smooth(page, page.get_by_test_id("step-outcome"), "center")


def bench(page, need):
    page.get_by_test_id("nav-bench").click()
    page.get_by_test_id("bench-table").wait_for()
    page.wait_for_timeout(int(need * 1000 * 0.42))
    smooth(page, page.locator(".recharts-wrapper").first, "center")
    page.wait_for_timeout(int(need * 1000 * 0.18))
    smooth(page, page.get_by_test_id("bench-large"), "start")


def closing(page, need):
    page.get_by_test_id("nav-health").click()
    page.get_by_test_id("health").wait_for(timeout=30_000)
    page.wait_for_timeout(int(need * 1000 * 0.5))
    page.get_by_test_id("nav-incidents").click()


F = RED["factor_by_rep"]
_ratio = MEKO["mean_wall_s"] / STUFFED["mean_wall_s"]
TIME_NOTE = (
    f"One honest note: the Meko runs took {MEKO['mean_wall_s']:.0f} seconds per incident against {STUFFED['mean_wall_s']:.0f}, because of the extra calls."
    if _ratio > 1.1 else
    f"Time per incident was about the same, {MEKO['mean_wall_s']:.0f} seconds against {STUFFED['mean_wall_s']:.0f}, even though every Meko call is counted."
    if _ratio >= 0.9 else
    f"The Meko runs were also faster, {MEKO['mean_wall_s']:.0f} seconds per incident against {STUFFED['mean_wall_s']:.0f}.")

SCENES = [
    {"id": "intro", "act": intro, "narration": (
        "When an A I agent approves, rejects or escalates something on its own, the hard question is: why did it do that? "
        "This is Blackbox. It is an incident response crew of three agents, triage, fixer and reviewer, built on Meko. "
        "Every decision you see in this list is read back from Meko. The app keeps no database of its own.")},
    {"id": "decision", "act": decision, "narration": (
        "Here is one decision. Checkout started failing during a weekend change freeze. I press replay. "
        "The triage agent calls its tools, then asks Meko one question: what does the team already know about this? "
        "A single context search returns runbook sections from the knowledge base and notes from shared memory. "
        "The trace records every item that came back, how relevant it was, which ones the agent used, and which it set aside. "
        "It rates the incident severity two, and names the cause: a bad deploy.")},
    {"id": "review", "act": review, "narration": (
        "The fixer reads that diagnosis and proposes a rollback. Then the reviewer checks the change calendar, "
        "finds the change policy in the knowledge base, and decides the crew may not do this alone. "
        "It escalates to a human under policy rule two. The lesson is written to shared memory in Meko, "
        "and the token count and timing of every step are recorded on the trace.")},
    {"id": "learned", "act": learned, "narration": (
        "Does that memory get used? This is a later incident with the same failure as an earlier one. "
        "Among the items the fixer got back from Meko is a memory written by the reviewer agent after that earlier incident, "
        "and the fixer used it. One agent's lesson became another agent's starting point.")},
    {"id": "collective", "act": collective, "narration": (
        "A lesson written by an agent stays private to this account until a person approves it. "
        "Before recording, I approved this one, from a sign-in outage, for the whole team. "
        "Meko moved it into the datapack's collective memory. We will meet it again in a minute.")},
    {"id": "explain", "act": explain, "narration": (
        "Explain this decision is the same trace, written for someone who has never seen the system. "
        "What happened, what each agent relied on, and why, in plain language. "
        "No model writes this page. Every sentence is assembled from fields stored in Meko.")},
    {"id": "report", "act": report, "narration": (
        "The audit report is generated from the trace as well: decisions, tool calls, each piece of evidence, "
        "and Meko message identifiers. It is stored back in Meko as an artifact.")},
    {"id": "crash", "act": crash, "narration": (
        "Now a failure, live. Sign-in is down again, a week later. "
        "I start the incident with a simulated crash just before the reviewer step.")},
    {"id": "interrupted", "act": interrupted, "narration": (
        "Triage and fixer finished, and their turns are already stored in Meko. "
        "The workflow shows as interrupted, before the reviewer step.")},
    {"id": "resume", "act": resume, "narration": (
        "Resume from trace reads those two turns back from Meko and continues with the reviewer. "
        "Triage and fixer are not run again, and not paid for again.")},
    {"id": "resumed", "act": resumed, "narration": (
        "And here, among what the crew retrieved on this run, is the lesson I approved earlier, "
        "marked as collective memory.")},
    {"id": "bench", "act": bench, "narration": (
        f"Is shared context worth it? I ran the same crew on the same {BENCH['incidents']} incidents three ways, {BENCH['reps']} times each. "
        f"Pasting every runbook and all history into each prompt used {say_number(STUFFED['tokens_per_incident'])} tokens per incident. "
        f"With Meko it used {say_number(MEKO['tokens_per_incident'])}. That is {RED['total_tokens_factor']} times fewer, "
        f"between {F['min']:.1f} and {F['max']:.1f} across the repetitions. "
        f"{STUFFED['all_four_right']} of {STUFFED['runs']} runs were fully right with stuffing, {MEKO['all_four_right']} with Meko, "
        f"and {BARE['all_four_right']} with no context. "
        f"{TIME_NOTE} "
        f"With a knowledge base {round(LARGE['knowledge_base']['approx_tokens'] / BENCH['knowledge_base']['approx_tokens'])} times larger, "
        f"the gap grew to {LARGE['reduction']['total_tokens_factor']:.0f} times, and "
        f"{LARGE['arms']['meko']['all_four_right']} of {LARGE['arms']['meko']['runs']} incidents were fully right with Meko "
        f"against {LARGE['arms']['stuffed']['all_four_right']} with stuffing.")},
    {"id": "closing", "act": closing, "narration": (
        "Finally, Meko's self-learning report shows which of the crew's searches found weak matches, and what to add. "
        "Blackbox uses one M C P endpoint for all of it: conversations, memory, collective memory, the knowledge base, artifacts, token tracking and decision traces. "
        "The code, the tests and the full method are in the repository. Thank you.")},
]
