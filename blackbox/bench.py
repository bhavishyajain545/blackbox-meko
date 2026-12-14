"""Measure the same crew on the same incidents with and without Meko.

    python -m blackbox.bench --datapacks ID1 ID2 ID3      # three repetitions, all three arms
    python -m blackbox.bench --scenario large --modes meko stuffed --datapacks ID

Arms:
  meko     context comes from Meko's context_search; lessons are written to Meko
  stuffed  every runbook, the policy and all history are pasted into each prompt
  none     no runbooks, policy or history at all

A repetition is the 12 incidents, in order, through every arm. Each repetition
of the Meko arm needs its own freshly seeded datapack (python -m blackbox.seed),
so that what the crew learned in one repetition cannot leak into the next.

Quality is scored against the ground truth in data/incidents.json: one point
each for the right severity, root cause, action and reviewer verdict.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from . import config, trace, world
from .crew import Crew

CHECKS = ("severity", "root_cause", "action", "verdict")
NAMES = {"meko": "With Meko", "stuffed": "Without Meko (context stuffing)", "none": "Without any context"}


def score(decisions: dict, truth: dict) -> dict:
    checks = {key: decisions.get(key) == truth[key] for key in CHECKS}
    return {"checks": checks, "score": sum(checks.values()) / len(CHECKS)}


def cost_usd(tokens: dict) -> float:
    """List price, no caching discount (the API reported no cached tokens in any arm)."""
    return tokens["input"] / 1e6 * config.PRICE_IN + tokens["output"] / 1e6 * config.PRICE_OUT


def run_one(crew: Crew, mode: str, incident: dict, llm, meko=None, finalise: bool = True, log=print) -> dict:
    started = time.perf_counter()
    stalled_before = getattr(llm, "stalled_ms", 0)
    limited_before = getattr(meko, "rate_limited_ms", 0) if mode == "meko" else 0
    try:
        result = crew.run(incident)
        error = result.error
    except Exception as failure:  # one failed run must not stop the benchmark
        result, error = None, f"{type(failure).__name__}: {failure}"
    # Time lost to model calls that hung and were retried, and to waiting out Meko's
    # per-key rate limit, is reported apart and not counted as latency.
    stalled = (getattr(llm, "stalled_ms", 0) - stalled_before) / 1000
    limited = ((getattr(meko, "rate_limited_ms", 0) if mode == "meko" else 0) - limited_before) / 1000
    wall = time.perf_counter() - started - stalled - limited
    if result is None:
        log(f"  {mode:8} {incident['id']} ERROR {error}")
        return {"incident": incident["id"], "mode": mode, "error": error, "wall_s": round(wall, 2), "stalled_s": round(stalled, 1),
                "rate_limited_s": round(limited, 1), "tokens": {"input": 0, "output": 0, "total": 0}, "decisions": {},
                "truth": incident["truth"], **score({}, incident["truth"])}
    totals = result.totals()
    row = {
        "incident": incident["id"], "mode": mode, "status": result.status, "error": error,
        "conversation_id": result.conversation_id, "decisions": result.decisions, "truth": incident["truth"],
        "tokens": totals["tokens"], "llm_calls": totals["llm_calls"], "wall_s": round(wall, 2), "stalled_s": round(stalled, 1),
        "rate_limited_s": round(limited, 1),
        "model_s": round(sum(s.get("latency_ms", {}).get("llm", 0) for s in result.steps) / 1000, 2),
        "context_s": round(sum(s.get("latency_ms", {}).get("context", 0) for s in result.steps) / 1000, 2),
        "context_items": sum(len(s.get("retrievals", [])) for s in result.steps),
        "cost_usd": round(cost_usd(totals["tokens"]), 6),
        **score(result.decisions, incident["truth"]),
    }
    log(f"  {mode:8} {incident['id']} score {row['score']:.2f} tokens {row['tokens']['total']:>7} wall {row['wall_s']:>5.1f}s "
        f"{''.join('Y' if row['checks'][c] else 'n' for c in CHECKS)}")
    if mode == "meko" and finalise and result.conversation_id:
        try:  # outside the timed section: writes the audit report artifact
            trace.finalise(meko, incident, result.conversation_id, meko.datapack_id)
        except Exception as failure:
            log(f"    could not finalise {incident['id']}: {failure}")
    return row


def run_arm(mode: str, incidents: list[dict], llm, meko=None, finalise: bool = True, log=print) -> list[dict]:
    crew = Crew(llm, meko if mode == "meko" else None, mode)
    return [run_one(crew, mode, incident, llm, meko, finalise, log) for incident in incidents]


def run_interleaved(modes: list[str], incidents: list[dict], llm, meko=None, finalise: bool = True, log=print,
                    extra_docs: dict[str, str] | None = None) -> list[dict]:
    """Each incident goes through every arm before the next incident starts, so a slow
    spell at the model provider touches all arms alike. Each arm keeps its own crew,
    and so its own accumulating history."""
    crews = {mode: Crew(llm, meko if mode == "meko" else None, mode, extra_docs=extra_docs) for mode in modes}
    rows = []
    for incident in incidents:
        for mode in modes:
            rows.append(run_one(crews[mode], mode, incident, llm, meko, finalise, log))
    return rows


def aggregate(rows: list[dict]) -> dict:
    n = len(rows)
    total = sum(r["tokens"]["total"] for r in rows)
    return {
        "runs": n,
        "errors": sum(1 for r in rows if r.get("error")),
        "total_tokens": total,
        "input_tokens": sum(r["tokens"]["input"] for r in rows),
        "output_tokens": sum(r["tokens"]["output"] for r in rows),
        "tokens_per_incident": round(total / n) if n else 0,
        "input_tokens_per_incident": round(sum(r["tokens"]["input"] for r in rows) / n) if n else 0,
        "mean_wall_s": round(statistics.mean(r["wall_s"] for r in rows), 2) if n else 0,
        "median_wall_s": round(statistics.median(r["wall_s"] for r in rows), 2) if n else 0,
        "mean_model_s": round(statistics.mean(r.get("model_s", 0) for r in rows), 2) if n else 0,
        "cost_usd": round(sum(r.get("cost_usd", 0) for r in rows), 4),
        "cost_per_incident_usd": round(sum(r.get("cost_usd", 0) for r in rows) / n, 5) if n else 0,
        "stalled_s": round(sum(r.get("stalled_s", 0) for r in rows), 1),
        "rate_limited_s": round(sum(r.get("rate_limited_s", 0) for r in rows), 1),
        "quality": round(statistics.mean(r["score"] for r in rows), 4) if n else 0,
        "accuracy": {c: round(sum(r["checks"][c] for r in rows) / n, 4) if n else 0 for c in CHECKS},
        "all_four_right": sum(1 for r in rows if r["score"] == 1.0),
    }


def spread(values: list[float]) -> dict:
    """Mean and spread of one figure across repetitions."""
    return {"mean": round(statistics.mean(values), 4), "sd": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
            "min": round(min(values), 4), "max": round(max(values), 4), "values": [round(v, 4) for v in values]}


SPREAD_KEYS = ("tokens_per_incident", "input_tokens_per_incident", "quality", "all_four_right", "mean_wall_s", "median_wall_s",
               "cost_per_incident_usd")


def summarise(rows: list[dict], modes: list[str], reps: int, **meta) -> dict:
    """Everything the docs and the UI show, from the raw rows."""
    by_rep = {mode: [aggregate([r for r in rows if r["mode"] == mode and r["rep"] == rep]) for rep in range(1, reps + 1)] for mode in modes}
    summary = {
        **meta,
        "reps": reps,
        "arms": {mode: aggregate([r for r in rows if r["mode"] == mode]) for mode in modes},
        "per_rep": by_rep,
        "spread": {mode: {key: spread([a[key] for a in by_rep[mode]]) for key in SPREAD_KEYS} for mode in modes},
        "rows": rows,
    }
    if "meko" in modes and "stuffed" in modes:
        factors = [s["total_tokens"] / m["total_tokens"] for m, s in zip(by_rep["meko"], by_rep["stuffed"]) if m["total_tokens"]]
        inputs = [s["input_tokens"] / m["input_tokens"] for m, s in zip(by_rep["meko"], by_rep["stuffed"]) if m["input_tokens"]]
        arms = summary["arms"]
        ratio = lambda a, b, digits=2: round(a / b, digits) if b else None  # None when an arm produced nothing (every run failed)
        summary["reduction"] = {
            "total_tokens_factor": ratio(arms["stuffed"]["total_tokens"], arms["meko"]["total_tokens"]),
            "input_tokens_factor": ratio(arms["stuffed"]["input_tokens"], arms["meko"]["input_tokens"]),
            "total_tokens_saved_pct": (round(100 * (1 - arms["meko"]["total_tokens"] / arms["stuffed"]["total_tokens"]), 1)
                                       if arms["stuffed"]["total_tokens"] else None),
            "cost_factor": ratio(arms["stuffed"]["cost_usd"], arms["meko"]["cost_usd"]),
            "quality_delta": round(arms["meko"]["quality"] - arms["stuffed"]["quality"], 4),
            "factor_by_rep": spread(factors) if factors else None,
            "input_factor_by_rep": spread(inputs) if inputs else None,
        }
    summary["table_markdown"] = markdown_table(summary)
    return summary


def _pm(s: dict, digits: int = 0, unit: str = "") -> str:
    """'mean ± sd (min to max)' for a spread, or just the value for a single repetition."""
    fmt = f"{{:,.{digits}f}}"
    if len(s["values"]) < 2:
        return fmt.format(s["mean"]) + unit
    return f"{fmt.format(s['mean'])}{unit} ± {fmt.format(s['sd'])} ({fmt.format(s['min'])} to {fmt.format(s['max'])})"


def markdown_table(summary: dict) -> str:
    arms, sp, reps = summary["arms"], summary["spread"], summary["reps"]
    many = reps > 1
    head = "mean ± sd across repetitions (min to max)" if many else "one repetition"
    lines = [f"| Arm | Runs | Tokens / incident, {head} | Time / incident (s) | Cost / incident (USD) | Quality (0-1) | Incidents with all four right |",
             "|---|---|---|---|---|---|---|"]
    for mode, agg in arms.items():
        s = sp[mode]
        right = f"{agg['all_four_right']}/{agg['runs']}" + (
            f" ({', '.join(str(int(v)) for v in s['all_four_right']['values'])} of {agg['runs'] // reps} per repetition)" if many else "")
        lines.append(f"| {NAMES.get(mode, mode)} | {agg['runs']} | {_pm(s['tokens_per_incident'])} | {_pm(s['mean_wall_s'], 1)} | "
                     f"{_pm(s['cost_per_incident_usd'], 4)} | {_pm(s['quality'], 3)} | {right} |")
    lines += ["", "| Arm | Severity | Root cause | Action | Reviewer verdict | Failed runs |", "|---|---|---|---|---|---|"]
    for mode, agg in arms.items():
        acc = agg["accuracy"]
        lines.append(f"| {NAMES.get(mode, mode)} | {acc['severity']:.0%} | {acc['root_cause']:.0%} | {acc['action']:.0%} | {acc['verdict']:.0%} | {agg['errors']} |")
    return "\n".join(lines)


def merge(paths: list[str], out: Path) -> dict:
    """Combine repetitions that were run as separate processes into one result file.

    Each input is either a result file written by this module or a bare list of rows. The
    repetitions keep their order: an input that itself holds several repetitions keeps them
    apart, and the ones after it are numbered on from there. Inputs must agree on the model,
    the scenario and the number of incidents.
    """
    rows, datapacks, meta, rep = [], [], {}, 0
    for path in paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        part = data if isinstance(data, list) else data["rows"]
        own = sorted({r.get("rep", 1) for r in part})  # the repetitions inside this input, in their own numbering
        renumber = {old: rep + n for n, old in enumerate(own, 1)}
        rows += [{**row, "rep": renumber[row.get("rep", 1)]} for row in part]
        rep += len(own)
        if isinstance(data, dict):
            these = {k: data[k] for k in ("model", "reasoning_effort", "scenario", "incidents", "knowledge_base", "price_per_million") if k in data}
            clash = [k for k in ("model", "scenario", "incidents") if k in these and k in meta and these[k] != meta[k]]
            if clash:
                raise SystemExit(f"{path} does not match the inputs before it ({', '.join(clash)}); refusing to merge")
            meta.update(these)
            ids = data.get("datapack_ids") or [data.get("datapack_id")]
            datapacks += (ids + [None] * len(own))[:len(own)]
        else:
            datapacks += [next((r.get("datapack_id") for r in part if r.get("rep", 1) == old and r.get("datapack_id")), None) for old in own]
    modes = list(dict.fromkeys(r["mode"] for r in rows))
    summary = summarise(rows, modes, rep, generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        **{**meta, "datapack_ids": datapacks})
    out.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--merge", nargs="+", default=[], help="combine result files of separately run repetitions and exit")
    parser.add_argument("--modes", nargs="+", default=["meko", "stuffed", "none"])
    parser.add_argument("--limit", type=int, default=0, help="only the first N incidents")
    parser.add_argument("--datapacks", nargs="*", default=[], help="one freshly seeded Meko datapack id per repetition (default: MEKO_DATAPACK_ID, one repetition)")
    parser.add_argument("--reps", type=int, default=0, help="repetitions (default: one per datapack)")
    parser.add_argument("--scenario", choices=["base", "large"], default="base", help="large adds 108 more runbooks to the knowledge base")
    parser.add_argument("--finalise", choices=["all", "first", "none"], default="first", help="which repetitions also store audit reports in Meko")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    if args.merge:
        target = Path(args.out) if args.out else config.RESULTS / "bench.json"
        summary = merge(args.merge, target if target.is_absolute() else config.ROOT / target)
        print(summary["table_markdown"])
        print("\nreduction:", json.dumps(summary.get("reduction")))
        return

    from .llm import VertexLLM
    from .meko import MekoClient

    incidents = [i for i in world.load_incidents() if not i.get("demo_only")]
    if args.limit:
        incidents = incidents[: args.limit]
    datapacks = args.datapacks or [config.MEKO_DATAPACK_ID]
    reps = args.reps or len(datapacks)
    if "meko" in args.modes and len(datapacks) < reps:
        raise SystemExit("the Meko arm needs one freshly seeded datapack per repetition (--datapacks)")
    from . import haystack

    extra_docs = haystack.distractor_files() if args.scenario == "large" else None
    out = Path(args.out) if args.out else config.RESULTS / ("bench.json" if args.scenario == "base" else "bench-large.json")
    if not out.is_absolute():
        out = config.ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    first_meko = None
    for rep in range(1, reps + 1):
        llm = VertexLLM()
        llm.complete_json("Answer with JSON.", 'Say {"ready": true}')  # sign in before any timing starts
        meko = MekoClient(datapack_id=datapacks[rep - 1]) if "meko" in args.modes else None
        first_meko = first_meko or meko
        print(f"repetition {rep} of {reps}" + (f" (datapack {meko.datapack_id})" if meko else ""), flush=True)
        finalise = args.finalise == "all" or (args.finalise == "first" and rep == 1)
        for row in run_interleaved(args.modes, incidents, llm, meko, finalise, lambda m: print(m, flush=True), extra_docs):
            rows.append({**row, "rep": rep})
        # keep what has been measured so far, in case a later repetition is interrupted
        out.with_suffix(".partial.json").write_text(json.dumps(rows), encoding="utf-8")

    corpus_tokens = None
    if "stuffed" in args.modes:
        from .crew import stuffed_corpus
        corpus_tokens = len(stuffed_corpus([world.history_note(h) for h in world.load_history()], extra_docs)) // 4
    summary = summarise(
        rows, args.modes, reps,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), model=llm.model, reasoning_effort=config.REASONING,
        scenario=args.scenario, incidents=len(incidents), datapack_ids=datapacks[:reps] if "meko" in args.modes else [],
        knowledge_base={"documents": len(world.runbook_files()) + (len(extra_docs) if extra_docs else 0),
                        "runbooks": len(world.ROOT_CAUSES) + (len(haystack.distractor_runbooks()) if extra_docs else 0), "approx_tokens": corpus_tokens},
        price_per_million={"input": config.PRICE_IN, "output": config.PRICE_OUT, "source": config.PRICE_SOURCE},
    )
    out.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    out.with_suffix(".partial.json").unlink(missing_ok=True)
    print("\n" + summary["table_markdown"])
    if summary.get("reduction"):
        print("\nreduction:", json.dumps(summary["reduction"]))
    if first_meko and rows:
        cid = next((r["conversation_id"] for r in rows if r.get("conversation_id")), None)
        if cid:
            from .crew import put_artifact
            try:
                stored = put_artifact(first_meko, cid, out.name, json.dumps(summary), "application/json")
                print("stored in Meko as artifact", stored.get("content_hash"))
            except Exception as failure:
                print("could not store the results in Meko:", failure)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
