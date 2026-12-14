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
- `tests/e2e/test_ui.py`: Playwright drives the built UI through run, replay, explain, report, crash, resume, promote.

The stand-in's retrieval is word overlap. It tests the plumbing, not Meko's ranking; the benchmark and the
recorded traces come from the real service.
