"""A small client for the Meko MCP endpoint.

Meko speaks MCP over streamable HTTP: one POST per JSON-RPC request, answered
as a short server-sent-event stream. No MCP SDK is needed for that, and keeping
the client this small makes every call easy to time and to log.
"""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from . import config, observe

# Tools that do not take a datapack_id argument.
_NO_DATAPACK = {"datapack_create"}


class MekoError(RuntimeError):
    def __init__(self, tool: str, detail: Any):
        super().__init__(f"Meko {tool} failed: {detail}")
        self.tool = tool
        self.detail = detail


class MekoClient:
    """Calls Meko tools. `log` keeps (tool, milliseconds) for every call made."""

    def __init__(self, url: str | None = None, api_key: str | None = None, datapack_id: str | None = None, timeout: float = 60.0,
                 budget_s: float = 150.0):
        self.url = url or config.MEKO_MCP_URL
        self.api_key = api_key or config.MEKO_API_KEY
        self.datapack_id = datapack_id if datapack_id is not None else config.MEKO_DATAPACK_ID
        if not self.api_key:
            raise MekoError("init", "MEKO_API_KEY is not set (see .env.example)")
        self._http = httpx.Client(timeout=httpx.Timeout(timeout, connect=15.0))
        self.budget_s = budget_s  # transport retries of one call stop once this many seconds have passed
        self._id = 0
        self.log: list[dict] = []
        self.rate_limited_ms = 0  # time spent waiting out the per-key rate limit
        self.sleep = time.sleep

    # -- transport
    def _rpc(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        body = {"jsonrpc": "2.0", "id": self._id, "method": method}
        if params is not None:
            body["params"] = params
        last: Exception | None = None
        tool = (params or {}).get("name", method)
        give_up = time.monotonic() + self.budget_s  # one call never holds a request handler longer than this
        for attempt in range(4):
            try:
                response = self._http.post(
                    self.url,
                    json=body,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Accept": "application/json, text/event-stream",
                    },
                )
                if response.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(f"HTTP {response.status_code}", request=response.request, response=response)
                response.raise_for_status()
                return _parse(response)
            except (httpx.TransportError, httpx.HTTPStatusError) as error:
                last = error
                response = getattr(error, "response", None)
                status = getattr(response, "status_code", None)
                if status is not None and status not in (429, 500, 502, 503, 504):
                    break
                wait = 1.5 * (attempt + 1)
                if status == 429:  # the per-key limit: wait as long as the server asks (within reason)
                    try:
                        wait = min(30.0, max(wait, float(response.headers.get("Retry-After", wait))))
                    except ValueError:
                        pass
                if attempt == 3 or time.monotonic() + wait > give_up:
                    break
                self.sleep(wait)
        raise MekoError(tool, f"transport: {last}")

    def list_tools(self) -> list[dict]:
        return self._rpc("tools/list")["result"]["tools"]

    def call(self, tool: str, **args: Any) -> Any:
        """Call one tool and return its decoded result. Raises MekoError on failure."""
        args = {k: v for k, v in args.items() if v is not None}
        if self.datapack_id and tool not in _NO_DATAPACK and not tool.startswith("project_"):
            args.setdefault("datapack_id", self.datapack_id)
        for key in ("metadata",):  # Meko takes metadata as a JSON string
            if isinstance(args.get(key), (dict, list)):
                args[key] = json.dumps(args[key], separators=(",", ":"))
        shown = {k: (v if len(str(v)) < 300 else str(v)[:300] + "...") for k, v in args.items() if k not in ("content_base64", "content_head_base64")}
        with observe.tool(f"meko.{tool}", shown, "Meko MCP tool") as span:
            data = self._call(tool, args)
            span.set(gen_ai__tool__call__result=json.dumps(data)[:1500] if not isinstance(data, str) else data[:1500])
            return data

    def _call(self, tool: str, args: dict) -> Any:
        for attempt in range(4):
            started = time.perf_counter()
            envelope = self._rpc("tools/call", {"name": tool, "arguments": args})
            ms = round((time.perf_counter() - started) * 1000)
            if "error" in envelope:
                raise MekoError(tool, envelope["error"])
            result = envelope.get("result", {})
            text = next((c.get("text") for c in result.get("content", []) if c.get("type") == "text"), None)
            try:
                data = json.loads(text) if text is not None else result.get("structuredContent", {})
            except json.JSONDecodeError:
                data = text
            failed = result.get("isError") or (isinstance(data, dict) and "error" in data and len(data) <= 3)
            if failed and _rate_limited(data) and attempt < 3:
                # Meko limits requests per API key. Wait as long as it asks, then try again.
                wait = _retry_after(data)
                self.rate_limited_ms += round(wait * 1000) + ms
                self.sleep(wait)
                continue
            self.log.append({"tool": tool, "ms": ms})
            if failed:
                raise MekoError(tool, data)
            return data
        raise MekoError(tool, "rate limited")  # not reached: the loop returns or raises


def _rate_limited(data: Any) -> bool:
    return "RATE_LIMITED" in str(data.get("error", "") if isinstance(data, dict) else data).upper()


def _retry_after(data: Any) -> float:
    """Seconds to wait, read from a message such as 'retry after 60s' (capped at 90)."""
    import re

    found = re.search(r"retry after (\d+)\s*s", str(data))
    return min(90.0, float(found.group(1)) + 2) if found else 30.0


def _parse(response: httpx.Response) -> dict:
    if "text/event-stream" in response.headers.get("content-type", ""):
        for line in response.text.splitlines():
            if line.startswith("data:"):
                payload = json.loads(line[5:])
                if "result" in payload or "error" in payload:
                    return payload
        raise MekoError("parse", "no JSON-RPC message in the event stream")
    return response.json()
