# How Blackbox uses Meko

Everything goes through the one MCP endpoint (`https://mcp.mekodata.ai/mcp`,
streamable HTTP, API key as a bearer token). The client is about 100 lines in
`blackbox/meko.py`.

| Meko feature | MCP tools used | Where | What for |
|---|---|---|---|
| Datapack | `datapack_create`, `datapack_search`, `datapack_describe` | `seed.py`, `server.py` | one isolated workspace per deployment; the header shows its memory and document counts |
| Knowledge base | `knowledgebase_upload_document`, `knowledgebase_document_status` | `seed.py` | 10 runbooks and the change policy, uploaded as markdown and indexed by Meko |
| Retrieval | `context_search` | `crew.py` | one call per agent turn returns knowledge-base passages and memories together, each with a relevance score; `match_quality` is stored on the trace |
| Memory | `memory_add` | `seed.py`, `crew.py` | 20 past-incident notes; after every incident the reviewer writes the lesson (what worked, what was escalated and under which rule) |
| Shared memory across agents | `context_search` | `crew.py`, UI | a memory written under `blackbox_reviewer` is returned to `blackbox_triage` on a later incident, with its author |
| Collective memory | `memory_promote` | `server.py` (`POST /api/promote`), UI button | a person approves a lesson for the whole team; Meko moves it from private memory to the datapack's collective memory |
| Conversations | `conversation_create`, `conversation_add_message`, `conversation_get`, `conversation_list`, `conversation_update` | `crew.py`, `trace.py`, `server.py` | one conversation per incident, one message per agent turn with `reasoning`, `plan` and structured `metadata`; the UI lists and reads incidents from here |
| Decision traces and token costs | `track_token_usage` (with `message_id`) | `crew.py` | model token usage attached to the turn it belongs to, visible per turn in the portal's trace view |
| Artifacts | `artifact_put`, `artifact_get` | `trace.py`, `bench.py` | the audit report of each incident and the benchmark results file |
| Self-learning | `selflearning_status` | `server.py` (`/api/context-health`), UI | Meko's own report of which crew searches matched weakly and what to add |
| Trace and resume | `conversation_get` | `server.py` (`POST /api/resume`), `crew.py` | a crashed workflow continues from the turns stored in Meko |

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
- After `memory_promote`, the memory left the private memory bucket (as the
  docs say) and the datapack's `collective_memory_count` went up by one. In the
  one check I made, the promoted text did not appear among the top results of a
  `context_search` that had matched it before. For that reason promotion is a
  manual, per-lesson action in Blackbox and is not part of the automatic flow.
- Every tool call needs a real `conversation_id`, including datapack tools.
- `conversation_delete` answers "deleted" at once, but the conversation stayed listed and readable for several
  minutes afterwards.

## Not used

- AMP (Postgres inside a datapack). The crew has no relational data of its own;
  adding a database only to tick the box would not have made the product better.
- Datapack sharing with other members, and separate datapacks per access level:
  this entry runs under one account.
