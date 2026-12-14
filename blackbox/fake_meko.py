"""An in-memory stand-in for Meko, for tests and for trying the app offline.

It answers the same tool names with the same result shapes, and it enforces
the contract details the real service enforces (metadata is a JSON string,
plan is a list, a conversation belongs to the agent that created it), so the
tests fail if the crew drifts from the real interface. Retrieval here is plain
word overlap; it is not a model of Meko's ranking.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import uuid

from .meko import MekoError


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9_]+", text.lower()) if len(w) > 2}


def _overlap(query: str, text: str) -> float:
    q, t = _words(query), _words(text)
    return len(q & t) / (len(q) or 1)


class FakeMeko:
    def __init__(self, datapack_id: str = "fake-datapack"):
        self.datapack_id = datapack_id
        self.conversations: dict[str, dict] = {}
        self.memories: list[dict] = []
        self.chunks: list[dict] = []
        self.artifacts: dict[str, dict] = {}
        self.token_usage: list[dict] = []
        self.log: list[dict] = []

    # -- helpers for tests
    def add_document(self, name: str, text: str) -> None:
        for part in re.split(r"\n(?=## )", text):
            self.chunks.append({"id": str(uuid.uuid4()), "chunk_text": f"Section: {name}\n\n{part.strip()}", "document_id": name})

    # -- the tool surface
    def call(self, tool: str, **args):
        args = {k: v for k, v in args.items() if v is not None}
        self.log.append({"tool": tool, "ms": 1})
        handler = getattr(self, f"_{tool}", None)
        if handler is None:
            raise MekoError(tool, "unknown tool")
        if isinstance(args.get("metadata"), (dict, list)):
            args["metadata"] = json.dumps(args["metadata"])  # the real client does this conversion too
        if "metadata" in args and not isinstance(args["metadata"], str):
            raise MekoError(tool, "metadata: Input should be a valid string")
        return handler(**args)

    def _own(self, tool: str, conversation_id: str, agent_id: str | None) -> dict:
        conversation = self.conversations.get(conversation_id)
        if conversation is None:
            raise MekoError(tool, {"error": "conversation_not_found"})
        if conversation["agent_id"] != (agent_id or "meko_agent"):
            raise MekoError(tool, {"error": "agent_id_mismatch"})
        return conversation

    def _conversation_create(self, agent_id="meko_agent", title="", metadata="{}", run_id=None, **_):
        cid = uuid.uuid4().hex
        self.conversations[cid] = {"id": cid, "agent_id": agent_id, "title": title, "run_id": run_id,
                                   "metadata": json.loads(metadata), "messages": []}
        return {"id": cid, "agent_id": agent_id, "title": title, "metadata": json.loads(metadata)}

    def _conversation_add_message(self, conversation_id, input, output, agent_id=None, reasoning=None, plan=None, metadata="{}", **_):
        conversation = self._own("conversation_add_message", conversation_id, agent_id)
        if plan is not None and not isinstance(plan, list):
            raise MekoError("conversation_add_message", "plan: Input should be a valid list")
        mid = uuid.uuid4().hex
        conversation["messages"].append({"message_id": mid, "conversation_id": conversation_id, "input": input, "output": output,
                                         "reasoning": reasoning, "plan": plan, "metadata": json.loads(metadata),
                                         "created_at": f"2026-01-01 00:00:{len(conversation['messages']):02d}"})
        return {"status": "accepted", "message_id": mid, "conversation_id": conversation_id}

    def _conversation_get(self, conversation_id, agent_id=None, include_messages=False, **_):
        conversation = self._own("conversation_get", conversation_id, agent_id)
        out = {k: conversation[k] for k in ("id", "agent_id", "title")}
        out["metadata"] = str(conversation["metadata"])  # the real service returns a Python-style string here
        out["message_count"] = len(conversation["messages"])
        out["updated_at"] = "2026-01-01 00:00:00+00:00"
        if include_messages:
            out["messages"] = [dict(m) for m in conversation["messages"]]
        return out

    def _conversation_update(self, conversation_id, agent_id=None, title=None, metadata=None, **_):
        conversation = self._own("conversation_update", conversation_id, agent_id)
        if title:
            conversation["title"] = title
        if metadata:
            conversation["metadata"] = json.loads(metadata)
        return {"id": conversation_id}

    def _conversation_list(self, agent_id=None, limit=20, offset=0, **_):
        rows = [c for c in self.conversations.values() if agent_id is None or c["agent_id"] == agent_id]
        return {"conversations": [{"id": c["id"], "agent_id": c["agent_id"], "title": c["title"], "messages": len(c["messages"]),
                                   "started_at": "2026-01-01T00:00:00Z", "last_activity_at": "2026-01-01T00:00:00Z"}
                                  for c in rows[offset:offset + limit]], "has_more": len(rows) > offset + limit}

    def _memory_add(self, text, conversation_id, agent_id="meko_agent", metadata="{}", **_):
        memory = {"id": str(uuid.uuid4()), "memory": text, "agent_id": agent_id, "metadata": json.loads(metadata), "run_id": conversation_id}
        self.memories.append(memory)
        return {"results": [{"id": memory["id"], "memory": text, "event": "ADD"}]}

    def _memory_search(self, query, conversation_id, limit=5, run_id=None, **_):
        pool = [m for m in self.memories if run_id is None or m.get("run_id") == run_id]
        scored = sorted(({**m, "score": round(_overlap(query, m["memory"]), 3)} for m in pool), key=lambda m: -m["score"])
        return {"results": [m for m in scored if m["score"] >= 0.2][:limit]}

    def _context_search(self, query, conversation_id, limit=5, **_):
        memory = sorted(({**m, "score": round(_overlap(query, m["memory"]), 3)} for m in self.memories), key=lambda m: -m["score"])[:limit]
        # As observed on the real service: a promoted memory is not returned here, only by knowledgebase_search.
        documents = [c for c in self.chunks if (c.get("metadata_filters") or {}).get("source") != "memory"]
        kb = sorted(({**c, "rerank_score": round(_overlap(query, c["chunk_text"]), 3)} for c in documents), key=lambda c: -c["rerank_score"])
        kb = [c for c in kb if c["rerank_score"] > 0.1][:limit]
        best = max([m["score"] for m in memory] + [c["rerank_score"] for c in kb] + [0])
        return {"results": {"knowledge_base": kb, "memory": memory, "conversation": {"hits": [], "thread": []}},
                "match_quality": "high" if best > 0.5 else "low"}

    def _memory_promote(self, conversation_id, memory_ids, **_):
        moved = [m for m in self.memories if m["id"] in memory_ids]
        self.memories = [m for m in self.memories if m["id"] not in memory_ids]
        for memory in moved:  # promotion is one-way: the memory leaves private memory and joins shared knowledge
            self.chunks.append({"id": str(uuid.uuid4()), "chunk_text": memory["memory"], "document_id": "collective",
                                "metadata_filters": {"source": "memory", "agent_id": memory["agent_id"], "memory_id": memory["id"]}})
        return {"inserted_ids": [m["id"] for m in moved], "updated_ids": [], "not_found_ids": [i for i in memory_ids if i not in {m["id"] for m in moved}]}

    def _knowledgebase_search(self, query, conversation_id, datapack_id=None, limit=5, **_):
        scored = sorted(({**c, "metadata_filters": c.get("metadata_filters", {}), "rerank_score": round(_overlap(query, c["chunk_text"]), 3)}
                         for c in self.chunks), key=lambda c: -c["rerank_score"])
        rows = [c for c in scored if c["rerank_score"] > 0.1][:limit]
        return {"results": rows, "count": len(rows)}

    def _track_token_usage(self, conversation_id, name, **usage):
        self.token_usage.append({"conversation_id": conversation_id, "name": name, **usage})
        return {"recorded": True}

    def _artifact_put(self, filename, content_base64, content_type, conversation_id, **_):
        digest = hashlib.sha256(base64.b64decode(content_base64)).hexdigest()
        self.artifacts[digest] = {"filename": filename, "content_type": content_type, "content_base64": content_base64}
        return {"artifact_id": str(uuid.uuid4()), "content_hash": digest, "filename": filename, "stored_in": "db"}

    def _artifact_get(self, content_hash, conversation_id, **_):
        if content_hash not in self.artifacts:
            raise MekoError("artifact_get", {"error": "not_found"})
        return {"content_hash": content_hash, **self.artifacts[content_hash]}

    def _datapack_describe(self, **_):
        return {"datapack_id": self.datapack_id, "datapack_name": "fake", "memory_count": len(self.memories),
                "knowledge_base_file_count": len({c["document_id"] for c in self.chunks}), "knowledge_chunk_count": len(self.chunks),
                "collective_memory_count": sum(1 for c in self.chunks if (c.get("metadata_filters") or {}).get("source") == "memory"),
                "learnings_count": len(self.memories)}

    def _selflearning_status(self, **_):
        return {"datapack_id": self.datapack_id, "quality": {"pct": 100, "searches": 0, "high": 0}, "todos": []}


def seeded() -> "FakeMeko":
    """A FakeMeko holding the same runbooks, policy and history the real datapack is seeded with."""
    from . import world

    fake = FakeMeko()
    for name, text in world.runbook_files().items():
        fake.add_document(name, text)
    conversation = fake.call("conversation_create", agent_id="blackbox_oncall_history", title="seed")
    for item in world.load_history():
        fake.call("memory_add", text=world.history_note(item), conversation_id=conversation["id"], agent_id="blackbox_oncall_history",
                  metadata={"kind": "past_incident", "incident": item["id"]})
    return fake
