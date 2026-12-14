"""Build the presentation (docs/Blackbox-ContextCon.pdf) from the measured
results and the screenshots in docs/img.

    python demo/make_deck.py
"""

import base64
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "docs" / "img"
BENCH = json.loads((ROOT / "results" / "bench.json").read_text(encoding="utf-8"))
LARGE = json.loads((ROOT / "results" / "bench-large.json").read_text(encoding="utf-8"))
A, SP = BENCH["arms"], BENCH["spread"]
R = BENCH.get("reduction", {})
F = R.get("factor_by_rep") or {"min": 0, "max": 0}
LA, LR, LKB = LARGE["arms"], LARGE["reduction"], LARGE["knowledge_base"]
_ratio = A["meko"]["mean_wall_s"] / A["stuffed"]["mean_wall_s"]
TIME_VERDICT = "Meko slower" if _ratio > 1.1 else "Meko faster" if _ratio < 0.9 else "about the same"
TIMES = round(LKB["approx_tokens"] / BENCH["knowledge_base"]["approx_tokens"])
TESTS = "46 automated tests, including Playwright runs of the UI against a stand-in and, read-only, against real Meko"
NAMES = {"meko": "With Meko", "stuffed": "Context stuffing", "none": "No context"}


def img(name: str) -> str:
    path = IMG / name
    if not path.exists():
        return ""
    return f'<img src="data:image/png;base64,{base64.b64encode(path.read_bytes()).decode()}">'


def pm(s: dict, digits: int = 0) -> str:
    return f"{s['mean']:,.{digits}f} ± {s['sd']:,.{digits}f}" if len(s["values"]) > 1 else f"{s['mean']:,.{digits}f}"


def rows(data=BENCH) -> str:
    out = ""
    for mode, a in data["arms"].items():
        s = data["spread"][mode]
        out += (f"<tr><td>{NAMES[mode]}</td><td>{a['runs']}</td><td>{pm(s['tokens_per_incident'])}</td><td>{pm(s['mean_wall_s'], 1)} s</td>"
                f"<td>${a['cost_per_incident_usd']:.4f}</td><td>{pm(s['quality'], 3)}</td><td>{a['all_four_right']}/{a['runs']}</td></tr>")
    return out


SLIDES = [
    f"""<div class="title"><div class="kicker">ContextCon: Remember Everything · Theme 7, Best auditability</div>
    <h1>Blackbox</h1><h2>Why did the agent do that?<br>Answered from the Meko trace, in under two minutes.</h2>
    <p class="by">Bhavishya Jain · solo entry · github.com/bhavishyajain545/blackbox-meko</p></div>""",

    """<h3>The problem</h3>
    <div class="cols"><div><p class="big">Agents now approve, reject, route and act on their own.</p>
    <p>Logs say what happened. They do not say what the agent knew, what it ignored, or why it chose.</p>
    <p>In a multi-agent system the account breaks at every handoff, and a crash loses the work in flight.</p></div>
    <div class="card"><p class="label">What an auditor, an engineer and a customer all ask</p>
    <ul><li>What did the agent see?</li><li>What did it already know, and from whom?</li><li>Which rule decided it?</li>
    <li>Could we replay it? Could we pick it up where it stopped?</li></ul></div></div>""",

    """<h3>What Blackbox is</h3>
    <div class="cols"><div><p>An incident-response crew of three agents that makes real decisions for a (synthetic) online shop:</p>
    <ul><li><b>Triage</b>: how severe, what cause</li><li><b>Fixer</b>: one action from a fixed catalogue</li>
    <li><b>Reviewer</b>: approve, or escalate to a human under a written policy</li><li><b>Outcome</b>: apply in a sandbox, save the lesson</li></ul>
    <p>Every turn is written to one Meko conversation per incident: decision, reasoning, each retrieved item and whether it was used, tool calls, tokens, timings.</p>
    <p><b>The app has no database.</b> Timeline, explanation, audit report and resume are all rebuilt from what Meko returns.</p></div>
    <div class="card mono">alert → triage → fixer → reviewer → outcome<br><br>before each decision:  context_search<br>after each decision:   conversation_add_message<br>                       track_token_usage<br>after the incident:    memory_add (the lesson)<br>                       artifact_put (audit report)<br>to show or resume:     conversation_get</div></div>""",

    f"""<h3>One decision, on one screen</h3>{img('timeline.png')}
    <p class="cap">Read back from Meko. The triage agent asked one question; the trace shows every item that came back, its relevance, and which ones the agent used or set aside.</p>""",

    f"""<h3>The handoff stays intact, and the rule is named</h3>{img('review.png')}
    <p class="cap">The reviewer found the change policy in the knowledge base and escalated under POL-2. The lesson is written to shared memory for every agent.</p>""",

    f"""<h3>For a reader who has never seen the system</h3><div class="two">{img('explain.png')}{img('report.png')}</div>
    <p class="cap">Left: "Explain this decision", assembled from trace fields with no model call. Right: the audit report, generated from the trace and stored in Meko as an artifact.</p>""",

    f"""<h3>Crash, then resume from the trace</h3>{img('resume.png')}
    <p class="cap">A workflow killed before the reviewer. The finished turns are in Meko, so resume continues from the reviewer; triage and fixer are not run or paid for again.
    Before applying a fix the crew writes an "about to apply" turn with an idempotency key, so a crash between applying and recording cannot apply twice.</p>""",

    """<h3>Use of Meko</h3><table>
    <tr><th>Meko feature</th><th>How Blackbox uses it</th></tr>
    <tr><td>Conversations + decision traces</td><td>one conversation per incident, one message per agent turn with reasoning, plan, evidence; token usage tied to each turn</td></tr>
    <tr><td>Knowledge base</td><td>10 runbooks and the change policy, uploaded through MCP and indexed</td></tr>
    <tr><td>Memory, shared across agents</td><td>past-incident notes; the reviewer writes a lesson after every incident; triage retrieves it next time, author shown</td></tr>
    <tr><td>Collective memory</td><td>a person approves a lesson for the whole team (memory_promote); the crew then retrieves it, marked as collective, with its author</td></tr>
    <tr><td>Artifacts</td><td>audit reports and benchmark results</td></tr>
    <tr><td>Self-learning</td><td>context-health page from selflearning_status: weak searches and what to add</td></tr>
    <tr><td>Trace and resume</td><td>a crashed workflow continues from its stored turns</td></tr></table>
    <p class="cap">One MCP endpoint, free tier, a client of about 130 lines. Not used: Postgres inside the datapack (AMP), multi-member sharing.</p>""",

    f"""<h3>Measured: same crew, same {BENCH['incidents']} incidents, three ways, {BENCH['reps']} repetitions</h3>
    <div class="stats"><div><b>{R.get('total_tokens_factor', '–')}×</b><span>fewer tokens than context stuffing ({F['min']:.2f}× to {F['max']:.2f}× across repetitions)</span></div>
    <div><b>{A['meko']['quality']:.3f} vs {A['stuffed']['quality']:.3f}</b><span>quality, Meko vs stuffing (0 to 1)</span></div>
    <div><b>{A['meko']['mean_wall_s']:.0f} s vs {A['stuffed']['mean_wall_s']:.0f} s</b><span>time per incident, Meko vs stuffing ({TIME_VERDICT})</span></div></div>
    <table><tr><th>Arm</th><th>Runs</th><th>Tokens / incident</th><th>Time / incident</th><th>Cost / incident</th><th>Quality</th><th>All four right</th></tr>{rows()}</table>
    <p class="cap">{BENCH['model']}, temperature 0, {A['meko']['runs']} runs per arm on {BENCH['generated_at'][:10]}; mean ± standard deviation across repetitions. Quality = severity, root cause, action and
    reviewer verdict against a fixed answer key. Time is wall-clock and includes every Meko call. Cost at Google's list price, no caching discount. Method and limits: docs/METRICS.md.</p>""",

    f"""<h3>A harder case: a knowledge base {TIMES} times larger</h3>
    <div class="stats"><div><b>{LR['total_tokens_factor']}×</b><span>fewer tokens than context stuffing</span></div>
    <div><b>{LA['meko']['quality']:.3f} vs {LA['stuffed']['quality']:.3f}</b><span>quality, Meko vs stuffing</span></div>
    <div><b>${LA['meko']['cost_per_incident_usd']:.3f} vs ${LA['stuffed']['cost_per_incident_usd']:.3f}</b><span>cost per incident at list price</span></div></div>
    <table><tr><th>Arm</th><th>Runs</th><th>Tokens / incident</th><th>Time / incident</th><th>Cost / incident</th><th>Quality</th><th>All four right</th></tr>{rows(LARGE)}</table>
    <p class="cap">The same 12 incidents with {LKB['runbooks'] - BENCH['knowledge_base']['runbooks']} more runbooks for other services added, several about look-alike failures ({LKB['runbooks']} runbooks, about {LKB['approx_tokens']:,} tokens).
    One run per incident per arm, so the quality figures are a single sample. Stuffing still fits the context window here; a knowledge base beyond the window was not tested.</p>""",

    f"""<h3>What is real, and what is not</h3>
    <div class="cols"><div class="card"><p class="label">Real</p><ul><li>Every trace shown was written to and read from Meko's hosted MCP endpoint</li>
    <li>Model calls are Gemini on Vertex AI</li><li>{TESTS}</li><li>Benchmark numbers come straight from results/bench.json</li></ul></div>
    <div class="card"><p class="label">Synthetic or limited</p><ul><li>The company, incidents, runbooks and policy are made up</li><li>Remediation runs in a sandbox</li>
    <li>Three benchmark repetitions; one for the larger knowledge base</li><li>Tokens spent inside Meko are not visible to the client</li></ul></div></div>
    <p class="by">Code, setup and metrics: github.com/bhavishyajain545/blackbox-meko</p>""",
]

CSS = """
@page { size: 1280px 720px; margin: 0 }
* { box-sizing: border-box } body { margin: 0; font-family: 'Segoe UI', Inter, system-ui, sans-serif; color: #e6e9f0; background: #0b0d12 }
section { width: 1280px; height: 720px; padding: 44px 60px; page-break-after: always; position: relative; overflow: hidden; background: #0b0d12 }
section::after { content: 'Blackbox'; position: absolute; right: 60px; bottom: 22px; font-size: 13px; color: #5b6377 }
h1 { font-size: 110px; margin: 40px 0 0; letter-spacing: -3px; color: #fff } h2 { font-size: 36px; font-weight: 500; color: #fdba74; line-height: 1.25; margin: 14px 0 }
h3 { font-size: 34px; margin: 0 0 18px; color: #fff } p, li { font-size: 20px; line-height: 1.5; color: #cfd4e0 } .big { font-size: 28px; color: #fff }
.kicker { font-size: 18px; color: #f97316; letter-spacing: 1px; text-transform: uppercase } .title { padding-top: 90px } .by { color: #8b93a7; font-size: 18px; margin-top: 40px }
.cols { display: grid; grid-template-columns: 1.1fr 1fr; gap: 36px; align-items: start } .card { background: #12151c; border: 1px solid #262b37; border-radius: 16px; padding: 22px 26px }
.label { font-size: 14px; text-transform: uppercase; letter-spacing: 1px; color: #f97316; margin: 0 0 6px } .mono { font-family: Consolas, monospace; white-space: pre; font-size: 16px; line-height: 1.6; color: #cfd4e0 }
img { max-width: 100%; max-height: 500px; border-radius: 12px; border: 1px solid #262b37; display: block; margin: 0 auto } .two { display: grid; grid-template-columns: 1fr 1fr; gap: 16px } .two img { max-height: 470px }
.cap { font-size: 16px; color: #8b93a7; margin-top: 12px } table { width: 100%; border-collapse: collapse; font-size: 17px } th, td { text-align: left; padding: 9px 12px; border-bottom: 1px solid #262b37; color: #cfd4e0 } th { color: #8b93a7; font-weight: 500; font-size: 14px; text-transform: uppercase }
.stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 18px } .stats div { background: #12151c; border: 1px solid #262b37; border-radius: 16px; padding: 16px 20px } .stats b { display: block; font-size: 40px; color: #fff } .stats span { font-size: 15px; color: #8b93a7 }
ul { margin: 6px 0; padding-left: 22px }
"""


def main():
    html = f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>" + "".join(f"<section>{s}</section>" for s in SLIDES) + "</body></html>"
    target = ROOT / "docs" / "Blackbox-ContextCon.pdf"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html, wait_until="load")
        page.pdf(path=str(target), width="1280px", height="720px", print_background=True)
        browser.close()
    print(f"wrote {target} ({target.stat().st_size / 1e6:.1f} MB, {len(SLIDES)} slides)")


if __name__ == "__main__":
    main()
