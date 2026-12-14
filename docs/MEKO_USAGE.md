# How Blackbox uses Meko

Everything goes through the one MCP endpoint (`https://mcp.mekodata.ai/mcp`,
streamable HTTP, API key as a bearer token). The client is about 130 lines in
`blackbox/meko.py`.

| Meko feature | MCP tools used | Where | What for |
|---|---|---|---|
| Datapack | `datapack_create`, `datapack_search`, `datapack_describe` | `seed.py`, `server.py` | one isolated workspace per deployment; the header shows its memory and document counts |
| Knowledge base | `knowledgebase_upload_document`, `knowledgebase_document_status` | `seed.py` | 10 runbooks and the change policy, uploaded as markdown and indexed by Meko |
| Retrieval | `context_search` | `crew.py` | one call per agent turn returns knowledge-base passages and memories together, each with a relevance score; `match_quality` is stored on the trace |
| Memory | `memory_add`, `memory_search` | `seed.py`, `crew.py` | 20 past-incident notes; after every incident the reviewer writes the lesson (what worked, what was escalated and under which rule); a resumed outcome first looks for a lesson already filed under the same conversation, so it is not written twice |
| Shared memory across agents | `context_search` | `crew.py`, UI | a memory written under `blackbox_reviewer` is returned to `blackbox_triage` on a later incident, with its author |
| Collective memory | `memory_promote`, `knowledgebase_search`, `datapack_describe` | `server.py` (`POST /api/promote`), `crew.py`, UI button | a person approves a lesson for the whole team; Meko moves it from private memory to the datapack's collective memory; on later incidents the crew retrieves it through `knowledgebase_search` and shows it as collective memory with the agent that wrote it |
| Conversations | `conversation_create`, `conversation_add_message`, `conversation_get`, `conversation_list`, `conversation_update` | `crew.py`, `trace.py`, `server.py` | one conversation per incident, one message per agent turn with `reasoning`, `plan` and structured `metadata`; the UI lists and reads incidents from here |
| Decision traces and token costs | `track_token_usage` (with `message_id`) | `crew.py` | model token usage attached to the turn it belongs to, visible per turn in the portal's trace view |
| Artifacts | `artifact_put`, `artifact_get` | `trace.py`, `bench.py` | the audit report of each incident and the benchmark results file |
| Self-learning | `selflearning_status` | `server.py` (`/api/context-health`), UI | Meko's own report of which crew searches matched weakly and what to add |
| Trace and resume | `conversation_get` | `server.py` (`POST /api/resume`), `crew.py` | a crashed workflow continues from the turns stored in Meko |

## Meko's own log shows the crew learning

`selflearning_query_log` lists every `context_search` with the band Meko gave it (high, mid, low) and the
best source. In the first live datapack, 11 of the crew's queries were asked more than once, because the same
incident was run again. Five of those were rated "mid" (partial match, best source the knowledge base) the first
time and "high" on a later ask, and each time the best source had become a stored conversation: the trace of
the earlier incident. None moved the other way. Two examples, as Meko reported them:

| Query (start) | First ask | Later ask |
|---|---|---|
| `auth-service: Sign-in is failing for all customers ...` (triage) | mid, 0.686, knowledge base | high, 0.817, conversation |
| `Policy and past decisions: may an agent approve rotate_certificate on auth-service ...` (reviewer) | mid, 0.677, knowledge base | high, 0.759, conversation |

So Meko's measure of its own retrieval improved on the questions the crew had already worked through, without
anyone adding anything by hand. The Context health tab shows the current figure for the live datapack. This is
an observation from re-runs of the same incidents, not a controlled experiment.

## Things learned about the service while building (14 Dec 2026, Meko MCP 3.2.4, free tier)

These were observed, not read in the docs, and may change:

- `metadata` must be a JSON string; `plan` must be a list of strings.
- A conversation accepts messages only from the agent id that created it
  (`agent_id_mismatch` otherwise), so a multi-agent trace needs one owning id.
- Turns are written in the background: a new message became readable through
  `conversation_get` about five seconds after `conversation_add_message` returned.
- Memories written under one agent id were returned to a different agent id of
  the same account by both `memory_search` and `context_search`.
- `context_search` with `limit=5` returned up to seven knowledge-base chunks;
  the crew keeps the top five by rerank score and the top four memories.
- **Promotion.** After `memory_promote` the memory left the private memory bucket (as the docs say) and the
  datapack's `collective_memory_count` went up by one. The promoted text is then a knowledge-base chunk whose
  metadata carries `source: memory`, the writing agent's id and the original memory id.
  `knowledgebase_search` returned it (match type "keyword", top result for the reviewer's policy question about
  the same service and action). `context_search` did not return it: not two minutes after promotion, and not
  eleven hours after. The chunk's vector distance was 0.98, so my reading is that it is matched by keyword only
  and falls under `context_search`'s distance cut-off. Blackbox therefore asks `knowledgebase_search` as well,
  but only when the datapack holds promoted lessons. For a differently worded question (the fixer's "how to fix
  ...") the promoted lesson was not returned.
- Every tool call needs a real `conversation_id`, including datapack tools.
- A conversation's `updated_at` moved forward after the conversation was read with `include_messages`, with no
  write, so it is not a last-write time. Each message's own `created_at` is; the resume check uses that.
- A memory written with `memory_add` comes back from `memory_search` with `run_id` set to the conversation it was
  written from. The crew uses that on resume to find a lesson it already stored instead of writing it twice.
- `conversation_delete` answers "deleted" at once, but the conversation stayed listed and readable for several
  minutes afterwards. A rename showed up in `conversation_get` at once and in `conversation_list` later.
- **Rate limit.** Requests are limited per API key. Three seeding processes at once (roughly 200 calls a minute)
  got `PAT_RATE_LIMITED ... retry after 60s`; one benchmark repetition (roughly 30 calls a minute) never did.
  The client waits and retries, and the benchmark reports that waiting apart from latency.
- `selflearning_verify` (replaying a weak search after a fix) is limited to 10 a minute and needs a key with
  write scope. I did not build on it.

## Not used

- AMP (Postgres inside a datapack). The hosted MCP endpoint I used lists no database tools; the docs describe
  creating one by asking an agent, with a database password and an address allow-list. The crew has no relational
  data of its own, and adding a database only to tick the box would not have made the product better. A natural
  use would be an append-only decisions table for SQL audit queries.
- Datapack sharing with other members, and separate datapacks per access level: this entry runs under one account,
  so collective memory is shown being written and read back, not being read by a second member.
- The self-learning fix-and-verify loop (`selflearning_shortfalls`, `selflearning_verify`). Blackbox reads
  `selflearning_status` and reports what it says; it does not yet let a person fix a weak search from the page.
