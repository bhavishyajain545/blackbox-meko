"""Settings, read from the environment and from a local .env file."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()

MEKO_MCP_URL = os.environ.get("MEKO_MCP_URL", "https://mcp.mekodata.ai/mcp")
MEKO_API_KEY = os.environ.get("MEKO_API_KEY", "")
MEKO_DATAPACK_ID = os.environ.get("MEKO_DATAPACK_ID", "")

GCP_PROJECT = os.environ.get("GCP_PROJECT", "")
GCP_LOCATION = os.environ.get("GCP_LOCATION", "global")
MODEL = os.environ.get("BLACKBOX_MODEL", "google/gemini-3.5-flash")
# How long the model may deliberate before answering: low, medium or high. Low keeps an
# on-call agent quick; it applies to every agent and every benchmark arm alike.
REASONING = os.environ.get("BLACKBOX_REASONING", "low")

# US dollars per million tokens, used for the cost column of the benchmark.
# Defaults are Google's list prices for Gemini 3.5 Flash on the global endpoint (standard tier):
# input $1.50, text output including reasoning $9.00, read on 14 Dec 2026 from
# https://cloud.google.com/model-garden/pricing ("Gemini platform pricing"). Set them for another model.
PRICE_IN = float(os.environ.get("BLACKBOX_PRICE_IN", "1.50"))
PRICE_OUT = float(os.environ.get("BLACKBOX_PRICE_OUT", "9.00"))
PRICE_SOURCE = "https://cloud.google.com/model-garden/pricing (Gemini 3.5 Flash, standard, global; read 14 Dec 2026)"

RESULTS = ROOT / "results"
