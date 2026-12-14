"""Create and fill a Meko datapack for the crew.

    python -m blackbox.seed --name blackbox-incident-crew

It creates the datapack (or reuses one with that name), uploads the runbooks
and the policy to its knowledge base, and stores the past-incident notes as
memories. It prints the datapack id to put in .env as MEKO_DATAPACK_ID.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import time

import httpx

from . import world
from .meko import MekoClient, MekoError

SEED_AGENT = "blackbox_oncall_history"


def ensure_datapack(meko: MekoClient, name: str) -> str:
    # Meko wants a conversation id on every call, so open one in the default datapack first.
    boot = meko.call("conversation_create", agent_id=SEED_AGENT, title="Blackbox setup")["id"]
    found = meko.call("datapack_search", name=name, conversation_id=boot)
    for pack in found.get("datapacks", []):
        if pack.get("datapack_name") == name:
            return pack["datapack_id"]
    created = meko.call("datapack_create", name=name, conversation_id=boot, description="Blackbox: incident-response crew with replayable decision traces")
    return created.get("datapack_id") or created["id"]


def upload_document(meko: MekoClient, conversation_id: str, filename: str, text: str) -> str:
    data = text.encode("utf-8")
    grant = meko.call(
        "knowledgebase_upload_document",
        filename=filename,
        size=len(data),
        content_hash=hashlib.sha256(data).hexdigest(),
        content_head_base64=base64.b64encode(data[:3072]).decode(),
        conversation_id=conversation_id,
        agent_id=SEED_AGENT,
    )
    fields = [(key, (None, value)) for key, value in grant["fields"].items()]
    fields.append(("file", (filename, data, "text/markdown")))
    response = httpx.post(grant["url"], files=fields, timeout=60)
    if response.status_code not in (200, 201, 204):
        raise MekoError("s3_upload", f"{filename}: HTTP {response.status_code} {response.text[:200]}")
    return grant["key"]


def wait_indexed(meko: MekoClient, conversation_id: str, keys: dict[str, str], timeout: float = 900) -> dict[str, str]:
    """Wait until Meko has indexed the uploaded files.

    One cheap call (datapack_describe) is polled until the file count is reached and the
    chunk count has stopped growing; each file's own status is read once at the end. That
    keeps the wait well inside Meko's per-key request limit even for many files.
    """
    deadline = time.time() + timeout
    last_chunks, steady = -1, 0
    while time.time() < deadline:
        pack = meko.call("datapack_describe", conversation_id=conversation_id, include_status=True)
        files, chunks = pack.get("knowledge_base_file_count") or 0, pack.get("knowledge_chunk_count") or 0
        steady = steady + 1 if (files >= len(keys) and chunks == last_chunks and chunks > 0) else 0
        last_chunks = chunks
        if steady >= 2:
            break
        time.sleep(10)
    states: dict[str, str] = {}
    for filename, key in keys.items():
        status = meko.call("knowledgebase_document_status", document_key=key, conversation_id=conversation_id, agent_id=SEED_AGENT)
        states[filename] = str(status.get("state") or status.get("status") or "unknown").lower()
        time.sleep(1.5)
    return states


def seed(name: str, skip_kb: bool = False, skip_memory: bool = False, large: bool = False) -> str:
    meko = MekoClient(datapack_id="")
    datapack_id = ensure_datapack(meko, name)
    meko.datapack_id = datapack_id
    print(f"datapack {name}: {datapack_id}")
    conversation = meko.call("conversation_create", agent_id=SEED_AGENT, title="Seed: runbooks, policy and past incidents",
                             metadata={"kind": "seed"})
    cid = conversation["id"]

    if not skip_kb:
        files = dict(world.runbook_files())
        if large:  # the scale experiment: the same knowledge base plus the rest of the wiki
            from . import haystack
            files.update(haystack.distractor_files())
        keys = {}
        for filename, text in files.items():
            keys[filename] = upload_document(meko, cid, filename, text)
            print(f"uploaded {filename}", flush=True)
            time.sleep(1.0)  # stay well inside the per-key request limit
        states = wait_indexed(meko, cid, keys)
        for filename, state in states.items():
            print(f"  {filename}: {state}")

    if not skip_memory:
        for item in world.load_history():
            meko.call("memory_add", text=world.history_note(item), conversation_id=cid, agent_id=SEED_AGENT,
                      metadata={"kind": "past_incident", "incident": item["id"], "service": item["service"]})
            time.sleep(0.5)
        print(f"stored {len(world.load_history())} past-incident memories")

    print(f"\nAdd this line to .env:\nMEKO_DATAPACK_ID={datapack_id}")
    return datapack_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="blackbox-incident-crew")
    parser.add_argument("--skip-kb", action="store_true")
    parser.add_argument("--skip-memory", action="store_true")
    parser.add_argument("--large", action="store_true", help="also upload the 108 extra runbooks of the scale experiment")
    args = parser.parse_args()
    seed(args.name, args.skip_kb, args.skip_memory, args.large)
