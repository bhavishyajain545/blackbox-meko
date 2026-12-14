"""Record what is in Meko into plain JSON files for the read-only hosted copy of the UI.

    python -m blackbox.snapshot          # writes web/public/snapshot/
    cd web && npm run build:static       # builds web/dist-static/

The files hold exactly what the live API returns at the moment of recording.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from . import config, server, trace

OUT = config.ROOT / "web" / "public" / "snapshot"


def main() -> None:
    meko, _ = server.backends()
    meta = server.meta()
    if "datapack_error" in meta:  # an error text is not something to publish; record the copy when Meko answers
        raise SystemExit(f"Meko did not describe the datapack, so nothing was recorded: {meta['datapack_error'][:200]}")

    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*"):
        old.unlink()

    def write(name: str, value) -> None:
        text = value if isinstance(value, str) else json.dumps(value, indent=1)
        (OUT / name).write_text(text, encoding="utf-8")

    meta.update({"live": False, "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    write("meta.json", meta)
    listing = server.incidents()
    write("incidents.json", listing)
    for brief in listing["incidents"]:
        cid = brief["conversation_id"]
        summary = server.load_summary(cid)
        write(f"incident-{cid}.json", summary)
        write(f"report-{cid}.md", trace.audit_report(summary, meko.datapack_id))
    write("scenarios.json", server.scenarios())
    try:
        write("bench.json", server.bench())
    except Exception as error:
        print("no benchmark results to record:", error)
    try:
        write("health.json", server.context_health())
    except Exception as error:
        print("context health not recorded:", error)
    print(f"recorded {len(listing['incidents'])} decisions into {OUT}")


if __name__ == "__main__":
    main()
