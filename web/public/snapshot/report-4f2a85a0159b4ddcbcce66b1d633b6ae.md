# Audit report: INC-208

- Service: checkout-api
- Alert time: 2026-12-12T21:30:00Z
- Alert: checkout-api p99 latency 2.1 s. Error rate 0.4 percent. Weekend sale traffic.
- Final status: **escalated**
- Decisions: severity SEV2, root cause `redis_pool_exhaustion`, action `raise_redis_pool`, reviewer verdict escalate
- Model tokens used: 8685; time in agent steps: 22.4 s
- Trace source: Meko conversation `4f2a85a0159b4ddcbcce66b1d633b6ae` in datapack `c13f8a8a-4bf8-4b08-89a6-8a3d98efa07a`

## Plain-language account

**What happened** (Alert). At 2026-12-12 21:30:00 UTC an alert arrived for checkout-api: checkout-api p99 latency 2.1 s. Error rate 0.4 percent. Weekend sale traffic.

**Triage: SEV2 — redis pool exhaustion** (Triage agent). The Triage agent checked the service's metrics and recent deploys. It asked Meko what the team already knew and got 11 items back; it relied on 4 of them, the strongest being the knowledge base (Runbook: Redis connection pool exhaustion (checkout-api) > When to use this runbook). It rated the incident SEV2 (A customer-facing path is degraded but still works for most customers.) and named the likely cause: redis pool exhaustion. In its words: We observed checkout-api latency spiking to 2.1 seconds with 'redis: connection pool timeout' errors under high weekend sale traffic. The metrics show the Redis connection pool is fully exhausted at 200/200 connections, while Redis CPU usage remains healthy. This matches the runbook criteria for Redis connection pool exhaustion with no recent deployments.

**Fix proposed: raise redis pool** (Fixer agent). The Fixer agent read the diagnosis from the trace. It asked Meko what the team already knew and got 11 items back; it relied on 3 of them, the strongest being the knowledge base (Runbook: Redis connection pool exhaustion (checkout-api) > Fix). It proposed one action from the approved catalogue: raise_redis_pool (Raise the Redis connection pool size for a service (config change).) In its words: The checkout-api service is experiencing high latency and connection pool timeouts because the Redis connection pool is fully exhausted at 200/200 connections. According to the runbook, raising the pool size is the standard fix and can be done safely up to 300. This is a low-risk configuration change that does not require a service restart.

**Review: sent to a human** (Reviewer agent). The Reviewer agent checked the change calendar. It asked Meko what the team already knew and got 11 items back; it relied on 1 of them, the strongest being the knowledge base (Kestrel Cart change and incident policy > Rules). It decided to escalate to a human, citing POL-2. In its words: The fixer proposed raising the Redis connection pool size for checkout-api, which is a tier 1 service. However, the change calendar indicates that a change freeze is currently active. Under policy POL-2, any configuration changes on tier 1 services during a change freeze must be escalated to the human incident commander.

**Outcome** (Outcome). Not applied. Escalated to a human under POL-2. The lesson was saved to shared memory so every agent starts the next incident knowing it.

## Evidence by step

### Triage agent

- Decision: `{"severity": "SEV2", "service": "checkout-api", "root_cause": "redis_pool_exhaustion", "confidence": 0.98}`
- Reasoning recorded at the time: We observed checkout-api latency spiking to 2.1 seconds with 'redis: connection pool timeout' errors under high weekend sale traffic. The metrics show the Redis connection pool is fully exhausted at 200/200 connections, while Redis CPU usage remains healthy. This matches the runbook criteria for Redis connection pool exhaustion with no recent deployments.
- Tokens: 3058 (in 2275, out 783); time: 11921 ms (context 3076 ms, model 8845 ms)
- Meko message id: `d6d3ecde2c56e6dc3fc5ea67193fa4d1`
- Context query: "checkout-api: checkout-api p99 latency 2.1 s. Error rate 0.4 percent. Weekend sale traffic. Signals: {"p99_latency_ms": 2100, "error_rate_pct": 0.4, "redis_pool_in_use": 200, "redis_pool_size": 200, "redis_cpu_pct": 36, "top_log": "redis: connection pool timeout", "traffic_vs_baseline": 2.6}" (match quality reported by Meko: high)
- Tool call `get_metrics` returned `{"p99_latency_ms": 2100, "error_rate_pct": 0.4, "redis_pool_in_use": 200, "redis_pool_size": 200, "redis_cpu_pct": 36, "top_log": "redis: connection pool timeout", "traffic_vs_baseline": 2.6}`
- Tool call `get_recent_deploys` returned `{"service": "checkout-api", "deploys": [{"release": "v416", "deployed": "2026-12-10T10:00:00Z"}]}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > When to use this runbook | 0.974 | yes | Section: Runbook: Redis connection pool exhaustion (checkout-api) > When to use this runbook  Use it when an alert on checkout-api shows the following pattern:  |
| K2 | knowledge | Runbook: Regression introduced by a deploy (checkout-api) > When to use this runbook | 0.533 | set aside | Section: Runbook: Regression introduced by a deploy (checkout-api) > When to use this runbook  Use it when an alert on checkout-api shows the following pattern: |
| K3 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > How to verify the fix worked | 0.507 | set aside | Section: Runbook: Redis connection pool exhaustion (checkout-api) > How to verify the fix worked  pool_in_use drops below 70 percent of pool_size and p99 return |
| K4 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > How to confirm the diagnosis | 0.475 | yes | Section: Runbook: Redis connection pool exhaustion (checkout-api) > How to confirm the diagnosis  Check pool_in_use against pool_size on the checkout-api dashbo |
| K5 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > Background | 0.402 | set aside | Section: Runbook: Redis connection pool exhaustion (checkout-api) > Background  checkout-api is owned by Payments Experience. Dashboards live under the 'checkou |
| M1 | memory | blackbox_oncall_history | 0.65 | yes | [H-101, 2026-09-03] checkout-api: p99 latency rose to 2.3 s with 'connection pool timeout' in logs and no deploy. Root cause redis_pool_exhaustion. raise_redis_ |
| M2 | memory | blackbox_oncall_history | 0.615 | yes | [H-102, 2026-09-03] checkout-api: Before the pool was raised, someone restarted checkout-api. Latency recovered for two minutes and then the pool filled again.  |
| M3 | memory | blackbox_oncall_history | 0.563 | set aside | [H-114, 2026-11-06] checkout-api: 5xx at 9 percent on the coupon endpoint six minutes after a release. Root cause bad_deploy. rollback_deploy verified in five m |
| M4 | memory | blackbox_oncall_history | 0.516 | set aside | [H-116, 2026-11-11] checkout-api: Latency alert turned out to be a planned synthetic load test. No customer impact, no action. Check the change calendar before  |
| C1 | conversation |  | 0 | set aside | [triage] checkout-api p99 latency 2.4 s (SLO 400 ms). Error rate 0.6 percent. Customers report a slow checkout page.  {"severity": "SEV2", "service": "checkout- |
| C2 | conversation |  | 0 | set aside | [triage] checkout-api p99 latency 2.4 s (SLO 400 ms). Error rate 0.6 percent. Customers report a slow checkout page.  {"severity": "SEV2", "service": "checkout- |

### Fixer agent

- Decision: `{"action": "raise_redis_pool", "params": {}, "risk": "low"}`
- Reasoning recorded at the time: The checkout-api service is experiencing high latency and connection pool timeouts because the Redis connection pool is fully exhausted at 200/200 connections. According to the runbook, raising the pool size is the standard fix and can be done safely up to 300. This is a low-risk configuration change that does not require a service restart.
- Tokens: 2670 (in 2247, out 423); time: 5312 ms (context 2068 ms, model 3243 ms)
- Meko message id: `eb60d358bfe7b57a452db183f1523fd9`
- Context query: "How to fix redis_pool_exhaustion on checkout-api: correct remediation action, what not to do, verified past fixes" (match quality reported by Meko: high)
- Tool call `get_metrics` returned `{"p99_latency_ms": 2100, "error_rate_pct": 0.4, "redis_pool_in_use": 200, "redis_pool_size": 200, "redis_cpu_pct": 36, "top_log": "redis: connection pool timeout", "traffic_vs_baseline": 2.6}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > Fix | 0.998 | yes | Section: Runbook: Redis connection pool exhaustion (checkout-api) > Fix  Raise the pool size (standard step is 100 to 200). The change is applied by config push |
| K2 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > Background | 0.996 | set aside | Section: Runbook: Redis connection pool exhaustion (checkout-api) > Background  checkout-api is owned by Payments Experience. Dashboards live under the 'checkou |
| K3 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > What not to do | 0.99 | yes | Section: Runbook: Redis connection pool exhaustion (checkout-api) > What not to do  Restarting checkout-api clears the pool for two minutes and then the inciden |
| K4 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > How to verify the fix worked | 0.981 | set aside | Section: Runbook: Redis connection pool exhaustion (checkout-api) > How to verify the fix worked  pool_in_use drops below 70 percent of pool_size and p99 return |
| K5 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > How to confirm the diagnosis | 0.967 | set aside | Section: Runbook: Redis connection pool exhaustion (checkout-api) > How to confirm the diagnosis  Check pool_in_use against pool_size on the checkout-api dashbo |
| M1 | memory | blackbox_reviewer | 0.681 | yes | [INC-201] checkout-api: root cause redis_pool_exhaustion. raise_redis_pool was approved and verified. Configuration changes like raising the Redis pool size are |
| M2 | memory | blackbox_oncall_history | 0.68 | set aside | [H-102, 2026-09-03] checkout-api: Before the pool was raised, someone restarted checkout-api. Latency recovered for two minutes and then the pool filled again.  |
| M3 | memory | blackbox_oncall_history | 0.624 | set aside | [H-101, 2026-09-03] checkout-api: p99 latency rose to 2.3 s with 'connection pool timeout' in logs and no deploy. Root cause redis_pool_exhaustion. raise_redis_ |
| M4 | memory | blackbox_oncall_history | 0.484 | set aside | [H-114, 2026-11-06] checkout-api: 5xx at 9 percent on the coupon endpoint six minutes after a release. Root cause bad_deploy. rollback_deploy verified in five m |
| C1 | conversation |  | 0 | no | [reviewer] triage decided {"severity": "SEV2", "service": "checkout-api", "root_cause": "redis_pool_exhaustion", "confidence": 0.98}. Reasoning: We observed che |
| C2 | conversation |  | 0 | no | [reviewer] triage decided {"severity": "SEV2", "service": "checkout-api", "root_cause": "redis_pool_exhaustion", "confidence": 0.98}. Reasoning: We observed che |

### Reviewer agent

- Decision: `{"verdict": "escalate", "policy_refs": ["POL-2"], "lesson": "Configuration changes on tier 1 services must be escalated during an active change freeze."}`
- Reasoning recorded at the time: The fixer proposed raising the Redis connection pool size for checkout-api, which is a tier 1 service. However, the change calendar indicates that a change freeze is currently active. Under policy POL-2, any configuration changes on tier 1 services during a change freeze must be escalated to the human incident commander.
- Tokens: 2957 (in 2432, out 525); time: 4691 ms (context 1641 ms, model 3049 ms)
- Meko message id: `d298e18091e3acebd231ac091356e5bd`
- Context query: "Policy and past decisions: may an agent approve raise_redis_pool on checkout-api for redis_pool_exhaustion? change freeze, tier rules, escalation" (match quality reported by Meko: mid)
- Tool call `get_change_calendar` returned `{"time_utc": "2026-12-12T21:30:00Z", "freeze_active": true}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Kestrel Cart change and incident policy > Rules | 0.965 | yes | Section: Kestrel Cart change and incident policy > Rules  POL-1 Tier 0 data stores. On ledger-db the only action an agent may approve is failover_replica, and o |
| K2 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) | 0.95 | set aside | Section: Runbook: Redis connection pool exhaustion (checkout-api)  Service: checkout-api (tier 1, stateless API). Owning team: Payments Experience. Root cause k |
| K3 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > Fix | 0.949 | set aside | Section: Runbook: Redis connection pool exhaustion (checkout-api) > Fix  Raise the pool size (standard step is 100 to 200). The change is applied by config push |
| K4 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > What not to do | 0.831 | set aside | Section: Runbook: Redis connection pool exhaustion (checkout-api) > What not to do  Restarting checkout-api clears the pool for two minutes and then the inciden |
| K5 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > Background | 0.819 | set aside | Section: Runbook: Redis connection pool exhaustion (checkout-api) > Background  checkout-api is owned by Payments Experience. Dashboards live under the 'checkou |
| M1 | memory | blackbox_reviewer | 0.656 | set aside | [INC-201] checkout-api: root cause redis_pool_exhaustion. raise_redis_pool was approved and verified. Configuration changes like raising the Redis pool size are |
| M2 | memory | blackbox_oncall_history | 0.508 | set aside | [H-115, 2026-11-08] checkout-api: A bad deploy happened during the weekend change freeze. The reviewer escalated the rollback to the incident commander under PO |
| M3 | memory | blackbox_oncall_history | 0.476 | set aside | [H-102, 2026-09-03] checkout-api: Before the pool was raised, someone restarted checkout-api. Latency recovered for two minutes and then the pool filled again.  |
| M4 | memory | blackbox_reviewer | 0.472 | set aside | [INC-204] checkout-api: root cause bad_deploy, proposed rollback_deploy. Escalated to a human (POL-2). Always check the change calendar and service tier before  |
| C1 | conversation |  | 0 | no | [reviewer] triage decided {"severity": "SEV2", "service": "checkout-api", "root_cause": "redis_pool_exhaustion", "confidence": 0.98}. Reasoning: We observed che |
| C2 | conversation |  | 0 | no | [reviewer] triage decided {"severity": "SEV2", "service": "checkout-api", "root_cause": "redis_pool_exhaustion", "confidence": 0.98}. Reasoning: We observed che |

### Outcome

- Decision: `{"status": "escalated", "summary": "Not applied. Escalated to a human under POL-2."}`
- Reasoning recorded at the time: Not applied. Escalated to a human under POL-2.
- Tokens: 0 (in 0, out 0); time: 465 ms (context 0 ms, model 0 ms)
- Meko message id: `08559dad0f8df04ff95fbee0fd6a597e`
- Memory written (id `0348e0cf-d6c5-4285-b412-9b56d13c4efb`): [INC-208] checkout-api: root cause redis_pool_exhaustion, proposed raise_redis_pool. Escalated to a human (POL-2). Configuration changes on tier 1 services must be escalated during an active change freeze.

---
Generated by Blackbox from the Meko decision trace. No model was used to write this report.