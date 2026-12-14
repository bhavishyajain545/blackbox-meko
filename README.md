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
- **resume** a workflow that crashed half way, without repeating finished steps,
- **measure** what shared context is worth: the same crew with Meko, with
  context stuffing, and with no context.

Built for [ContextCon: Remember Everything](https://www.hackerearth.com/challenges/hackathon/contextcon-remember-everything/),
theme 7, **Best auditability: Show Your Work**. The token benchmark follows the
method of theme 8.

- Demo video: https://bhavishyajain545.github.io/blackbox-meko/video.html (3:35; the file is also in `demo/out/`)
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
| **Collective memory** | a person can promote a lesson for the whole team (`memory_promote`) |
| **Artifacts** | each audit report and the benchmark results |
| **Self-learning** | Meko's own report of which crew searches matched weakly |

The app has no database of its own. Delete its process, start it again, and
the decision list is read back from Meko.

## Results

<!-- RESULTS -->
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
python -m blackbox.bench            # 12 incidents x 3 arms, about 15 minutes
```

Writes `results/bench.json`; the Token benchmark tab shows it.

### Tests

```bash
python -m playwright install chromium     # once
python -m pytest -q                       # unit, API and browser tests; no accounts needed
```

### Hosted copy

`python -m blackbox.snapshot` records what the live API returns into
`web/public/snapshot/`, and `npm run build:static` (in `web/`) builds a
read-only copy of the UI that reads those files. That copy is what is hosted
as the demo link; it is labelled "Recorded from Meko" and its Run and Resume
controls are absent.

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
- The benchmark is one run per incident per arm (12 incidents, temperature 0).
  It is a small sample; treat the quality figures as indicative.
- Token counts are the model's usage figures. Work done inside Meko (embedding,
  indexing, reranking) is not visible to the client and is not counted.
- During an uninterrupted run the handoff between agents is passed in process;
  Meko is read for the handoff only on resume (see the architecture notes).
- Postgres inside the datapack (AMP) and multi-member sharing are not used.

## Licence

MIT. See [LICENSE](LICENSE).
