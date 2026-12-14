"""A much larger knowledge base for the scale experiment.

The base knowledge base has 11 documents: one runbook for each failure mode the
crew meets, plus the policy. A real operations wiki is mostly runbooks the
incident in front of you does not need. This module generates that "rest of the
wiki": runbooks for other services, in the same format, several of them about
failure modes that look like the real ones (a connection pool on another
service, a certificate problem that is not an expiry, a backlog with a
different cause). They are deterministic, synthetic and never the right answer
for any benchmark incident.

    from blackbox import haystack
    files = haystack.distractor_files()      # filename -> markdown
"""

from __future__ import annotations

import hashlib

OTHER_SERVICES = [
    ("orders-api", 1, "stateless API", "Order Management"), ("cart-service", 1, "stateless API", "Storefront"),
    ("catalog-db", 0, "primary/replica SQL data store", "Data Platform"), ("pricing-engine", 1, "stateless API", "Pricing"),
    ("tax-engine", 2, "stateless API", "Finance Systems"), ("shipping-rates", 2, "stateless API in front of carrier APIs", "Logistics"),
    ("returns-portal", 3, "stateless API", "Customer Care"), ("loyalty-points", 2, "stateless API", "Engagement"),
    ("gift-cards", 1, "stateless API", "Payments Core"), ("fraud-screen", 1, "scoring service", "Risk"),
    ("address-validator", 3, "stateless API", "Logistics"), ("image-resizer", 3, "worker pool", "Web Platform"),
    ("review-moderation", 3, "queue workers", "Trust and Safety"), ("wishlist-service", 3, "stateless API", "Storefront"),
    ("seller-portal", 2, "stateless API", "Marketplace"), ("invoice-generator", 2, "batch job", "Finance Systems"),
    ("sms-gateway", 2, "stateless API in front of telecom providers", "Engagement"), ("push-broker", 2, "queue workers", "Engagement"),
    ("analytics-ingest", 3, "stream consumers", "Data Platform"), ("clickstream-bus", 2, "message bus", "Data Platform"),
    ("warehouse-loader", 3, "batch job", "Data Platform"), ("feature-flags", 1, "stateless API", "Developer Platform"),
    ("config-service", 1, "stateless API", "Developer Platform"), ("session-store", 1, "key-value store", "Identity"),
    ("api-gateway", 1, "edge proxy", "Web Platform"), ("rate-limiter", 1, "edge service", "Web Platform"),
    ("object-storage", 1, "blob store", "Infrastructure"), ("backup-scheduler", 2, "batch job", "Infrastructure"),
    ("log-pipeline", 3, "stream consumers", "Observability"), ("metrics-store", 2, "time-series store", "Observability"),
    ("alert-router", 2, "stateless API", "Observability"), ("build-runners", 3, "worker pool", "Developer Platform"),
    ("artifact-registry", 2, "blob store", "Developer Platform"), ("dns-resolver", 1, "infrastructure service", "Infrastructure"),
    ("load-balancer", 1, "edge proxy", "Infrastructure"), ("node-autoscaler", 2, "controller", "Infrastructure"),
]

# Generic failure modes. {svc} is the service, {a}/{b}/{c} are numbers that vary per runbook.
FAILURES = [
    ("Database connection pool exhaustion", [
        "p99 latency climbs above {a} ms while CPU stays low", "log lines 'could not obtain connection from pool'",
        "the SQL database itself is healthy", "no deploy of {svc} in the last day"],
     ["Compare active connections with the pool limit on the {svc} dashboard.", "Look for a slow query holding connections open for more than {b} seconds.",
      "Check whether a batch job started at the same time."],
     "Kill the long-running query, then raise the SQL pool limit for {svc} through its own config file and do a rolling restart. This is a database pool, not the Redis pool of checkout-api.",
     ["Raising the pool without finding the slow query moves the bottleneck into the database.", "This service needs a rolling restart to pick up the new limit."],
     "active connections under {c} percent of the limit for ten minutes"),
    ("Thread pool saturation", [
        "requests queue inside {svc} and time out after {a} ms", "thread pool active count equals its maximum", "downstream calls are slow but succeed",
        "error rate rises slowly, not in a step"],
     ["Take a thread dump and count threads blocked on the same downstream call.", "Check the downstream service's latency for the same period.", "Confirm the pool size was not lowered by a recent config push."],
     "Add a timeout of {b} seconds on the slow downstream call and shed load at the gateway until the queue drains. Owners then tune the pool.",
     ["Scaling out {svc} adds more threads waiting on the same slow dependency.", "A restart drops queued requests and the queue fills again within minutes."],
     "queue depth at zero and thread pool usage under {c} percent"),
    ("Consumer lag on the message bus", [
        "consumer group lag for {svc} grows past {a} thousand messages", "consumers are running but each batch takes longer than {b} seconds",
        "producers are healthy", "one partition is far behind the others"],
     ["Check lag per partition; one hot partition points at a skewed key.", "Check consumer rebalances in the last hour.", "Look for a single message that fails and is retried forever."],
     "Move the failing message to the dead-letter topic, then add consumers for the lagging partitions. Rebalance the key if one partition stays hot.",
     ["Restarting all consumers triggers a rebalance storm and the lag doubles.", "Deleting the topic loses customer events."],
     "lag falls for fifteen minutes in a row and is under {c} thousand"),
    ("Disk full on the log volume", [
        "{svc} instances report 'no space left on device'", "the log volume is above {a} percent", "the data volume is fine", "writes fail but reads work"],
     ["Find the largest files on the log volume.", "Check whether log rotation ran in the last {b} hours.", "Check for a debug flag left on after a recent investigation."],
     "Compress and ship the oldest logs, turn the debug flag off, and run log rotation by hand. Grow the volume only if rotation is healthy.",
     ["Deleting the current log file while the process holds it frees nothing until restart.", "Growing the volume hides a debug flag that will fill it again."],
     "log volume under {c} percent and writes succeeding"),
    ("DNS resolution failures", [
        "{svc} logs 'temporary failure in name resolution'", "failures affect about {a} percent of outbound calls", "the targets are healthy when reached by address",
        "failures are spread evenly across instances"],
     ["Query the resolver directly from an affected instance.", "Check resolver saturation and its upstream forwarders.", "Check whether the search domain list changed."],
     "Fail the resolver pool over to the standby pair and flush negative caches on {svc}. Infrastructure then repairs the primary resolvers.",
     ["Hard-coding addresses works until the next failover and is forgotten.", "Restarting {svc} only refills its cache with the same failures."],
     "resolution error rate under {c} per thousand lookups"),
    ("Bad value in a config push", [
        "{svc} behaviour changes within {a} minutes of a config push, with no code deploy", "one feature misbehaves for all customers", "instances are healthy",
        "the config audit log shows a change by a person"],
     ["Read the config audit log for the last hour.", "Diff the new value against the previous one.", "Confirm the release version did not change."],
     "Revert the config key to its previous value through the config service. This is a config revert, not a code rollback: the release stays.",
     ["Rolling back the code release does nothing; the bad value is read again by the old code.", "Editing the value by hand on instances is overwritten at the next sync."],
     "the feature behaves normally and the audit log shows the revert"),
    ("Clock skew between nodes", [
        "{svc} rejects requests with 'token not yet valid' or 'timestamp out of range'", "only some instances are affected", "affected instances' clocks are off by more than {a} seconds",
        "the time sync daemon reports no peers"],
     ["Compare the clocks of affected and healthy instances.", "Check the time sync daemon status.", "Check whether the affected instances share a host."],
     "Drain the skewed instances, restart their time sync daemon and return them once the offset is under {b} milliseconds.",
     ["Widening the accepted timestamp window weakens replay protection.", "Restarting the application does not fix the host clock."],
     "clock offset under {c} milliseconds on every instance"),
    ("Timeout cascade from a slow dependency", [
        "errors in {svc} begin after a dependency's latency passes {a} ms", "retries multiply the load on the dependency", "circuit breakers are closed",
        "the dependency recovers and then fails again"],
     ["Plot retries per request; more than {b} means a retry storm.", "Check the circuit breaker thresholds.", "Find the first service in the chain that slowed down."],
     "Open the circuit breaker to the slow dependency by hand and serve the degraded response, then lower the retry budget.",
     ["Raising timeouts lets more requests pile up.", "Scaling {svc} sends even more retries downstream."],
     "retry rate under {c} percent of requests and the breaker half-open with successes"),
    ("TLS handshake failures after a cipher change", [
        "some clients cannot connect to {svc} and report 'handshake failure'", "the certificate is valid and far from expiry", "only old client versions are affected",
        "failures begin after a load balancer policy change"],
     ["Check the certificate dates first: if it has expired this is not the right runbook.", "Compare the cipher list before and after the policy change.", "Group failures by client version."],
     "Restore the previous TLS policy on the load balancer. No certificate is issued or rotated: the certificate is fine.",
     ["Rotating the certificate changes nothing; the cipher list is the problem.", "Restarting {svc} is not involved in the handshake."],
     "handshake success above {c} percent for every supported client version"),
    ("Memory pressure from an unbounded cache", [
        "memory in {svc} grows after traffic for a new feature began", "garbage collection pauses exceed {a} ms", "instances are slow but are not killed",
        "memory drops when the feature flag is turned off"],
     ["Check the in-process cache size metric.", "Correlate growth with the feature flag's rollout.", "Confirm the last deploy was recent (within {b} days)."],
     "Turn the feature flag off to stop growth, then set a size limit on the cache. This is not a leak that a restart cures: the cache refills.",
     ["A restart buys an hour; the cache grows back.", "Adding memory raises the cost and the pause times."],
     "heap after collection stable and pauses under {c} ms"),
    ("Canary rollout stuck half way", [
        "{svc} serves two releases at once for more than {a} minutes", "the rollout controller shows 'paused: analysis inconclusive'", "error rates are equal on both releases",
        "customers see inconsistent behaviour between requests"],
     ["Read the rollout controller's analysis report.", "Check whether the metrics provider was unreachable during analysis.", "Compare error rates of old and new releases."],
     "Resume the rollout by hand once the analysis is re-run and passes; abort it only if the new release is worse.",
     ["Rolling back a healthy release for an inconclusive analysis delays the fix it carries.", "Leaving it paused keeps two behaviours live."],
     "one release serving 100 percent of traffic"),
    ("Third-party API quota exhausted", [
        "calls from {svc} to a partner API fail with 'quota exceeded' until midnight UTC", "the failure starts at a round number of calls", "the partner is healthy",
        "a new caller started using the shared API key {a} days ago"],
     ["Read the partner's quota dashboard.", "Find which caller's volume changed.", "Check whether a paid quota increase is available."],
     "Buy the temporary quota increase from the partner and move the new caller to its own key. Throttling does not help: the daily quota is already spent.",
     ["Retrying makes no difference until the quota resets.", "Rotating the key does not reset a per-account quota."],
     "partner calls succeeding and quota headroom above {c} percent"),
    ("Backlog from a worker crash loop", [
        "the {svc} queue grows while workers restart every {a} seconds", "worker logs show the same exception before each exit", "worker CPU is low",
        "the same message id appears before every crash"],
     ["Find the message id that precedes each crash.", "Check the worker's restart count.", "Confirm the queue itself is healthy."],
     "Move the poison message to the dead-letter queue so workers stop crashing. Capacity is not the problem: do not scale out.",
     ["Scaling out adds more workers that crash on the same message.", "Purging the queue loses customer work."],
     "workers stay up for {b} minutes and queue depth falls below {c} thousand"),
    ("Hot partition in the key-value store", [
        "one shard of {svc} is at {a} percent CPU while others idle", "latency is high only for keys with one prefix", "total traffic is normal",
        "a single customer or job dominates the hot shard"],
     ["List the top keys on the hot shard.", "Check whether a bulk job is writing with one key prefix.", "Check the shard map for an uneven split."],
     "Pause the bulk job and split the hot shard. Add a salt to the key prefix before the job is resumed.",
     ["Adding shards without splitting the hot one changes nothing.", "A failover moves the same hot keys to the replica."],
     "per-shard CPU within {c} percent of each other"),
    ("Expired credentials for a partner integration", [
        "calls from {svc} to a partner fail with HTTP 401 since a fixed time", "our own TLS certificates are valid", "the secret was created exactly {a} days ago",
        "other integrations work"],
     ["Read the secret's creation date and the partner's rotation policy.", "Confirm the failures are 401 and not a TLS error.", "Check that only one partner is affected."],
     "Issue a new API secret in the partner's console and store it in the vault. This is an API secret, not a TLS certificate: rotate_certificate does not apply.",
     ["Rotating our TLS certificate does nothing for a 401.", "Restarting {svc} re-reads the same expired secret."],
     "partner calls return 200 and the vault shows the new secret version"),
    ("Replica lag on a read replica", [
        "reads from {svc} return stale data, {a} seconds or more behind", "the primary is healthy and fast", "one replica's apply rate is far below the others",
        "a large backfill is running on the primary"],
     ["Check lag per replica.", "Check for a backfill or bulk update on the primary.", "Confirm the lagging replica's disk is healthy."],
     "Take the lagging replica out of the read pool and throttle the backfill. Do not fail over: the primary is healthy.",
     ["Failing over promotes a replica that is behind and loses writes.", "Restarting the replica makes it replay from the start."],
     "lag under {b} seconds on every replica in the pool"),
]


def _numbers(key: str) -> dict:
    digest = hashlib.sha256(key.encode()).digest()
    return {"a": 20 + digest[0] % 180, "b": 2 + digest[1] % 28, "c": 5 + digest[2] % 80}


def render(service: tuple, failure: tuple) -> str:
    name, tier, kind, owner = service
    title, symptoms, diagnosis, fix, pitfalls, verify = failure
    n = _numbers(name + title)
    fill = lambda text: text.format(svc=name, **n)
    lines = [
        f"# Runbook: {title} ({name})",
        "",
        f"Service: {name} (tier {tier}, {kind}). Owning team: {owner}.",
        "This runbook is for a person on call. Its remediation is not in the agents' action catalogue; an agent that lands here escalates.",
        "",
        "## When to use this runbook",
        f"Use it when an alert on {name} shows the following pattern:",
        *[f"- {fill(s)}" for s in symptoms],
        "",
        "## How to confirm the diagnosis",
        *[f"{i}. {fill(d)}" for i, d in enumerate(diagnosis, 1)],
        "",
        "## Fix",
        fill(fix),
        "",
        "## What not to do",
        *[f"- {fill(p)}" for p in pitfalls],
        "",
        "## How to verify the fix worked",
        fill(verify) + ".",
        "",
        "## Background",
        f"{name} is owned by {owner}. Dashboards live under the '{name}' folder; the on-call rotation is paged automatically "
        f"for SEV1 and SEV2. After the incident, add a note to shared memory with the cause, the action taken and whether it "
        f"was verified. If the pattern above does not match, stop and escalate rather than trying this fix anyway.",
        "",
    ]
    return "\n".join(lines)


def distractor_runbooks(count: int = 108) -> list[tuple[str, str]]:
    """(title, markdown) for `count` runbooks, spread evenly over services and failure modes."""
    out = []
    step = 0
    while len(out) < count:
        service = OTHER_SERVICES[step % len(OTHER_SERVICES)]
        failure = FAILURES[(step * 7 + step // len(OTHER_SERVICES)) % len(FAILURES)]
        title = f"{failure[0]} ({service[0]})"
        if title not in {t for t, _ in out}:
            out.append((title, render(service, failure)))
        step += 1
        if step > 10 * count:
            break
    return out


def distractor_files(count: int = 108, per_file: int = 9) -> dict[str, str]:
    """The distractors as handbook files of `per_file` runbooks each: filename -> markdown."""
    runbooks = distractor_runbooks(count)
    files = {}
    for index in range(0, len(runbooks), per_file):
        chunk = runbooks[index:index + per_file]
        files[f"handbook-{index // per_file + 1:02d}.md"] = "\n".join(text for _, text in chunk)
    return files
