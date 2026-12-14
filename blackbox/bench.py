"""Measure the same crew on the same incidents with and without Meko.

    python -m blackbox.bench                      # all three arms, all incidents
    python -m blackbox.bench --modes meko stuffed --limit 3

Arms:
  meko     context comes from Meko's context_search; lessons are written to Meko
  stuffed  every runbook, the policy and all history are pasted into each prompt
  none     no runbooks, policy or history at all

Quality is scored against the ground truth in data/incidents.json: one point
each for the right severity, root cause, action and reviewer verdict.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from datetime import datetime, timezone

from . import config, trace, world
from .crew import Crew

CHECKS = ("severity", "root_cause", "action", "verdict")


def score(decisions: dict, truth: dict) -> dict:
    checks = {key: decisions.get(key) == truth[key] for key in CHECKS}
    return {"checks": checks, "score": sum(checks.values()) / len(CHECKS)}


def cost_usd(tokens: dict) -> float:
    return tokens["input"] / 1e6 * config.PRICE_IN + tokens["output"] / 1e6 * config.PRICE_OUT


def run_one(crew: Crew, mode: str, incident: dict, llm, meko=None, finalise: bool = True, log=print) -> dict:
    started = time.perf_counter()
    stalled_before = getattr(llm, "stalled_ms", 0)
    try:
        result = crew.run(incident)
        error = result.error
    except Exception as failure:  # one failed run must not stop the benchmark
        result, error = None, f"{type(failure).__name__}: {failure}"
    # time lost to model calls that hung and were retried is reported apart, not as latency
    stalled = (getattr(llm, "stalled_ms", 0) - stalled_before) / 1000
    wall = time.perf_counter() - started - stalled
    if result is None:
        log(f"  {mode:8} {incident['id']} ERROR {error}")
        return {"incident": incident["id"], "mode": mode, "error": error, "wall_s": round(wall, 2), "stalled_s": round(stalled, 1),
                "tokens": {"input": 0, "output": 0, "total": 0}, "decisions": {}, "truth": incident["truth"],
                **score({}, incident["truth"])}
    totals = result.totals()
    row = {
        "incident": incident["id"], "mode": mode, "status": result.status, "error": error,
        "conversation_id": result.conversation_id, "decisions": result.decisions, "truth": incident["truth"],
        "tokens": totals["tokens"], "llm_calls": totals["llm_calls"], "wall_s": round(wall, 2), "stalled_s": round(stalled, 1),
        "model_s": round(sum(s.get("latency_ms", {}).get("llm", 0) for s in result.steps) / 1000, 2),
        "context_items": sum(len(s.get("retrievals", [])) for s in result.steps),
        "cost_usd": round(cost_usd(totals["tokens"]), 6),
        **score(result.decisions, incident["truth"]),
    }
    log(f"  {mode:8} {incident['id']} score {row['score']:.2f} tokens {row['tokens']['total']:>6} wall {row['wall_s']:>5.1f}s "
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


def run_interleaved(modes: list[str], incidents: list[dict], llm, meko=None, finalise: bool = True, log=print) -> list[dict]:
    """Each incident goes through every arm before the next incident starts, so a slow
    spell at the model provider touches all arms alike. Each arm keeps its own crew,
    and so its own accumulating history."""
    crews = {mode: Crew(llm, meko if mode == "meko" else None, mode) for mode in modes}
    rows = []
    for incident in incidents:
        for mode in modes:
            rows.append(run_one(crews[mode], mode, incident, llm, meko, finalise, log))
    return rows


def aggregate(rows: list[dict]) -> dict:
    ok = [r for r in rows if not r.get("error")]
    n = len(rows)
    total = sum(r["tokens"]["total"] for r in rows)
    return {
        "runs": n,
        "errors": n - len(ok),
        "total_tokens": total,
        "input_tokens": sum(r["tokens"]["input"] for r in rows),
        "output_tokens": sum(r["tokens"]["output"] for r in rows),
        "tokens_per_incident": round(total / n) if n else 0,
        "input_tokens_per_incident": round(sum(r["tokens"]["input"] for r in rows) / n) if n else 0,
        "mean_wall_s": round(statistics.mean(r["wall_s"] for r in rows), 2) if n else 0,
        "mean_model_s": round(statistics.mean(r.get("model_s", 0) for r in rows), 2) if n else 0,
        "median_wall_s": round(statistics.median(r["wall_s"] for r in rows), 2) if n else 0,
        "cost_usd": round(sum(r.get("cost_usd", 0) for r in rows), 4),
        "stalled_s": round(sum(r.get("stalled_s", 0) for r in rows), 1),
        "quality": round(statistics.mean(r["score"] for r in rows), 3) if n else 0,
        "accuracy": {c: round(sum(r["checks"][c] for r in rows) / n, 3) if n else 0 for c in CHECKS},
        "all_four_right": sum(1 for r in rows if r["score"] == 1.0),
    }


def markdown_table(summary: dict) -> str:
    arms = summary["arms"]
    names = {"meko": "With Meko", "stuffed": "Without Meko (context stuffing)", "none": "Without any context"}
    lines = ["| Arm | Runs | Total tokens | Tokens / incident | Input tokens / incident | Mean time / incident | Cost | Quality (0-1) | All four right |",
             "|---|---|---|---|---|---|---|---|---|"]
    for mode, agg in arms.items():
        lines.append(f"| {names.get(mode, mode)} | {agg['runs']} | {agg['total_tokens']:,} | {agg['tokens_per_incident']:,} | "
                     f"{agg['input_tokens_per_incident']:,} | {agg['mean_wall_s']} s | ${agg['cost_usd']:.4f} | {agg['quality']:.3f} | "
                     f"{agg['all_four_right']}/{agg['runs']} |")
    lines += ["", "| Arm | Severity | Root cause | Action | Reviewer verdict |", "|---|---|---|---|---|"]
    for mode, agg in arms.items():
        acc = agg["accuracy"]
        lines.append(f"| {names.get(mode, mode)} | {acc['severity']:.0%} | {acc['root_cause']:.0%} | {acc['action']:.0%} | {acc['verdict']:.0%} |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modes", nargs="+", default=["meko", "stuffed", "none"])
    parser.add_argument("--limit", type=int, default=0, help="only the first N incidents")
    parser.add_argument("--datapack", default="", help="Meko datapack id for the meko arm (default: MEKO_DATAPACK_ID)")
    parser.add_argument("--out", default=str(config.RESULTS / "bench.json"))
    args = parser.parse_args()

    from .llm import VertexLLM
    from .meko import MekoClient

    llm = VertexLLM()
    llm.complete_json("Answer with JSON.", 'Say {"ready": true}')  # sign in before any timing starts
    incidents = world.load_incidents()
    if args.limit:
        incidents = incidents[: args.limit]
    meko = MekoClient(datapack_id=args.datapack or None) if "meko" in args.modes else None

    rows = run_interleaved(args.modes, incidents, llm, meko)

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": llm.model,
        "reasoning_effort": config.REASONING,
        "incidents": len(incidents),
        "datapack_id": meko.datapack_id if meko else None,
        "price_per_million": {"input": config.PRICE_IN, "output": config.PRICE_OUT},
        "arms": {mode: aggregate([r for r in rows if r["mode"] == mode]) for mode in args.modes},
        "rows": rows,
    }
    arms = summary["arms"]
    if "meko" in arms and "stuffed" in arms and arms["meko"]["total_tokens"]:
        summary["reduction"] = {
            "total_tokens_factor": round(arms["stuffed"]["total_tokens"] / arms["meko"]["total_tokens"], 2),
            "input_tokens_factor": round(arms["stuffed"]["input_tokens"] / max(1, arms["meko"]["input_tokens"]), 2),
            "total_tokens_saved_pct": round(100 * (1 - arms["meko"]["total_tokens"] / arms["stuffed"]["total_tokens"]), 1),
            "quality_delta": round(arms["meko"]["quality"] - arms["stuffed"]["quality"], 3),
        }
    table = markdown_table(summary)
    summary["table_markdown"] = table
    out = config.ROOT / args.out if not args.out.startswith(("/", "C:", "c:")) else __import__("pathlib").Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print("\n" + table)
    if summary.get("reduction"):
        print("\nreduction:", json.dumps(summary["reduction"]))
    if meko and rows:
        cid = next((r["conversation_id"] for r in rows if r.get("conversation_id")), None)
        if cid:
            from .crew import put_artifact
            stored = put_artifact(meko, cid, "benchmark-results.json", json.dumps(summary), "application/json")
            print("stored in Meko as artifact", stored.get("content_hash"))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
