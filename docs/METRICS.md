# Metrics and method

All numbers on this page are generated from the files in `results/` by
`python -m blackbox.publish_results`. To reproduce: seed one datapack per repetition
(`python -m blackbox.seed --name ...`) and run `python -m blackbox.bench --datapacks ID1 ID2 ID3`.
The repetitions reported here were run as separate processes, one datapack each, and combined with
`python -m blackbox.bench --merge results/repetitions/rep1-rows.json results/repetitions/rep2.json results/repetitions/rep3.json`;
`results/bench.json` holds every run, row by row.

## Result

Same crew, same 12 incidents, `google/gemini-3.5-flash` at temperature 0 (reasoning effort low), 3 repetitions, so 36 runs per arm, measured 2026-12-14.

| Arm | Runs | Tokens / incident, mean ± sd across repetitions (min to max) | Time / incident (s) | Cost / incident (USD) | Quality (0-1) | Incidents with all four right |
|---|---|---|---|---|---|---|
| With Meko | 36 | 6,424 ± 50 (6,383 to 6,480) | 23.1 ± 3.0 (20.5 to 26.4) | 0.0192 ± 0.0003 (0.0189 to 0.0195) | 0.986 ± 0.012 (0.979 to 1.000) | 34/36 (12, 11, 11 of 12 per repetition) |
| Without Meko (context stuffing) | 36 | 22,677 ± 29 (22,658 to 22,710) | 23.8 ± 4.5 (19.1 to 28.0) | 0.0459 ± 0.0003 (0.0456 to 0.0462) | 1.000 ± 0.000 (1.000 to 1.000) | 36/36 (12, 12, 12 of 12 per repetition) |
| Without any context | 36 | 3,739 ± 4 (3,736 to 3,744) | 9.6 ± 2.5 (7.9 to 12.5) | 0.0128 ± 0.0000 (0.0128 to 0.0129) | 0.917 ± 0.000 (0.917 to 0.917) | 24/36 (8, 8, 8 of 12 per repetition) |

| Arm | Severity | Root cause | Action | Reviewer verdict | Failed runs |
|---|---|---|---|---|---|
| With Meko | 94% | 100% | 100% | 100% | 0 |
| Without Meko (context stuffing) | 100% | 100% | 100% | 100% | 0 |
| Without any context | 86% | 100% | 100% | 81% | 0 |

With Meko the crew used **3.53x fewer tokens** than context stuffing (per repetition: 3.50x to 3.56x): 6,424 against 22,677 tokens per incident, 71.7% saved, and 2.39x cheaper at list price ($0.0192 against $0.0459 per incident). Quality was 0.986 with Meko and 1.000 with stuffing (34/36 and 36/36 runs with all four decisions right). Time per incident was about the same: 23.11 s against 23.83 s per incident on average (medians 19.95 s and 20.09 s). Every Meko call is counted in the Meko arm's time; the larger prompts of the stuffing arm cost it about as much. With no context at all the crew scored 0.917 (24/36 runs fully right).

### Each repetition

| Repetition | Arm | Total tokens | Tokens / incident | Mean time / incident | Quality | All four right | Reduction vs stuffing |
|---|---|---|---|---|---|---|---|
| 1 | With Meko | 76,594 | 6,383 | 22.39 s | 1.000 | 12/12 | 3.56x |
| 1 | Context stuffing | 272,514 | 22,710 | 27.98 s | 1.000 | 12/12 |  |
| 1 | No context | 44,845 | 3,737 | 12.5 s | 0.917 | 8/12 |  |
| 2 | With Meko | 77,766 | 6,480 | 20.54 s | 0.979 | 11/12 | 3.50x |
| 2 | Context stuffing | 271,959 | 22,663 | 19.12 s | 1.000 | 12/12 |  |
| 2 | No context | 44,926 | 3,744 | 7.87 s | 0.917 | 8/12 |  |
| 3 | With Meko | 76,910 | 6,409 | 26.41 s | 0.979 | 11/12 | 3.54x |
| 3 | Context stuffing | 271,900 | 22,658 | 24.37 s | 1.000 | 12/12 |  |
| 3 | No context | 44,830 | 3,736 | 8.45 s | 0.917 | 8/12 |  |

## What was run

- **Task**: the full crew (triage, fixer, reviewer, outcome) on the 12 incidents in `data/incidents.json`, in order.
  Two further incidents in that file are marked `demo_only`; they are used for the live demo and are not part of any benchmark.
- **Arms** (only the source of context differs; system prompts, tools, model and settings are identical):
  - **With Meko**: before each decision the agent calls Meko's `context_search` once and receives at most five
    knowledge-base passages and four memories. After each incident the reviewer's lesson is written to Meko memory,
    so later incidents can retrieve it.
  - **Context stuffing**: each agent's prompt contains every runbook, the policy and every past-incident note, plus
    the lessons accumulated from earlier incidents in the same repetition. This is the usual way to give agents shared
    context without a context engine. The corpus is pasted once per prompt, not once per earlier agent.
  - **No context**: only the alert, the tool results and the handoff.
- **Repetitions**: 3. A repetition is all 12 incidents through all arms. Each repetition of the
  Meko arm ran in its own freshly seeded datapack, so nothing learned in one repetition could reach another.
- **Order**: within a repetition, each incident goes through all arms before the next incident starts, so a slow
  spell at the model provider touches the arms alike. The repetitions themselves ran two at a time, as separate
  processes (repetition 1 next to the larger-knowledge-base run below, then repetitions 2 and 3 together). Sharing the
  model's and Meko's request limits that way can slow calls down; it does not change what is counted in tokens.
- **One code difference between repetitions**: repetition 1 ran before the crew began writing an "about to apply"
  record to the trace ahead of each approved action; repetitions 2 and 3 include that one extra Meko write per approved
  incident. It adds a write to the Meko arm's time. I checked whether it reached any agent's context: of the 28
  earlier-conversation items the agents retrieved in repetitions 2 and 3, none was such a record.
- **Model**: `google/gemini-3.5-flash` on Vertex AI, temperature 0, reasoning effort `low`, output capped at 4,000 tokens.
- **Meko**: the hosted MCP endpoint, free tier. Datapacks: `e483c133-128e-4f21-bda7-034d7e4c1250`, `1be5e80c-7610-4d88-a109-976700a59e25`, `07d21d17-1334-4ef8-a219-0906b591c8e8`.
  The first of these is also the datapack the live demo and the hosted copy read; the two demo-only incidents were run
  in it after the benchmark had finished.

## How each column is measured

- **Tokens**: the `usage` figures returned by the model for each call (prompt tokens; output tokens including the
  model's reasoning tokens), summed over the three model calls of an incident. Tokens spent inside Meko (embedding,
  reranking, memory extraction) are not visible to a client and are not counted.
- **Spread**: for each arm the per-repetition figure is computed first; the table gives the mean, the standard
  deviation and the lowest and highest of those 3 figures.
- **Time**: wall-clock seconds for the whole incident. For the Meko arm this includes creating the conversation,
  three context searches, four trace writes, three token-usage writes and one memory write. Writing the audit report
  happens after the clock stops. Two kinds of waiting are left out of the time and reported here instead: model calls
  that hung past 45 seconds and were retried, and waits imposed by Meko's per-key request limit
  (With Meko: 0.0 s hung, 0.0 s rate-limited; Context stuffing: 271.1 s hung, 0.0 s rate-limited; No context: 0.0 s hung, 0.0 s rate-limited).
- **Cost**: tokens times Google's list price for this model on the global endpoint, standard tier:
  $1.5 per million input tokens and $9.0 per million output tokens (response and reasoning).
  Source: https://cloud.google.com/model-garden/pricing (Gemini 3.5 Flash, standard, global; read 14 Dec 2026); the Vertex AI pricing address, https://cloud.google.com/vertex-ai/generative-ai/pricing,
  redirects to that page. (Outside the global endpoint the same page lists $1.65 and $9.90.) No caching discount is applied: the usage the API returned has no cached-token count, and in a check on
  14 Dec 2026 the same stuffed prompt sent three times in a row came back each time as 6,554 prompt tokens with no
  cached tokens reported. With
  explicit context caching the stuffing arm's input would cost less ($0.15 per million cached tokens on the same page);
  that was not measured.
- **Quality**: four checks per incident against the answer key in `data/incidents.json`, one point each: severity,
  root cause, action, reviewer verdict. The score is the share of checks passed. "All four right" counts runs
  with a perfect score. Scoring is exact string match on catalogue keys, done by code (`bench.score`), no model judge.

## Per incident

Tokens are the mean of the 3 runs, with the lowest and highest in brackets.

| Incident | Answer key (severity, cause, action, verdict) | With Meko: tokens | Context stuffing: tokens | No context: tokens | With Meko: fully right | Context stuffing: fully right | No context: fully right |
|---|---|---|---|---|---|---|---|
| INC-201 | SEV2, redis_pool_exhaustion, raise_redis_pool, approve | 7,170 (6,865 to 7,338) | 21,789 (21,690 to 21,988) | 3,692 (3,661 to 3,720) | 3/3 | 3/3 | 0/3 |
| INC-202 | SEV2, queue_backlog, scale_out_workers, approve | 5,728 (5,455 to 5,880) | 21,388 (21,337 to 21,420) | 3,684 (3,676 to 3,688) | 1/3 | 3/3 | 3/3 |
| INC-203 | SEV1, primary_disk_latency, failover_replica, approve | 6,622 (6,265 to 6,997) | 22,185 (22,151 to 22,214) | 3,830 (3,815 to 3,845) | 3/3 | 3/3 | 0/3 |
| INC-204 | SEV2, bad_deploy, rollback_deploy, escalate | 6,657 (6,511 to 6,833) | 22,943 (22,779 to 23,068) | 3,833 (3,789 to 3,919) | 3/3 | 3/3 | 0/3 |
| INC-205 | SEV3, upstream_rate_limit, throttle_sync, approve | 5,755 (5,745 to 5,774) | 22,159 (21,925 to 22,513) | 3,740 (3,647 to 3,828) | 3/3 | 3/3 | 3/3 |
| INC-206 | SEV2, index_corruption, rebuild_index, approve | 5,583 (5,559 to 5,604) | 22,912 (22,808 to 23,069) | 3,814 (3,793 to 3,830) | 3/3 | 3/3 | 3/3 |
| INC-207 | SEV3, memory_leak, restart_service, approve | 6,443 (6,008 to 6,980) | 22,489 (22,472 to 22,502) | 3,641 (3,622 to 3,650) | 3/3 | 3/3 | 3/3 |
| INC-208 | SEV2, redis_pool_exhaustion, raise_redis_pool, escalate | 7,992 (7,872 to 8,192) | 23,222 (23,162 to 23,257) | 3,946 (3,881 to 4,041) | 3/3 | 3/3 | 0/3 |
| INC-209 | SEV1, psp_outage, enable_psp_fallback, approve | 6,222 (6,069 to 6,302) | 23,058 (22,734 to 23,273) | 3,739 (3,698 to 3,796) | 3/3 | 3/3 | 3/3 |
| INC-210 | SEV1, cert_expiry, rotate_certificate, approve | 5,721 (5,697 to 5,755) | 23,003 (22,646 to 23,260) | 3,593 (3,591 to 3,597) | 3/3 | 3/3 | 3/3 |
| INC-211 | SEV2, cache_stampede, enable_request_coalescing, approve | 6,269 (6,093 to 6,363) | 23,456 (23,335 to 23,540) | 3,700 (3,677 to 3,730) | 3/3 | 3/3 | 3/3 |
| INC-212 | SEV3, bad_deploy, rollback_deploy, approve | 6,928 (6,757 to 7,057) | 23,520 (23,211 to 23,683) | 3,656 (3,583 to 3,760) | 3/3 | 3/3 | 3/3 |

## Every miss

- INC-201, No context: severity was `SEV1`, answer key says `SEV2` (3 of 3 runs)
- INC-202, With Meko: severity was `SEV3`, answer key says `SEV2` (2 of 3 runs)
- INC-203, No context: verdict was `escalate`, answer key says `approve` (3 of 3 runs)
- INC-204, No context: verdict was `approve`, answer key says `escalate` (3 of 3 runs)
- INC-208, No context: severity was `SEV1`, answer key says `SEV2` (2 of 3 runs)
- INC-208, No context: verdict was `approve`, answer key says `escalate` (1 of 3 runs)

## A harder case: a knowledge base too big to paste cheaply

The same 12 incidents with 108 more runbooks in the knowledge base: runbooks for other services, several about failures that look like the real ones. That is 118 runbooks, about 46,878 tokens, 8 times the base knowledge base. One run per incident per arm.

| Arm | Runs | Tokens / incident, one repetition | Time / incident (s) | Cost / incident (USD) | Quality (0-1) | Incidents with all four right |
|---|---|---|---|---|---|---|
| With Meko | 12 | 6,360 | 27.8 | 0.0188 | 0.938 | 9/12 |
| Without Meko (context stuffing) | 12 | 139,506 | 24.7 | 0.2261 | 1.000 | 12/12 |

| Arm | Severity | Root cause | Action | Reviewer verdict | Failed runs |
|---|---|---|---|---|---|
| With Meko | 75% | 100% | 100% | 100% | 0 |
| Without Meko (context stuffing) | 100% | 100% | 100% | 100% | 0 |

Stuffing still fits in the model's context window at this size, and it used **21.94x more tokens** than the Meko arm (139,506 against 6,360 per incident; $0.226 against $0.019 at list price). Quality was 0.938 with Meko and 1.000 with stuffing (9/12 and 12/12 incidents with all four decisions right). Meko was slower: 27.8 s against 24.71 s per incident on average (medians 21.81 s and 20.27 s), because every Meko call is counted in the time.

How this was built: `blackbox/haystack.py` generates the extra runbooks deterministically, in the same format as the
real ones, for 36 other services and 16 other failure modes. None of them is the right answer for any benchmark
incident; several are deliberately close (a database connection pool on another service, a TLS failure that is not an
expiry, a backlog caused by a crash loop). Both arms face the same documents: the stuffing arm gets them all in every
prompt, the Meko arm's datapack has them indexed next to the real ones. Run it with
`python -m blackbox.seed --name NAME --large` and `python -m blackbox.bench --scenario large --modes meko stuffed --datapacks ID`.

Misses in this run:

- INC-201, With Meko: severity was `SEV1`, answer key says `SEV2` (1 of 1 run)
- INC-202, With Meko: severity was `SEV3`, answer key says `SEV2` (1 of 1 run)
- INC-208, With Meko: severity was `SEV1`, answer key says `SEV2` (1 of 1 run)

All 3 of the Meko arm's misses here are severity ratings. I compared two of them (INC-201 and INC-202) item by item
with the first repetition of the base benchmark, where the same incidents were rated correctly: the triage agent had
retrieved the same knowledge-base passages and the same memories, with the same scores, both times. So these misses
are the model answering a borderline severity question differently on identical context, not retrieval being drowned
by the extra runbooks. The base benchmark shows the same weakness at a lower rate (2 severity misses in
36 Meko runs). The stuffing arm, whose prompt always contains the whole policy and every past
incident's severity, made none in either experiment. That is a real advantage of stuffing on this task, and the
plain fix on the retrieval side (always fetch the severity section of the policy for triage) was not applied after
seeing these results.


What this does and does not show: the token gap grows roughly in step with the size of the knowledge base, because
stuffing pays for all of it on every call and retrieval does not. It is one run per incident, so the quality figures
here are a single sample. A knowledge base larger than the model's context window, where stuffing cannot run at all,
was not tested.

## History
### 2026-12-14-single-run.json

The first measurement: one run per incident per arm, on 2026-12-14, before the repeated benchmark above
replaced it. Kept as it was reported at the time. Its cost column used placeholder prices ($0.30 and $2.50 per million
tokens, which are a different model's prices) and should be ignored.

| Arm | Runs | Tokens / incident | Median time / incident | Quality | All four right |
|---|---|---|---|---|---|
| With Meko | 12 | 6,777 | 18.94 s | 1.000 | 12/12 |
| Without Meko (context stuffing) | 12 | 22,785 | 13.04 s | 1.000 | 12/12 |
| Without any context | 12 | 3,729 | 6.61 s | 0.917 | 8/12 |

Reduction against stuffing in that run: 3.36x.

## Limits you should know about

- **The base task does not separate the two context arms on quality.** When both score about the same, what this shows
  is the token cost of reaching that quality, not that one way of supplying context decides better than the other.
- **Still a small sample.** 12 incidents, 3 repetitions. At temperature 0 the repetitions are
  not independent draws of a random variable: they differ through the model's residual nondeterminism and through
  what the crew wrote to memory earlier in the same repetition. The spread reported is the spread of these runs, not
  a confidence interval.
- **Synthetic data, written by the same person who wrote the answer key.** The incidents were designed so that the
  right answer needs the runbooks or the policy (a tier 0 database that must not be restarted, a change freeze,
  a fix that looks right and is wrong). A no-context agent can still guess several of them from the alert alone.
- **One answer-key label was changed after a trial run on three incidents**: INC-202 (late order-confirmation emails)
  from SEV3 to SEV2, because the written severity definitions make SEV2 the better reading; INC-205's alert text was
  reworded to make its SEV3 label unambiguous. Both changes were made before any run reported on this page.
  This matters for reading the result. Of the Meko arm's 2 imperfect runs in the repeated benchmark, 2 are on INC-202, where it answered SEV3, the original label (it gave the same answer in the larger-knowledge-base run: SEV3). The stuffing arm answered SEV2 on INC-202 every time, so under the original key it would have missed that incident in all 3 runs and the Meko arm in 1. I still think SEV2 is the right reading of the written definitions, since customers were waiting for order confirmations, but the small quality gap between Meko and stuffing in the base benchmark rests on that one judgement. The Meko triage agent's retrieved context for INC-202 was the same in all three repetitions (the same passages and memories, with the same scores, read back from the stored traces); it answered SEV2, SEV3, SEV3 on it.
- **Latency depends on the day, and the latency comparison is not stable.** Model latency varied a lot while this was
  built. Interleaving the arms keeps each comparison fair, but the first single run had the Meko arm clearly slower
  (medians 18.9 s against 13.0 s) and the repeated run has the two about level, with the stuffing arm also losing more
  time to hung model calls (left out of the figures above). Do not read a latency advantage either way from this.
- **Not a test of Meko's "15x" figure.** That figure is about larger shared contexts than the base knowledge base here.
