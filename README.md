# Blackbox

**Why did the agent do that? Answered from the Meko trace, in under two minutes.**

Blackbox is an incident-response crew of three AI agents (triage, fixer,
reviewer) that makes real decisions: how severe an incident is, what caused
it, which action fixes it, and whether the crew may apply that action or must
hand it to a human. Every turn of every agent is written to
[Meko](https://mekodata.ai) with its reasoning, the context it retrieved, the
tool calls, the token counts and the timings. From that trace alone Blackbox
can:

- **show** a decision as a timeline and **replay** it step by step,
- **explain** it in plain language for someone who has never seen the system,
- **audit** it: a report generated from trace data and stored back in Meko,
- **resume** a workflow that crashed half way, without repeating finished steps
  and without applying a fix twice,
- **measure** what shared context is worth: the same crew with Meko, with
  context stuffing, and with no context.

Built for [ContextCon: Remember Everything](https://www.hackerearth.com/challenges/hackathon/contextcon-remember-everything/),
theme 7, **Best auditability: Show Your Work**. The token benchmark follows the
method of theme 8.

- Demo video (4 min 23 s): https://youtu.be/ov98FK7Ko_g (also on https://bhavishyajain545.github.io/blackbox-meko/video.html;
  the file is `demo/out/blackbox-demo.mp4`)
- Presentation: [docs/Blackbox-ContextCon.pdf](docs/Blackbox-ContextCon.pdf)
- Read-only hosted copy of the UI (recorded from Meko): https://bhavishyajain545.github.io/blackbox-meko/

![Decision timeline](docs/img/timeline.png)

## What it does with Meko

One MCP endpoint, used for everything (details in [docs/MEKO_USAGE.md](docs/MEKO_USAGE.md)):

| | |
|---|---|
| **Conversations** | one per incident, one message per agent turn, with `reasoning`, `plan` and structured evidence |
| **Decision traces** | `track_token_usage` ties model tokens to each turn; the UI, report and resume are rebuilt from `conversation_get` |
| **Knowledge base** | 10 runbooks and the change policy, uploaded and indexed |
| **Memory** | past-incident notes, plus a lesson the reviewer writes after every incident; another agent retrieves it next time, with its author shown |
| **Collective memory** | a person approves a lesson for the whole team (`memory_promote`); on later incidents the crew retrieves it, marked as collective memory, with the agent that wrote it |
| **Artifacts** | each audit report and the benchmark results |
| **Self-learning** | Meko's own report of which crew searches matched weakly |

The app has no database of its own. Delete its process, start it again, and
the decision list is read back from Meko.

## Results

<!-- RESULTS -->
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

**A harder case, reported separately.** The same 12 incidents with 108 more runbooks in the knowledge base: runbooks for other services, several about failures that look like the real ones. That is 118 runbooks, about 46,878 tokens, 8 times the base knowledge base. One run per incident per arm.

| Arm | Runs | Tokens / incident, one repetition | Time / incident (s) | Cost / incident (USD) | Quality (0-1) | Incidents with all four right |
|---|---|---|---|---|---|---|
| With Meko | 12 | 6,360 | 27.8 | 0.0188 | 0.938 | 9/12 |
| Without Meko (context stuffing) | 12 | 139,506 | 24.7 | 0.2261 | 1.000 | 12/12 |

| Arm | Severity | Root cause | Action | Reviewer verdict | Failed runs |
|---|---|---|---|---|---|
| With Meko | 75% | 100% | 100% | 100% | 0 |
| Without Meko (context stuffing) | 100% | 100% | 100% | 100% | 0 |

Stuffing still fits in the model's context window at this size, and it used **21.94x more tokens** than the Meko arm (139,506 against 6,360 per incident; $0.226 against $0.019 at list price). Quality was 0.938 with Meko and 1.000 with stuffing (9/12 and 12/12 incidents with all four decisions right). Meko was slower: 27.8 s against 24.71 s per incident on average (medians 21.81 s and 20.27 s), because every Meko call is counted in the time.
<!-- /RESULTS -->

Method, answer key, limits and the full per-incident table: [docs/METRICS.md](docs/METRICS.md).

## Run it

You need Python 3.11+ and Node 20+.

```bash
git clone https://github.com/bhavishyajain545/blackbox-meko.git
cd blackbox-meko
pip install -r requirements.txt
cd web && npm install && npm run build && cd ..
```

### Try it with no accounts (offline stand-in)

```bash
BLACKBOX_FAKE=1 python -m uvicorn blackbox.server:app --port 8765
# PowerShell:  $env:BLACKBOX_FAKE = "1"; python -m uvicorn blackbox.server:app --port 8765
```

Open http://127.0.0.1:8765. This uses an in-memory stand-in for Meko and a
scripted model, and the page header says so. It shows the UI and the resume
flow; it does not show Meko's retrieval.

### Run it on Meko with a real model

1. Create a free Meko account at https://cloud.mekodata.ai and generate an API
   key (Settings, Security).
2. Copy `.env.example` to `.env` and set `MEKO_API_KEY`.
3. Model: the default is Gemini on Vertex AI. Run
   `gcloud auth application-default login` and set `GCP_PROJECT` in `.env`.
   Any OpenAI-compatible chat endpoint works instead: set `BLACKBOX_LLM_URL`,
   `BLACKBOX_LLM_KEY` and `BLACKBOX_MODEL`.
4. Create and fill the datapack (about two minutes; uploads the runbooks and
   policy to the knowledge base and stores the past-incident memories):

   ```bash
   python -m blackbox.seed --name blackbox-crew
   ```

   Put the printed `MEKO_DATAPACK_ID=...` line in `.env`.
5. Start the app and open http://127.0.0.1:8765:

   ```bash
   python -m uvicorn blackbox.server:app --port 8765
   ```

   Pick an incident on the left and press **Run**. To see resume, choose
   "Crash before the reviewer", run, then press **Resume from trace**.

### Benchmark

```bash
# one freshly seeded datapack per repetition, so repetitions cannot learn from each other
python -m blackbox.seed --name bench-r1      # prints MEKO_DATAPACK_ID=...
python -m blackbox.seed --name bench-r2
python -m blackbox.seed --name bench-r3
python -m blackbox.bench --datapacks ID1 ID2 ID3        # 12 incidents x 3 arms x 3 repetitions, about 45 minutes

# the larger knowledge base (108 extra runbooks), reported separately
python -m blackbox.seed --name bench-large --large
python -m blackbox.bench --scenario large --modes meko stuffed --datapacks ID

python -m blackbox.publish_results           # writes the numbers into README.md and docs/METRICS.md
```

Results go to `results/bench.json` and `results/bench-large.json`; the Token benchmark tab shows them.
At Google's list price the three repetitions cost about 3 US dollars in model calls and the larger
knowledge base about 3 more, nearly all of it the stuffing arm.

### Tests

```bash
python -m playwright install chromium     # once
python -m pytest -q                       # unit, API and browser tests; no accounts needed
```

These use an in-memory stand-in for Meko and a scripted model. One more set of browser tests runs the
built UI against your real Meko datapack. It only reads (it checks at the end that the datapack's
counters did not move), and it is skipped unless you ask for it, so it stays out of CI:

```bash
BLACKBOX_LIVE=1 python -m pytest tests/live -q
# PowerShell:  $env:BLACKBOX_LIVE = "1"; python -m pytest tests/live -q
```

It needs `MEKO_API_KEY` and `MEKO_DATAPACK_ID` in `.env`, pointing at a datapack that already holds
incident traces. It compares what is on screen with what Meko returns over MCP, turn by turn, and
checks that a second, brand new server process shows the same decisions.

### Hosted copy

`python -m blackbox.snapshot` records what the live API returns into
`web/public/snapshot/`, and `npm run build:static` (in `web/`) builds a
read-only copy of the UI that reads those files. That copy is what is hosted
as the demo link; it is labelled "Recorded from Meko" and its Run and Resume
controls are absent.

### Operational tracing with Sentry (optional)

Meko holds the decision trace: what each agent knew and why it decided. `blackbox/observe.py` can also send
the operational trace to Sentry Agent Tracing: one trace per incident run, a span per agent, per model call
(with token usage) and per tool call, including every call to Meko, tied to the Meko conversation id.
It is off unless `SENTRY_DSN` is set in `.env` (`pip install "sentry-sdk>=3.0"`), and it is only wired into
the server, so the benchmark's timings are not affected. To keep such runs out of the demo datapack, seed a
separate one (`python -m blackbox.seed --name blackbox-sentry`) and start that server with its
`MEKO_DATAPACK_ID`.

## How it is built

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) has the diagram and the reasoning. In short:

```
blackbox/
  world.py      the synthetic company: services, failure modes, policy, runbooks, sandbox
  crew.py       the three agents and the outcome step; three context modes
  meko.py       the MCP client (JSON-RPC over streamable HTTP)
  trace.py      trace -> timeline, plain-language account, audit report, resume state
  bench.py      the three-arm benchmark and its scoring
  seed.py       creates and fills the datapack
  server.py     the API the UI talks to
  snapshot.py   records the live API into files for the hosted copy
  fake_meko.py  in-memory stand-in for tests and offline use
web/            React + Vite + Tailwind UI
data/           12 incidents with an answer key, 20 past-incident notes
tests/          unit, API and Playwright tests
demo/           the script that records the demo video
```

## Honest limits

- The company, incidents, runbooks and policy are synthetic. The "remediation"
  runs in a sandbox that only says whether the chosen action was the right one.
- The benchmark is 12 incidents, three repetitions, temperature 0. On the base
  knowledge base both context arms score about the same, so it shows what each
  way of supplying context costs, not that one decides better. The larger
  knowledge base was run once.
- Token counts are the model's usage figures. Work done inside Meko (embedding,
  indexing, reranking) is not visible to the client and is not counted.
- During an uninterrupted run the handoff between agents is passed in process;
  Meko is read for the handoff only on resume (see the architecture notes).
- Collective memory: on the hosted service a promoted lesson was returned by
  `knowledgebase_search` and not by `context_search`, so the crew asks both
  when the datapack holds promoted lessons. Retrieval of promoted lessons was
  by keyword match in my tests, so a differently worded question can miss one.
- The idempotency key protects against a repeated "apply" only if the executor
  honours it. The sandbox here is stateless, so that part is by construction.
- The API has no login. It is a local tool: it listens on 127.0.0.1 and refuses
  requests addressed to any other host name.
- Postgres inside the datapack (AMP) and multi-member sharing are not used.

## Licence

MIT. See [LICENSE](LICENSE).
