"""Write the measured numbers into the docs, so the docs cannot drift from the result files.

    python -m blackbox.publish_results

Reads results/bench.json (the repeated benchmark), results/bench-large.json (the larger
knowledge base, if present) and results/history/*.json (earlier runs). Rewrites
docs/METRICS.md and the block between the RESULTS markers in README.md.
"""

from __future__ import annotations

import json
import re
from collections import Counter

from . import config
from .bench import CHECKS, NAMES, markdown_table

SHORT = {"meko": "With Meko", "stuffed": "Context stuffing", "none": "No context"}


def _load(name: str) -> dict | None:
    path = config.RESULTS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def misses(data: dict) -> list[str]:
    """One line per (incident, arm, check) that was wrong, with how many repetitions got it wrong."""
    counted: Counter = Counter()
    for row in data["rows"]:
        for check in CHECKS:
            if not row["checks"][check]:
                got = row["decisions"].get(check) if not row.get("error") else "(run failed)"
                counted[(row["incident"], row["mode"], check, str(got), str(row["truth"][check]))] += 1
    reps = data["reps"]
    return [f"- {inc}, {SHORT[mode]}: {check.replace('_', ' ')} was `{got}`, answer key says `{want}` ({n} of {reps} run{'s' if reps > 1 else ''})"
            for (inc, mode, check, got, want), n in sorted(counted.items())]


def per_incident(data: dict) -> list[str]:
    modes, reps = list(data["arms"]), data["reps"]
    lines = ["| Incident | Answer key (severity, cause, action, verdict) | " + " | ".join(f"{SHORT[m]}: tokens" for m in modes) + " | "
             + " | ".join(f"{SHORT[m]}: fully right" for m in modes) + " |", "|---|---|" + "---|" * (2 * len(modes))]
    for incident in dict.fromkeys(r["incident"] for r in data["rows"]):
        rows = {m: [r for r in data["rows"] if r["incident"] == incident and r["mode"] == m] for m in modes}
        truth = rows[modes[0]][0]["truth"]
        key = f"{truth['severity']}, {truth['root_cause']}, {truth['action']}, {truth['verdict']}"

        def tokens(m):
            values = [r["tokens"]["total"] for r in rows[m]]
            mean = sum(values) / len(values)
            return f"{mean:,.0f}" + (f" ({min(values):,} to {max(values):,})" if len(values) > 1 else "")

        lines.append(f"| {incident} | {key} | " + " | ".join(tokens(m) for m in modes) + " | "
                     + " | ".join(f"{sum(1 for r in rows[m] if r['score'] == 1.0)}/{reps}" for m in modes) + " |")
    return lines


def per_repetition(data: dict) -> list[str]:
    lines = ["| Repetition | Arm | Total tokens | Tokens / incident | Mean time / incident | Quality | All four right | Reduction vs stuffing |", "|---|---|---|---|---|---|---|---|"]
    for rep in range(data["reps"]):
        for mode in data["arms"]:
            a = data["per_rep"][mode][rep]
            factor = ""
            if mode == "meko" and "stuffed" in data["per_rep"] and a["total_tokens"]:
                factor = f"{data['per_rep']['stuffed'][rep]['total_tokens'] / a['total_tokens']:.2f}x"
            lines.append(f"| {rep + 1} | {SHORT[mode]} | {a['total_tokens']:,} | {a['tokens_per_incident']:,} | {a['mean_wall_s']} s | {a['quality']:.3f} | {a['all_four_right']}/{a['runs']} | {factor} |")
    return lines


def time_verdict(m: dict, s: dict) -> str:
    """'slower', 'faster' or 'about the same', from the mean time per incident (10 percent band)."""
    ratio = m["mean_wall_s"] / s["mean_wall_s"] if s["mean_wall_s"] else 1
    return "slower" if ratio > 1.1 else "faster" if ratio < 0.9 else "about the same"


def time_sentence(m: dict, s: dict) -> str:
    verdict = time_verdict(m, s)
    figures = (f"{m['mean_wall_s']} s against {s['mean_wall_s']} s per incident on average "
               f"(medians {m['median_wall_s']} s and {s['median_wall_s']} s)")
    if verdict == "slower":
        return f"Meko was slower: {figures}, because every Meko call is counted in the time."
    if verdict == "faster":
        return f"Meko was faster: {figures}, even with every Meko call counted in the time."
    return (f"Time per incident was about the same: {figures}. Every Meko call is counted in the Meko arm's time; "
            f"the larger prompts of the stuffing arm cost it about as much.")


def headline(data: dict) -> str:
    arms, red = data["arms"], data["reduction"]
    f = red["factor_by_rep"]
    spread = f" (per repetition: {f['min']:.2f}x to {f['max']:.2f}x)" if f and len(f["values"]) > 1 else ""
    m, s, n = arms["meko"], arms["stuffed"], arms.get("none")
    text = (f"With Meko the crew used **{red['total_tokens_factor']}x fewer tokens** than context stuffing{spread}: "
            f"{m['tokens_per_incident']:,} against {s['tokens_per_incident']:,} tokens per incident, {red['total_tokens_saved_pct']}% saved, "
            f"and {red['cost_factor'] if red['cost_factor'] is not None else 'n/a'}x cheaper at list price (${m['cost_per_incident_usd']:.4f} against ${s['cost_per_incident_usd']:.4f} per incident). "
            f"Quality was {m['quality']:.3f} with Meko and {s['quality']:.3f} with stuffing "
            f"({m['all_four_right']}/{m['runs']} and {s['all_four_right']}/{s['runs']} runs with all four decisions right). "
            f"{time_sentence(m, s)}")
    if n:
        text += f" With no context at all the crew scored {n['quality']:.3f} ({n['all_four_right']}/{n['runs']} runs fully right)."
    return text


def large_block(large: dict, base: dict) -> str:
    kb, base_kb = large["knowledge_base"], base["knowledge_base"]
    arms, red = large["arms"], large["reduction"]
    m, s = arms["meko"], arms["stuffed"]
    times = round(kb["approx_tokens"] / base_kb["approx_tokens"])
    return (
        f"The same 12 incidents with {kb['runbooks'] - base_kb['runbooks']} more runbooks in the knowledge base: runbooks for other "
        f"services, several about failures that look like the real ones. That is {kb['runbooks']} runbooks, about {kb['approx_tokens']:,} tokens, "
        f"{times} times the base knowledge base. {'One run per incident per arm.' if large['reps'] == 1 else str(large['reps']) + ' repetitions.'}\n\n"
        f"{markdown_table(large)}\n\n"
        f"Stuffing still fits in the model's context window at this size, and it used **{red['total_tokens_factor']}x more tokens** than the Meko arm "
        f"({s['tokens_per_incident']:,} against {m['tokens_per_incident']:,} per incident; ${s['cost_per_incident_usd']:.3f} against ${m['cost_per_incident_usd']:.3f} at list price). "
        f"Quality was {m['quality']:.3f} with Meko and {s['quality']:.3f} with stuffing "
        f"({m['all_four_right']}/{m['runs']} and {s['all_four_right']}/{s['runs']} incidents with all four decisions right). "
        f"{time_sentence(m, s)}"
    )


def label_note(base: dict, large: dict | None) -> str:
    """How much of the quality gap rests on the one label that was changed (INC-202: SEV3 -> SEV2)."""
    def answers(data, mode):
        return [str(r["decisions"].get("severity")) for r in data["rows"] if r["incident"] == "INC-202" and r["mode"] == mode]
    meko, stuffed = answers(base, "meko"), answers(base, "stuffed")
    meko_misses = sum(1 for r in base["rows"] if r["mode"] == "meko" and r["score"] < 1)
    on_202 = sum(1 for a in meko if a != "SEV2")
    text = (f"This matters for reading the result. Of the Meko arm's {meko_misses} imperfect runs in the repeated benchmark, {on_202} "
            f"{'is' if on_202 == 1 else 'are'} on INC-202, where it answered SEV3, the original label")
    if large:
        text += f" (it gave the same answer in the larger-knowledge-base run: {', '.join(answers(large, 'meko'))})"
    text += (f". The stuffing arm answered {', '.join(sorted(set(stuffed)))} on INC-202 every time, so under the original key it would have "
             f"missed that incident in all {len(stuffed)} runs and the Meko arm in {len(meko) - on_202}. I still think SEV2 is the right reading of "
             f"the written definitions, since customers were waiting for order confirmations, but the small quality gap between "
             f"Meko and stuffing in the base benchmark rests on that one judgement. The Meko triage agent's retrieved context for "
             f"INC-202 was the same in all three repetitions (the same passages and memories, with the same scores, read back "
             f"from the stored traces); it answered {', '.join(meko)} on it.")
    return text


def severity_note(large: dict, base: dict) -> str:
    """What was checked about the Meko arm's misses on the larger knowledge base."""
    wrong = [(r["incident"], c) for r in large["rows"] if r["mode"] == "meko" for c in CHECKS if not r["checks"][c]]
    if not wrong or any(check != "severity" for _, check in wrong):
        return ""
    base_wrong = sum(1 for r in base["rows"] if r["mode"] == "meko" and not r["checks"]["severity"])
    return (f"""
All {len(wrong)} of the Meko arm's misses here are severity ratings. I compared two of them (INC-201 and INC-202) item by item
with the first repetition of the base benchmark, where the same incidents were rated correctly: the triage agent had
retrieved the same knowledge-base passages and the same memories, with the same scores, both times. So these misses
are the model answering a borderline severity question differently on identical context, not retrieval being drowned
by the extra runbooks. The base benchmark shows the same weakness at a lower rate ({base_wrong} severity misses in
{base['arms']['meko']['runs']} Meko runs). The stuffing arm, whose prompt always contains the whole policy and every past
incident's severity, made none in either experiment. That is a real advantage of stuffing on this task, and the
plain fix on the retrieval side (always fetch the severity section of the policy for triage) was not applied after
seeing these results.
""")


def main() -> None:
    data = _load("bench.json")
    if data is None:
        raise SystemExit("results/bench.json is missing; run python -m blackbox.bench first")
    large = _load("bench-large.json")
    history = sorted((config.RESULTS / "history").glob("*.json")) if (config.RESULTS / "history").exists() else []
    arms = data["arms"]
    intro = (f"Same crew, same {data['incidents']} incidents, `{data['model']}` at temperature 0 (reasoning effort {data.get('reasoning_effort')}), "
             f"{data['reps']} repetitions, so {arms['meko']['runs']} runs per arm, measured {data['generated_at'][:10]}.")
    table = markdown_table(data)

    readme_block = f"{intro}\n\n{table}\n\n{headline(data)}"
    if large:
        readme_block += f"\n\n**A harder case, reported separately.** {large_block(large, data)}"
    readme = config.ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    text = re.sub(r"<!-- RESULTS -->.*?<!-- /RESULTS -->", lambda _: f"<!-- RESULTS -->\n{readme_block}\n<!-- /RESULTS -->", text, flags=re.S)
    readme.write_text(text, encoding="utf-8")

    modes = list(arms)
    lost = {m: (arms[m].get("stalled_s", 0), arms[m].get("rate_limited_s", 0)) for m in modes}
    miss_lines = misses(data)
    price = data["price_per_million"]

    doc = [f"""# Metrics and method

All numbers on this page are generated from the files in `results/` by
`python -m blackbox.publish_results`. To reproduce: seed one datapack per repetition
(`python -m blackbox.seed --name ...`) and run `python -m blackbox.bench --datapacks ID1 ID2 ID3`.
The repetitions reported here were run as separate processes, one datapack each, and combined with
`python -m blackbox.bench --merge results/repetitions/rep1-rows.json results/repetitions/rep2.json results/repetitions/rep3.json`;
`results/bench.json` holds every run, row by row.

## Result

{intro}

{table}

{headline(data)}

### Each repetition

{chr(10).join(per_repetition(data))}

## What was run

- **Task**: the full crew (triage, fixer, reviewer, outcome) on the {data['incidents']} incidents in `data/incidents.json`, in order.
  Two further incidents in that file are marked `demo_only`; they are used for the live demo and are not part of any benchmark.
- **Arms** (only the source of context differs; system prompts, tools, model and settings are identical):
  - **With Meko**: before each decision the agent calls Meko's `context_search` once and receives at most five
    knowledge-base passages and four memories. After each incident the reviewer's lesson is written to Meko memory,
    so later incidents can retrieve it.
  - **Context stuffing**: each agent's prompt contains every runbook, the policy and every past-incident note, plus
    the lessons accumulated from earlier incidents in the same repetition. This is the usual way to give agents shared
    context without a context engine. The corpus is pasted once per prompt, not once per earlier agent.
  - **No context**: only the alert, the tool results and the handoff.
- **Repetitions**: {data['reps']}. A repetition is all {data['incidents']} incidents through all arms. Each repetition of the
  Meko arm ran in its own freshly seeded datapack, so nothing learned in one repetition could reach another.
- **Order**: within a repetition, each incident goes through all arms before the next incident starts, so a slow
  spell at the model provider touches the arms alike. The repetitions themselves ran two at a time, as separate
  processes (repetition 1 next to the larger-knowledge-base run below, then repetitions 2 and 3 together). Sharing the
  model's and Meko's request limits that way can slow calls down; it does not change what is counted in tokens.
- **One code difference between repetitions**: repetition 1 ran before the crew began writing an "about to apply"
  record to the trace ahead of each approved action; repetitions 2 and 3 include that one extra Meko write per approved
  incident. It adds a write to the Meko arm's time. I checked whether it reached any agent's context: of the 28
  earlier-conversation items the agents retrieved in repetitions 2 and 3, none was such a record.
- **Model**: `{data['model']}` on Vertex AI, temperature 0, reasoning effort `{data.get('reasoning_effort')}`, output capped at 4,000 tokens.
- **Meko**: the hosted MCP endpoint, free tier. Datapacks: {", ".join("`" + d + "`" for d in data.get('datapack_ids', []))}.
  The first of these is also the datapack the live demo and the hosted copy read; the two demo-only incidents were run
  in it after the benchmark had finished.

## How each column is measured

- **Tokens**: the `usage` figures returned by the model for each call (prompt tokens; output tokens including the
  model's reasoning tokens), summed over the three model calls of an incident. Tokens spent inside Meko (embedding,
  reranking, memory extraction) are not visible to a client and are not counted.
- **Spread**: for each arm the per-repetition figure is computed first; the table gives the mean, the standard
  deviation and the lowest and highest of those {data['reps']} figures.
- **Time**: wall-clock seconds for the whole incident. For the Meko arm this includes creating the conversation,
  three context searches, four trace writes, three token-usage writes and one memory write. Writing the audit report
  happens after the clock stops. Two kinds of waiting are left out of the time and reported here instead: model calls
  that hung past 45 seconds and were retried, and waits imposed by Meko's per-key request limit
  ({"; ".join(f"{SHORT[m]}: {lost[m][0]} s hung, {lost[m][1]} s rate-limited" for m in modes)}).
- **Cost**: tokens times Google's list price for this model on the global endpoint, standard tier:
  ${price['input']} per million input tokens and ${price['output']} per million output tokens (response and reasoning).
  Source: {price.get('source')}; the Vertex AI pricing address, https://cloud.google.com/vertex-ai/generative-ai/pricing,
  redirects to that page. (Outside the global endpoint the same page lists $1.65 and $9.90.) No caching discount is applied: the usage the API returned has no cached-token count, and in a check on
  14 Dec 2026 the same stuffed prompt sent three times in a row came back each time as 6,554 prompt tokens with no
  cached tokens reported. With
  explicit context caching the stuffing arm's input would cost less ($0.15 per million cached tokens on the same page);
  that was not measured.
- **Quality**: four checks per incident against the answer key in `data/incidents.json`, one point each: severity,
  root cause, action, reviewer verdict. The score is the share of checks passed. "All four right" counts runs
  with a perfect score. Scoring is exact string match on catalogue keys, done by code (`bench.score`), no model judge.

## Per incident

Tokens are the mean of the {data['reps']} runs, with the lowest and highest in brackets.

{chr(10).join(per_incident(data))}

## Every miss

{chr(10).join(miss_lines) if miss_lines else "None."}
"""]

    if large:
        large_misses = misses(large)
        doc.append(f"""
## A harder case: a knowledge base too big to paste cheaply

{large_block(large, data)}

How this was built: `blackbox/haystack.py` generates the extra runbooks deterministically, in the same format as the
real ones, for 36 other services and 16 other failure modes. None of them is the right answer for any benchmark
incident; several are deliberately close (a database connection pool on another service, a TLS failure that is not an
expiry, a backlog caused by a crash loop). Both arms face the same documents: the stuffing arm gets them all in every
prompt, the Meko arm's datapack has them indexed next to the real ones. Run it with
`python -m blackbox.seed --name NAME --large` and `python -m blackbox.bench --scenario large --modes meko stuffed --datapacks ID`.

Misses in this run:

{chr(10).join(large_misses) if large_misses else "None."}
{severity_note(large, data)}

What this does and does not show: the token gap grows roughly in step with the size of the knowledge base, because
stuffing pays for all of it on every call and retrieval does not. It is one run per incident, so the quality figures
here are a single sample. A knowledge base larger than the model's context window, where stuffing cannot run at all,
was not tested.
""")

    if history:
        doc.append("\n## History\n")
        for path in history:
            past = json.loads(path.read_text(encoding="utf-8"))
            red = past.get("reduction", {})
            doc.append(f"""### {path.name}

The first measurement: one run per incident per arm, on {str(past.get('generated_at'))[:10]}, before the repeated benchmark above
replaced it. Kept as it was reported at the time. Its cost column used placeholder prices ($0.30 and $2.50 per million
tokens, which are a different model's prices) and should be ignored.

| Arm | Runs | Tokens / incident | Median time / incident | Quality | All four right |
|---|---|---|---|---|---|
""" + "\n".join(f"| {NAMES.get(m, m)} | {a['runs']} | {a['tokens_per_incident']:,} | {a.get('median_wall_s')} s | {a['quality']:.3f} | {a['all_four_right']}/{a['runs']} |"
                for m, a in past.get("arms", {}).items()) + f"\n\nReduction against stuffing in that run: {red.get('total_tokens_factor')}x.\n")

    doc.append(f"""
## Limits you should know about

- **The base task does not separate the two context arms on quality.** When both score about the same, what this shows
  is the token cost of reaching that quality, not that one way of supplying context decides better than the other.
- **Still a small sample.** {data['incidents']} incidents, {data['reps']} repetitions. At temperature 0 the repetitions are
  not independent draws of a random variable: they differ through the model's residual nondeterminism and through
  what the crew wrote to memory earlier in the same repetition. The spread reported is the spread of these runs, not
  a confidence interval.
- **Synthetic data, written by the same person who wrote the answer key.** The incidents were designed so that the
  right answer needs the runbooks or the policy (a tier 0 database that must not be restarted, a change freeze,
  a fix that looks right and is wrong). A no-context agent can still guess several of them from the alert alone.
- **One answer-key label was changed after a trial run on three incidents**: INC-202 (late order-confirmation emails)
  from SEV3 to SEV2, because the written severity definitions make SEV2 the better reading; INC-205's alert text was
  reworded to make its SEV3 label unambiguous. Both changes were made before any run reported on this page.
  {label_note(data, large)}
- **Latency depends on the day, and the latency comparison is not stable.** Model latency varied a lot while this was
  built. Interleaving the arms keeps each comparison fair, but the first single run had the Meko arm clearly slower
  (medians 18.9 s against 13.0 s) and the repeated run has the two about level, with the stuffing arm also losing more
  time to hung model calls (left out of the figures above). Do not read a latency advantage either way from this.
- **Not a test of Meko's "15x" figure.** That figure is about larger shared contexts than the base knowledge base here.
""")
    (config.ROOT / "docs" / "METRICS.md").write_text("".join(doc), encoding="utf-8")
    print("updated README.md and docs/METRICS.md")


if __name__ == "__main__":
    main()
