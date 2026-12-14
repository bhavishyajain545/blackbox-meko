"""Write the measured numbers into the docs, so the docs cannot drift from results/bench.json.

    python -m blackbox.publish_results

Rewrites docs/METRICS.md and the block between the RESULTS markers in README.md.
"""

from __future__ import annotations

import json
import re

from . import config
from .bench import CHECKS, markdown_table

NAMES = {"meko": "With Meko", "stuffed": "Context stuffing", "none": "No context"}


def main() -> None:
    data = json.loads((config.RESULTS / "bench.json").read_text(encoding="utf-8"))
    arms, red = data["arms"], data.get("reduction", {})
    table = markdown_table(data)
    modes = list(arms)
    headline = (
        f"Same crew, same {data['incidents']} incidents, `{data['model']}` at temperature 0 "
        f"(reasoning effort {data.get('reasoning_effort', 'default')}), one run per incident per arm, measured {data['generated_at'][:10]}.\n\n"
        f"{table}\n\n"
        f"With Meko the crew used **{red.get('total_tokens_factor')}x fewer tokens** than context stuffing "
        f"({red.get('total_tokens_saved_pct')}% saved; {red.get('input_tokens_factor')}x on input tokens alone) "
        f"at a quality of {arms['meko']['quality']:.3f} against {arms['stuffed']['quality']:.3f}. "
        f"It was slower per incident ({arms['meko']['mean_wall_s']} s against {arms['stuffed']['mean_wall_s']} s) because every "
        f"Meko call is counted in the time (medians: {arms['meko']['median_wall_s']} s and {arms['stuffed']['median_wall_s']} s). "
        f"Without any context the crew scored {arms['none']['quality']:.3f}."
    )

    readme = config.ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    text = re.sub(r"<!-- RESULTS -->.*?<!-- /RESULTS -->", f"<!-- RESULTS -->\n{headline}\n<!-- /RESULTS -->", text, flags=re.S)
    readme.write_text(text, encoding="utf-8")

    per = ["| Incident | Answer key (severity, cause, action, verdict) | " + " | ".join(f"{NAMES[m]}: tokens" for m in modes) + " | "
           + " | ".join(f"{NAMES[m]}: right" for m in modes) + " |", "|---|---|" + "---|" * (2 * len(modes))]
    ids = list(dict.fromkeys(r["incident"] for r in data["rows"]))
    misses = []
    for incident in ids:
        rows = {r["mode"]: r for r in data["rows"] if r["incident"] == incident}
        truth = next(iter(rows.values()))["truth"]
        key = f"{truth['severity']}, {truth['root_cause']}, {truth['action']}, {truth['verdict']}"
        per.append(f"| {incident} | {key} | " + " | ".join(f"{rows[m]['tokens']['total']:,}" for m in modes) + " | "
                   + " | ".join(f"{sum(rows[m]['checks'].values())}/4" for m in modes) + " |")
        for m in modes:
            for check in CHECKS:
                if not rows[m]["checks"][check]:
                    misses.append(f"- {incident}, {NAMES[m]}: {check.replace('_', ' ')} was `{rows[m]['decisions'].get(check)}`, answer key says `{truth[check]}`"
                                  + (f" (run error: {rows[m]['error']})" if rows[m].get("error") else ""))
    stalled = {m: arms[m].get("stalled_s", 0) for m in modes}

    doc = f"""# Metrics and method

All numbers on this page are generated from `results/bench.json` by
`python -m blackbox.publish_results`. To reproduce: `python -m blackbox.bench`.

## Result

{headline}

## What was run

- **Task**: the full crew (triage, fixer, reviewer, outcome) on the {data['incidents']} incidents in `data/incidents.json`, in order.
- **Arms** (only the source of context differs; system prompts, tools, model and settings are identical):
  - **With Meko**: before each decision the agent calls Meko's `context_search` once and receives at most five
    knowledge-base passages and four memories. After each incident the reviewer's lesson is written to Meko memory,
    so later incidents can retrieve it.
  - **Context stuffing**: each agent's prompt contains every runbook, the policy and every past-incident note, plus
    the lessons accumulated from earlier incidents in the same run. This is the usual way to give agents shared
    context without a context engine. The corpus is pasted once per prompt, not once per earlier agent.
  - **No context**: only the alert, the tool results and the handoff.
- **Order**: each incident is run through all arms before the next incident starts, so a slow spell at the model
  provider affects the arms alike.
- **Runs**: {data['incidents']} per arm (the theme asks for at least 10), one run per incident, temperature 0.
- **Model**: `{data['model']}` on Vertex AI, reasoning effort `{data.get('reasoning_effort', 'default')}`, output capped at 4,000 tokens.
- **Meko**: the hosted MCP endpoint, free tier, datapack `{data.get('datapack_id')}`, seeded by `python -m blackbox.seed`.

## How each column is measured

- **Tokens**: the `usage` figures returned by the model for each call (prompt tokens; output tokens including the
  model's reasoning tokens), summed over the three model calls of an incident. Tokens spent inside Meko (embedding,
  reranking, memory extraction) are not visible to a client and are not counted.
- **Time**: wall-clock seconds for the whole incident. For the Meko arm this includes creating the conversation,
  three context searches, four trace writes, three token-usage writes and one memory write. Writing the audit report
  happens after the clock stops. Model calls that hung past 45 seconds and were retried are left out of the time and
  reported apart (seconds lost per arm: {", ".join(f"{NAMES[m]} {stalled[m]}" for m in modes)}).
- **Cost**: tokens times ${data['price_per_million']['input']} per million input and ${data['price_per_million']['output']} per million
  output tokens. These two prices are placeholders set in `.env` (I could not confirm the list price of this model);
  the ratio between arms does not depend much on them, the absolute dollars do.
- **Quality**: four checks per incident against the answer key in `data/incidents.json`, one point each: severity,
  root cause, action, reviewer verdict. The score is the share of checks passed. "All four right" counts incidents
  with a perfect score. Scoring is exact string match on catalogue keys, done by code (`bench.score`), no model judge.

## Per incident

{chr(10).join(per)}

## Every miss

{chr(10).join(misses) if misses else "None."}

## Limits you should know about

- **The task does not separate the two context arms on quality.** When both score the same, what this shows is the
  token cost of reaching that quality, not that one way of supplying context decides better than the other.
- **Small sample.** {data['incidents']} incidents, one run each. A difference of one incident moves an arm's quality by
  about {1 / (4 * data['incidents']):.3f} per check. Do not read small quality gaps as real.
- **Synthetic data, written by the same person who wrote the answer key.** The incidents were designed so that the
  right answer needs the runbooks or the policy (a tier 0 database that must not be restarted, a change freeze,
  a fix that looks right and is wrong). A no-context agent can still guess several of them from the alert alone.
- **One answer-key label was changed after a trial run on three incidents**: INC-202 (late order-confirmation emails)
  from SEV3 to SEV2, because the written severity definitions make SEV2 the better reading; INC-205's alert text was
  reworded to make its SEV3 label unambiguous. Both changes were made before the run reported here.
- **The stuffing baseline is a small corpus** (11 documents and 20 notes, about 6,000 tokens in all). The gap between
  stuffing and retrieval grows with the size of the corpus; this benchmark does not measure that growth.
- **Latency depends on the day.** Model latency varied a lot while this was built; the arms are interleaved to keep
  the comparison fair, but the absolute seconds will differ on another run.
- **Not a test of Meko's "15x" figure.** That figure is about larger shared contexts. This measures one small,
  realistic crew.
"""
    (config.ROOT / "docs" / "METRICS.md").write_text(doc, encoding="utf-8")
    print("updated README.md and docs/METRICS.md")


if __name__ == "__main__":
    main()
