# Metrics and method

All numbers on this page are generated from `results/bench.json` by
`python -m blackbox.publish_results`. To reproduce: `python -m blackbox.bench`.

## Result

Same crew, same 12 incidents, `google/gemini-3.5-flash` at temperature 0 (reasoning effort low), one run per incident per arm, measured 2026-12-14.

| Arm | Runs | Total tokens | Tokens / incident | Input tokens / incident | Mean time / incident | Cost | Quality (0-1) | All four right |
|---|---|---|---|---|---|---|---|---|
| With Meko | 12 | 81,326 | 6,777 | 5,541 | 27.04 s | $0.0570 | 1.000 | 12/12 |
| Without Meko (context stuffing) | 12 | 273,418 | 22,785 | 21,049 | 14.22 s | $0.1279 | 1.000 | 12/12 |
| Without any context | 12 | 44,747 | 3,729 | 2,774 | 7.63 s | $0.0386 | 0.917 | 8/12 |

| Arm | Severity | Root cause | Action | Reviewer verdict |
|---|---|---|---|---|
| With Meko | 100% | 100% | 100% | 100% |
| Without Meko (context stuffing) | 100% | 100% | 100% | 100% |
| Without any context | 83% | 100% | 100% | 83% |

With Meko the crew used **3.36x fewer tokens** than context stuffing (70.3% saved; 3.8x on input tokens alone) at a quality of 1.000 against 1.000. It was slower per incident (27.04 s against 14.22 s) because every Meko call is counted in the time (medians: 18.94 s and 13.04 s). Without any context the crew scored 0.917.

## What was run

- **Task**: the full crew (triage, fixer, reviewer, outcome) on the 12 incidents in `data/incidents.json`, in order.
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
- **Runs**: 12 per arm (the theme asks for at least 10), one run per incident, temperature 0.
- **Model**: `google/gemini-3.5-flash` on Vertex AI, reasoning effort `low`, output capped at 4,000 tokens.
- **Meko**: the hosted MCP endpoint, free tier, datapack `c13f8a8a-4bf8-4b08-89a6-8a3d98efa07a`, seeded by `python -m blackbox.seed`.

## How each column is measured

- **Tokens**: the `usage` figures returned by the model for each call (prompt tokens; output tokens including the
  model's reasoning tokens), summed over the three model calls of an incident. Tokens spent inside Meko (embedding,
  reranking, memory extraction) are not visible to a client and are not counted.
- **Time**: wall-clock seconds for the whole incident. For the Meko arm this includes creating the conversation,
  three context searches, four trace writes, three token-usage writes and one memory write. Writing the audit report
  happens after the clock stops. Model calls that hung past 45 seconds and were retried are left out of the time and
  reported apart (seconds lost per arm: With Meko 0.0, Context stuffing 90.1, No context 0.0).
- **Cost**: tokens times $0.3 per million input and $2.5 per million
  output tokens. These two prices are placeholders set in `.env` (I could not confirm the list price of this model);
  the ratio between arms does not depend much on them, the absolute dollars do.
- **Quality**: four checks per incident against the answer key in `data/incidents.json`, one point each: severity,
  root cause, action, reviewer verdict. The score is the share of checks passed. "All four right" counts incidents
  with a perfect score. Scoring is exact string match on catalogue keys, done by code (`bench.score`), no model judge.

## Per incident

| Incident | Answer key (severity, cause, action, verdict) | With Meko: tokens | Context stuffing: tokens | No context: tokens | With Meko: right | Context stuffing: right | No context: right |
|---|---|---|---|---|---|---|---|
| INC-201 | SEV2, redis_pool_exhaustion, raise_redis_pool, approve | 8,627 | 21,503 | 3,817 | 4/4 | 4/4 | 3/4 |
| INC-202 | SEV2, queue_backlog, scale_out_workers, approve | 7,707 | 21,701 | 3,690 | 4/4 | 4/4 | 4/4 |
| INC-203 | SEV1, primary_disk_latency, failover_replica, approve | 6,930 | 22,169 | 3,790 | 4/4 | 4/4 | 3/4 |
| INC-204 | SEV2, bad_deploy, rollback_deploy, escalate | 6,979 | 23,596 | 3,791 | 4/4 | 4/4 | 3/4 |
| INC-205 | SEV3, upstream_rate_limit, throttle_sync, approve | 5,739 | 22,343 | 3,715 | 4/4 | 4/4 | 4/4 |
| INC-206 | SEV2, index_corruption, rebuild_index, approve | 5,521 | 22,593 | 3,755 | 4/4 | 4/4 | 4/4 |
| INC-207 | SEV3, memory_leak, restart_service, approve | 6,076 | 22,846 | 3,649 | 4/4 | 4/4 | 4/4 |
| INC-208 | SEV2, redis_pool_exhaustion, raise_redis_pool, escalate | 8,685 | 23,685 | 3,982 | 4/4 | 4/4 | 3/4 |
| INC-209 | SEV1, psp_outage, enable_psp_fallback, approve | 6,069 | 22,785 | 3,698 | 4/4 | 4/4 | 4/4 |
| INC-210 | SEV1, cert_expiry, rotate_certificate, approve | 5,938 | 23,378 | 3,576 | 4/4 | 4/4 | 4/4 |
| INC-211 | SEV2, cache_stampede, enable_request_coalescing, approve | 6,281 | 23,412 | 3,660 | 4/4 | 4/4 | 4/4 |
| INC-212 | SEV3, bad_deploy, rollback_deploy, approve | 6,774 | 23,407 | 3,624 | 4/4 | 4/4 | 4/4 |

## Every miss

- INC-201, No context: severity was `SEV1`, answer key says `SEV2`
- INC-203, No context: verdict was `escalate`, answer key says `approve`
- INC-204, No context: verdict was `approve`, answer key says `escalate`
- INC-208, No context: severity was `SEV1`, answer key says `SEV2`

## Limits you should know about

- **The task does not separate the two context arms on quality.** When both score the same, what this shows is the
  token cost of reaching that quality, not that one way of supplying context decides better than the other.
- **Small sample.** 12 incidents, one run each. A difference of one incident moves an arm's quality by
  about 0.021 per check. Do not read small quality gaps as real.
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
