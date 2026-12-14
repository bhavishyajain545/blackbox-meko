# Architecture

```
            alert + tool results
                    |
   +----------------v-----------------+
   |  Crew (blackbox/crew.py)         |        one MCP endpoint
   |                                  |   https://mcp.mekodata.ai/mcp
   |  triage --> fixer --> reviewer   |  ------------------------------+
   |     |          |          |      |                                |
   |     +----- outcome -------+      |      +-------------------------v------------------------+
   +---------------+------------------+      | Meko datapack                                    |
                   |                         |  conversations  one per incident, one turn per   |
   context_search  |  conversation_add_      |                 agent step: decision, reasoning, |
   (before each    |  message + track_       |                 plan, retrievals, tools, tokens  |
   decision)       |  token_usage (after)    |  memory         past-incident notes + lessons    |
                   |  memory_add (lesson)    |                 the reviewer writes              |
                   |  artifact_put (report)  |  knowledge base 10 runbooks + the change policy  |
                   |                         |  artifacts      audit reports, benchmark results |
                   v                         |  self-learning  which searches matched weakly    |
   +----------------------------------+      +-------------------------^------------------------+
   | API (blackbox/server.py)         |                                |
   |  lists and reads incidents from  |  conversation_list / conversation_get / selflearning_status
   |  Meko; builds timeline, plain-   | -------------------------------+
   |  language account, audit report  |
   +---------------+------------------+
                   |  JSON
   +---------------v------------------+
   | UI (web/, React)                 |
   |  decision timeline + replay,     |
   |  explain, audit report, resume,  |
   |  token benchmark, context health |
   +----------------------------------+
```

## The crew

Three agents, each one model call per incident, plus an outcome step with no model call.

| Step | Decides | Tools it calls | What it asks Meko |
|---|---|---|---|
| Triage | severity, root cause | `get_metrics`, `get_recent_deploys` | the alert text and key signals |
| Fixer | one action from a fixed catalogue | `get_metrics` | how to fix the diagnosed cause, what not to do |
| Reviewer | approve, or escalate to a human | `get_change_calendar` | policy and past decisions for that action on that service |
| Outcome | (no model) | `apply_remediation` in a sandbox | writes the lesson to shared memory |

The company (Kestrel Cart), its services, failure modes, runbooks, policy and
incidents are synthetic and live in `blackbox/world.py` and `data/`. The sandbox
verifies a fix only when it is the right fix for the incident's real cause, so
an approved but wrong action ends as "sent to a human" and the crew records
that the action did not work.

## One incident = one Meko conversation = one trace

`Crew._log_step` writes each turn with `conversation_add_message`:

- `input`: what the agent was given (the alert, or the handoff)
- `output`: the decision as JSON
- `reasoning`: the agent's own two-to-four-sentence account
- `plan`: the steps it took
- `metadata`: the structured evidence: the context query, every retrieved item
  (reference, source, Meko id, author agent, relevance, used or set aside),
  tool calls with results, token counts, timings, memory writes

and then `track_token_usage` ties the model's token usage to that message.

The conversation is owned by one agent id (`blackbox_crew`) because Meko binds
a conversation to the agent that created it; the acting agent is recorded on
every turn, and memories are written under the acting agent's own id
(`blackbox_reviewer`), which is how the UI can show "written by the Reviewer
agent" when another agent retrieves one.

## Everything the UI shows is rebuilt from Meko

`blackbox/trace.py` reads a conversation back (`conversation_get`) and derives:

- the timeline (`steps_from_conversation`)
- the plain-language account (`explain`): assembled from trace fields, no model
- the audit report (`audit_report`): markdown, stored back with `artifact_put`
  and linked from the conversation's metadata
- the workflow state: which step is next

The server has no database. Its only state is a cache of finished incidents.

## Resume

A workflow that dies leaves its finished turns in Meko. `POST /api/resume`
reads them back, finds the first step with no turn, and continues from there:
the next agent's handoff is rebuilt from the stored decisions and reasoning.
Finished steps are neither re-run nor re-paid. Steps that ran after a resume
are marked on the trace. During an uninterrupted run the handoff is passed in
process (Meko writes turns in the background and they take about five seconds
to become readable); the content is the same as what is written to Meko.

What makes resume safe rather than merely possible:

- **A step is done only once its turn is stored.** The crew counts a step as
  finished after `conversation_add_message` for it has succeeded, not before.
  If that write fails, the run ends as "failed" at that step, and a resume runs
  the step again instead of skipping it.
- **A crash between "apply" and "record".** Applying a fix and recording that
  it was applied are two steps. Before applying, the crew writes an "about to
  apply" turn to the trace with an idempotency key (conversation id + action).
  If the workflow dies after applying and before recording, the resume finds
  that turn with no outcome after it and sends the same key again, so an
  executor that honours the key can recognise the repeat. The UI says so on
  the interrupted run. (The sandbox is stateless, so here a repeat is harmless
  by construction; the key is what a real executor would need.) This was run
  against the live datapack: INC-214 was stopped after the apply, then resumed;
  its outcome turn shows the same key and `resumed_with_same_key: true`.
- **The lesson is not written twice.** The outcome step stores the reviewer's
  lesson in Meko memory before it writes the outcome turn. If a resume finds the
  outcome missing, it first asks Meko for a lesson already filed under this
  conversation (Meko records the conversation as the memory's `run_id`) and
  reuses it instead of adding a second copy.
- **A turn still on its way.** Meko writes turns in the background; one became
  readable about five seconds after it was written. A run started by this
  server holds the crew until every turn it wrote (including an "about to
  apply" turn) is readable, so a resume cannot start early. For a run that died
  in another process, the resume waits until the newest stored turn is ten
  seconds old and reads the trace again. (The conversation's own `updated_at`
  is no use for this: Meko moves it when the conversation is read.) A turn that
  was written but is not yet readable when that check runs can still be
  repeated; if two turns for the same step end up stored, the first written
  wins everywhere.
- **Two resumes at once.** The server runs one crew job at a time and answers
  409 to a second, so two runs cannot write contradictory turns into the same
  conversation.

A real failure ends the same way as the simulated crash: if Meko or the model
stops answering mid-run, the run ends as "failed" with the turns already
written still in Meko, the page says why, and it can be resumed. A failed
`track_token_usage` call does not fail the run, and neither does a failed
collective-memory search: the decision is already on the trace, and the agent
goes on with the context it has.

## When Meko is unreachable

The app has nothing local to fall back on, by design. API calls answer 502
with a plain message ("Meko could not be reached or refused the request ...")
and the page shows it. The client retries transport errors and 5xx answers
(an HTTP 429 waits as long as its Retry-After asks, up to 30 s), stops retrying
one call after 150 seconds, and waits out Meko's per-key rate limit
(`PAT_RATE_LIMITED`, "retry after 60s") instead of failing.

## Collective memory

A lesson the reviewer writes is a private memory: every agent of this account
can retrieve it (that is the cross-agent reuse shown in the timeline), other
members of the datapack cannot. A person can approve a lesson for the whole
team from the outcome card. That calls `memory_promote`, which moves the
memory into the datapack's collective memory, and writes a "promotion" turn to
the incident's trace.

Promoted lessons are kept by Meko in the knowledge base, with their origin in
the chunk's metadata (`source: memory`, the writing agent, the original memory
id). On the hosted service `context_search` did not return them in my tests,
and `knowledgebase_search` did. So when the datapack holds any promoted
lessons, each agent turn also calls `knowledgebase_search` and takes up to two
of them. They appear in the prompt and on the trace as their own kind of
evidence ("collective memory: approved by a person, written by the Reviewer
agent"). With nothing promoted, the extra call is not made, so the benchmark
arms are unaffected.

## Three context modes, one crew

`Crew(mode=...)` changes only where context comes from, so the benchmark
compares like with like: `meko` (context_search), `stuffed` (every document and
all history pasted into each prompt), `none`. System prompts, tools, model and
temperature are identical. See [METRICS.md](METRICS.md).

## Tests

- `tests/test_world.py`: the dataset is internally consistent (the answer key follows the policy).
- `tests/test_crew.py`, `tests/test_trace_bench_api.py`: the crew, trace, resume, scoring and API against
  `blackbox/fake_meko.py`, an in-memory stand-in that enforces the contract details observed on the
  real service (metadata as a JSON string, `plan` as a list, conversations bound to their creating agent).
- `tests/e2e/test_ui.py`: Playwright drives the built UI through run, replay, explain, report, crash, resume
  (before the reviewer, and after a fix was applied), promote, and collective memory on the next run.
- `tests/live/test_live_meko.py`: Playwright drives the built UI against the real Meko datapack, read-only, and
  compares each card on screen with the turn Meko returns over MCP. Skipped unless `BLACKBOX_LIVE=1`.

The stand-in's retrieval is word overlap. It tests the plumbing, not Meko's ranking; the benchmark and the
recorded traces come from the real service.
