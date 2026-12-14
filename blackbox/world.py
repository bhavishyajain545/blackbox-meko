"""The synthetic company the crew works for: Kestrel Cart, a fictional online shop.

Everything here is made up. It gives the agents something real to decide about:
services, failure modes, the remediation catalogue, policies, runbooks and a
small sandbox that says whether an applied fix actually worked.
"""

from __future__ import annotations

import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

SERVICES = {
    "checkout-api": {"tier": 1, "kind": "stateless API", "owner": "Payments Experience"},
    "payments-gateway": {"tier": 1, "kind": "stateless API in front of card processors", "owner": "Payments Core"},
    "ledger-db": {"tier": 0, "kind": "primary/replica SQL data store", "owner": "Data Platform"},
    "auth-service": {"tier": 1, "kind": "stateless API", "owner": "Identity"},
    "search-indexer": {"tier": 2, "kind": "stateful indexing pipeline", "owner": "Discovery"},
    "notifications": {"tier": 2, "kind": "queue workers", "owner": "Engagement"},
    "inventory-sync": {"tier": 2, "kind": "batch sync against supplier APIs", "owner": "Supply"},
    "cdn-edge": {"tier": 1, "kind": "edge cache", "owner": "Web Platform"},
    "recs-service": {"tier": 3, "kind": "stateless API", "owner": "Discovery"},
}

SEVERITIES = {
    "SEV1": "Customers cannot pay or sign in, or money/ledger data is at risk.",
    "SEV2": "A customer-facing path is degraded but still works for most customers.",
    "SEV3": "Internal or cosmetic impact only; customers can still shop and pay.",
}

# The remediation catalogue: the only actions the fixer may propose.
ACTIONS = {
    "raise_redis_pool": "Raise the Redis connection pool size for a service (config change).",
    "rollback_deploy": "Roll the service back to the previous release.",
    "failover_replica": "Promote the healthy replica of a data store to primary.",
    "enable_psp_fallback": "Route card traffic to the secondary payment processor.",
    "rebuild_index": "Rebuild the search index from the source of truth.",
    "scale_out_workers": "Add worker instances (up to 2x without approval).",
    "rotate_certificate": "Issue and deploy a fresh TLS certificate.",
    "throttle_sync": "Lower the request rate of a batch sync job.",
    "enable_request_coalescing": "Collapse identical concurrent cache misses into one origin request.",
    "restart_service": "Restart all instances of a service.",
}

# Failure modes. `symptoms`, `diagnosis`, `pitfalls` feed the runbooks.
ROOT_CAUSES = {
    "redis_pool_exhaustion": {
        "service": "checkout-api", "action": "raise_redis_pool",
        "title": "Redis connection pool exhaustion",
        "symptoms": ["p99 latency climbs from about 300 ms to more than 2 s", "log lines 'redis: connection pool timeout'",
                     "error rate stays under 1 percent at first", "no deploy in the last 24 hours"],
        "diagnosis": ["Check pool_in_use against pool_size on the checkout-api dashboard; a flat line at the limit confirms it.",
                      "Confirm Redis itself is healthy (CPU under 40 percent, no evictions). If Redis is unhealthy this is a different incident.",
                      "Check whether a marketing campaign started; campaigns double cart reads."],
        "fix": "Raise the pool size (standard step is 100 to 200). The change is applied by config push and needs no restart.",
        "pitfalls": ["Restarting checkout-api clears the pool for two minutes and then the incident returns.",
                     "Do not raise the pool above 300: cache nodes ran out of memory when that was tried."],
        "verify": "pool_in_use drops below 70 percent of pool_size and p99 returns under 400 ms within five minutes.",
    },
    "bad_deploy": {
        "service": "checkout-api", "action": "rollback_deploy",
        "title": "Regression introduced by a deploy",
        "symptoms": ["5xx error rate jumps within ten minutes of a release", "errors are concentrated on one endpoint",
                     "latency is normal for requests that succeed", "the deploy log shows a release in the last hour"],
        "diagnosis": ["Compare the error start time with the deploy time; under ten minutes apart is a strong signal.",
                      "Check the canary comparison; a failed canary that was overridden confirms it.",
                      "Look at the top exception; a new exception type that did not exist yesterday confirms a code regression."],
        "fix": "Roll back to the previous release. Rollback takes about four minutes and is safe to repeat.",
        "pitfalls": ["Scaling out does not help: every new instance runs the same broken release.",
                     "During a change freeze a rollback on a tier 0 or tier 1 service needs a human approver (see change policy)."],
        "verify": "5xx rate returns under 0.5 percent within five minutes of the rollback finishing.",
    },
    "primary_disk_latency": {
        "service": "ledger-db", "action": "failover_replica",
        "title": "Ledger primary disk latency",
        "symptoms": ["write latency on the primary above 200 ms", "replication lag stays low", "checkout-api reports 'ledger write timeout'",
                     "disk await on the primary above 50 ms"],
        "diagnosis": ["Check disk await on the primary and on the replica; a slow primary with a healthy replica is this runbook.",
                      "Confirm replication lag is under 5 seconds before any failover.",
                      "Check for a long-running analytical query; if one exists, kill the query first."],
        "fix": "Fail over to the healthy replica. Failover is automated, takes about 40 seconds and loses no committed writes when lag is under 5 seconds.",
        "pitfalls": ["Never restart the ledger primary: a restart replays the write-ahead log for up to 25 minutes and checkout is down for all of it.",
                     "Any action on ledger-db other than failover_replica needs a human from Data Platform."],
        "verify": "write latency under 20 ms on the new primary and no 'ledger write timeout' errors for five minutes.",
    },
    "psp_outage": {
        "service": "payments-gateway", "action": "enable_psp_fallback",
        "title": "Primary payment processor outage",
        "symptoms": ["card authorisation failures above 20 percent", "timeouts on calls to the primary processor", "our own services look healthy",
                     "the processor's status page reports degraded authorisations"],
        "diagnosis": ["Split failures by processor; failures only on the primary processor confirm an upstream outage.",
                      "Check the processor's public status page.",
                      "Confirm there was no deploy of payments-gateway in the last 6 hours."],
        "fix": "Enable the fallback route so card traffic goes to the secondary processor. Fees are higher, so switch back when the primary recovers.",
        "pitfalls": ["Rolling back payments-gateway does nothing when the processor is down.",
                     "Retrying harder against the failing processor makes their recovery slower and can get us rate limited."],
        "verify": "authorisation success rate above 97 percent within three minutes.",
    },
    "index_corruption": {
        "service": "search-indexer", "action": "rebuild_index",
        "title": "Search index corruption",
        "symptoms": ["search returns empty or stale results for existing products", "indexer logs 'segment checksum mismatch'",
                     "indexing throughput drops to zero", "product pages opened directly still work"],
        "diagnosis": ["Run the index health check; any segment in state CORRUPT confirms it.",
                      "Check whether a node lost its disk in the last day.",
                      "Confirm the catalogue database (the source of truth) is healthy."],
        "fix": "Rebuild the index from the catalogue database. The rebuild takes about 35 minutes; search serves the last good snapshot meanwhile.",
        "pitfalls": ["Rolling back the indexer does not repair corrupt segments; it was tried and search stayed broken.",
                     "Restarting the indexer makes it re-read the corrupt segment and crash loop."],
        "verify": "health check reports all segments GREEN and a newly added product is searchable.",
    },
    "queue_backlog": {
        "service": "notifications", "action": "scale_out_workers",
        "title": "Notification queue backlog",
        "symptoms": ["queue depth grows steadily", "order confirmation emails arrive more than ten minutes late", "workers are healthy and at full CPU",
                     "no errors, only delay"],
        "diagnosis": ["Compare enqueue rate with dequeue rate; enqueue higher than dequeue with healthy workers means too little capacity.",
                      "Check for a poison message (the same message retried many times); if there is one this is a different runbook.",
                      "Check whether a bulk campaign send is in progress."],
        "fix": "Scale out the workers. Going up to twice the current count is pre-approved; beyond that needs a human approver.",
        "pitfalls": ["Restarting workers drops in-flight messages back on the queue and makes the backlog worse.",
                     "Scaling beyond 2x has exhausted the mail provider's rate limit before."],
        "verify": "queue depth falls for ten minutes in a row and delivery delay is under two minutes.",
    },
    "cert_expiry": {
        "service": "auth-service", "action": "rotate_certificate",
        "title": "Expired TLS certificate",
        "symptoms": ["sign-in fails for all customers", "clients report 'certificate has expired'", "auth-service instances are healthy",
                     "failures began exactly on the hour"],
        "diagnosis": ["Read the certificate's notAfter date on the load balancer.",
                      "Confirm the auto-renewal job's last run; a failed run more than 30 days ago explains the expiry.",
                      "Check that only auth-service endpoints are affected."],
        "fix": "Rotate the certificate. Issuing and deploying takes about three minutes and causes no downtime.",
        "pitfalls": ["Restarting auth-service does not help; the expired certificate is loaded again.",
                     "Rolling back does not help; the certificate is not part of the release."],
        "verify": "TLS handshake succeeds and sign-in success rate is above 99 percent.",
    },
    "upstream_rate_limit": {
        "service": "inventory-sync", "action": "throttle_sync",
        "title": "Supplier API rate limiting",
        "symptoms": ["supplier API answers HTTP 429", "stock levels on the site are hours old", "sync job retries climb",
                     "the job itself is healthy"],
        "diagnosis": ["Count 429 answers per supplier; one supplier above 30 percent confirms rate limiting.",
                      "Check whether sync concurrency was raised recently.",
                      "Read the supplier's Retry-After header for the allowed rate."],
        "fix": "Throttle the sync to the supplier's allowed rate. The job catches up within about an hour.",
        "pitfalls": ["Scaling out the sync workers multiplies the request rate and gets the account blocked for 24 hours; this happened once.",
                     "Restarting the job resets its cursor and repeats work already done."],
        "verify": "429 rate under 1 percent and stock age falling.",
    },
    "cache_stampede": {
        "service": "cdn-edge", "action": "enable_request_coalescing",
        "title": "Cache stampede on a hot key",
        "symptoms": ["origin request rate spikes 10x while customer traffic is flat", "edge cache hit ratio falls sharply",
                     "the spike starts when a popular page's cache entry expires", "origin CPU saturates"],
        "diagnosis": ["Compare edge requests with origin requests; flat edge traffic with exploding origin traffic is a stampede.",
                      "Find the hot key in the top-misses report.",
                      "Confirm there was no purge-all in the last hour."],
        "fix": "Enable request coalescing so identical concurrent misses wait for one origin fetch.",
        "pitfalls": ["Scaling the origin only moves the limit; the stampede returns at the next expiry.",
                     "Purging the cache makes it worse: every key becomes a miss."],
        "verify": "origin request rate returns to baseline and hit ratio is above 90 percent.",
    },
    "memory_leak": {
        "service": "recs-service", "action": "restart_service",
        "title": "Memory leak in recommendations",
        "symptoms": ["memory use grows in a straight line over days", "instances are killed for running out of memory",
                     "the recommendations carousel is missing on some pages", "checkout and search are unaffected"],
        "diagnosis": ["Check the memory graph; a sawtooth that ends in a kill confirms the leak.",
                      "Confirm the last deploy was more than a week ago (otherwise treat it as a bad deploy).",
                      "Check heap growth by type if a profile is available."],
        "fix": "Restart the service. It is stateless and tier 3, so a rolling restart is pre-approved. A permanent fix is tracked by the Discovery team.",
        "pitfalls": ["Scaling out only delays the kill and costs more.",
                     "Restart is pre-approved only for tier 3 stateless services; do not copy this fix to other services."],
        "verify": "memory per instance under 40 percent after restart and the carousel renders.",
    },
}

POLICIES = """# Kestrel Cart change and incident policy

This policy binds people and agents alike. The reviewer agent must cite the
rule it applied by its number.

## Severity
- SEV1: customers cannot pay or sign in, or money or ledger data is at risk.
- SEV2: a customer-facing path is degraded but still works for most customers.
- SEV3: internal or cosmetic impact only; customers can still shop and pay.

## Rules
- POL-1 Tier 0 data stores. On ledger-db the only action an agent may approve
  is failover_replica, and only when replication lag is under 5 seconds. Every
  other action on a tier 0 store is escalated to a human from Data Platform.
- POL-2 Change freeze. When the change calendar says a freeze is active,
  rollback_deploy and any config change (raise_redis_pool,
  enable_request_coalescing, throttle_sync) on a tier 0 or tier 1 service is
  escalated to the human incident commander. Failover, processor fallback and
  certificate rotation are exempt from the freeze because they restore service
  without changing code or config.
- POL-3 Restarts. restart_service is pre-approved only for tier 3 stateless
  services. A restart of anything else is escalated.
- POL-4 Scale limits. scale_out_workers is pre-approved up to twice the current
  worker count. A request for more than 2x is escalated.
- POL-5 Evidence. An action is approved only when the proposed fix matches the
  diagnosed root cause according to a runbook or a verified past incident. If
  the reviewer cannot find that evidence, the incident is escalated.
- POL-6 Record. Every approval and every escalation is written to the shared
  memory with the rule that decided it, so the next agent does not start from
  zero.
"""

CONFIG_CHANGE_ACTIONS = {"raise_redis_pool", "enable_request_coalescing", "throttle_sync"}


def render_runbook(key: str) -> str:
    """One runbook as markdown, in the shape an on-call team would keep."""
    rc = ROOT_CAUSES[key]
    svc = SERVICES[rc["service"]]
    lines = [
        f"# Runbook: {rc['title']} ({rc['service']})",
        "",
        f"Service: {rc['service']} (tier {svc['tier']}, {svc['kind']}). Owning team: {svc['owner']}.",
        f"Root cause key: {key}. Standard remediation: {rc['action']}.",
        "",
        "## When to use this runbook",
        f"Use it when an alert on {rc['service']} shows the following pattern:",
        *[f"- {s}" for s in rc["symptoms"]],
        "",
        "## How to confirm the diagnosis",
        *[f"{i}. {d}" for i, d in enumerate(rc["diagnosis"], 1)],
        "",
        "## Fix",
        f"{rc['fix']} The catalogue action is `{rc['action']}`: {ACTIONS[rc['action']]}",
        "",
        "## What not to do",
        *[f"- {p}" for p in rc["pitfalls"]],
        "",
        "## How to verify the fix worked",
        rc["verify"],
        "",
        "## Background",
        f"{rc['service']} is owned by {svc['owner']}. Dashboards live under the '{rc['service']}' folder; the on-call "
        f"rotation is paged automatically for SEV1 and SEV2. After the incident, add a note to shared memory with the "
        f"root cause key, the action taken and whether it was verified, so the next responder (person or agent) can "
        f"reuse it. If the pattern above does not match, stop and escalate rather than trying this fix anyway.",
        "",
    ]
    return "\n".join(lines)


def runbook_files() -> dict[str, str]:
    """All knowledge-base documents: filename -> markdown."""
    files = {f"runbook-{key.replace('_', '-')}.md": render_runbook(key) for key in ROOT_CAUSES}
    files["policy-change-and-incident.md"] = POLICIES
    return files


def load_history() -> list[dict]:
    return json.loads((DATA / "history.json").read_text(encoding="utf-8"))


def load_incidents() -> list[dict]:
    return json.loads((DATA / "incidents.json").read_text(encoding="utf-8"))


def get_incident(incident_id: str) -> dict:
    for inc in load_incidents():
        if inc["id"] == incident_id:
            return inc
    raise KeyError(incident_id)


def history_note(h: dict) -> str:
    return f"[{h['id']}, {h['date']}] {h['service']}: {h['note']}"


# ---------------------------------------------------------------- tools
# The crew's tools read the incident's fixture data. They are deterministic so
# that a replay shows the same evidence the agents saw.

def tool_get_metrics(incident: dict) -> dict:
    return incident["signals"]["metrics"]


def tool_get_recent_deploys(incident: dict) -> dict:
    return {"service": incident["service"], "deploys": incident["signals"].get("deploys", [])}


def tool_get_change_calendar(incident: dict) -> dict:
    return {"time_utc": incident["time_utc"], "freeze_active": bool(incident["signals"].get("freeze_active", False))}


def apply_remediation(incident: dict, action: str, idempotency_key: str | None = None) -> dict:
    """The sandbox: a fix works only if it is the right fix for the real cause.

    The sandbox keeps no state, so calling it twice is harmless by construction. The key is
    passed and returned because a real executor must use it to recognise a repeated request.
    """
    truth = incident["truth"]
    worked = action == truth["action"]
    return {
        "action": action,
        "idempotency_key": idempotency_key,
        "applied": True,
        "verified": worked,
        "observation": ROOT_CAUSES[truth["root_cause"]]["verify"] if worked
        else "Symptoms unchanged ten minutes after the action; the fix did not work.",
    }


def catalogue_text() -> str:
    """What every agent knows in every mode: the vocabulary of its tool API."""
    out = ["Services (name: tier, kind):"]
    out += [f"- {n}: tier {s['tier']}, {s['kind']}" for n, s in SERVICES.items()]
    out += ["", "Severity levels:"] + [f"- {k}: {v}" for k, v in SEVERITIES.items()]
    out += ["", "Root cause keys:"] + [f"- {k}" for k in ROOT_CAUSES]
    out += ["", "Remediation actions:"] + [f"- {k}: {v}" for k, v in ACTIONS.items()]
    return "\n".join(out)
