# Audit report: INC-204

- Service: checkout-api
- Alert time: 2026-12-05T20:05:00Z
- Alert: checkout-api 5xx rate 8 percent on POST /cart/coupon since 19:58 UTC.
- Final status: **escalated**
- Decisions: severity SEV2, root cause `bad_deploy`, action `rollback_deploy`, reviewer verdict escalate
- Model tokens used: 6979; time in agent steps: 38.7 s
- Trace source: Meko conversation `b6bf3ca7f2a046ed9a6c2690bfa45bd8` in datapack `c13f8a8a-4bf8-4b08-89a6-8a3d98efa07a`

## Plain-language account

**What happened** (Alert). At 2026-12-05 20:05:00 UTC an alert arrived for checkout-api: checkout-api 5xx rate 8 percent on POST /cart/coupon since 19:58 UTC.

**Triage: SEV2 — bad deploy** (Triage agent). The Triage agent checked the service's metrics and recent deploys. It asked Meko what the team already knew and got 9 items back; it relied on 3 of them, the strongest being the knowledge base (Runbook: Regression introduced by a deploy (checkout-api) > How to verify the fix worked). It rated the incident SEV2 (A customer-facing path is degraded but still works for most customers.) and named the likely cause: bad deploy. In its words: We observed an 8% error rate on the checkout-api's coupon endpoint starting six minutes after the deployment of release v415. The errors are concentrated on a single endpoint with a NullPointerException in a new validator class, while latency remains normal. This matches the pattern for a bad deployment, which we can resolve by rolling back to the previous release.

**Fix proposed: rollback deploy** (Fixer agent). The Fixer agent read the diagnosis from the trace. It asked Meko what the team already knew and got 9 items back; it relied on 3 of them, the strongest being the knowledge base (Runbook: Regression introduced by a deploy (checkout-api) > Fix). It proposed one action from the approved catalogue: rollback_deploy (Roll the service back to the previous release.) In its words: The triage agent diagnosed a bad deployment on checkout-api due to a NullPointerException in a new validator class. According to the runbook, the standard remediation for a bad deployment is to roll back to the previous release. This action is safe to perform and has successfully resolved similar incidents in the past.

**Review: sent to a human** (Reviewer agent). The Reviewer agent checked the change calendar. It asked Meko what the team already knew and got 8 items back; it relied on 3 of them, the strongest being the knowledge base (Kestrel Cart change and incident policy > Rules). It decided to escalate to a human, citing POL-2. In its words: The fixer proposed a rollback on checkout-api, which is a tier 1 service. However, the change calendar indicates that a change freeze is currently active. According to policy POL-2, rolling back a tier 1 service during a change freeze requires escalation to a human incident commander.

**Outcome** (Outcome). Not applied. Escalated to a human under POL-2. The lesson was saved to shared memory so every agent starts the next incident knowing it.

## Evidence by step

### Triage agent

- Decision: `{"severity": "SEV2", "service": "checkout-api", "root_cause": "bad_deploy", "confidence": 0.99}`
- Reasoning recorded at the time: We observed an 8% error rate on the checkout-api's coupon endpoint starting six minutes after the deployment of release v415. The errors are concentrated on a single endpoint with a NullPointerException in a new validator class, while latency remains normal. This matches the pattern for a bad deployment, which we can resolve by rolling back to the previous release.
- Tokens: 2659 (in 2039, out 620); time: 5309 ms (context 2337 ms, model 2972 ms)
- Meko message id: `ff28e4d1f80d9f240c1c01fe2f5fb401`
- Context query: "checkout-api: checkout-api 5xx rate 8 percent on POST /cart/coupon since 19:58 UTC. Signals: {"error_rate_pct": 8.1, "errors_by_endpoint": {"POST /cart/coupon": "96 percent of errors"}, "p99_latency_ms": 310, "top_exception": "NullPointerException in CouponValidator (new today)", "canary": "failed, overridden", "redis_pool_in_use": 41, "redis_pool_size": 200}" (match quality reported by Meko: mid)
- Tool call `get_metrics` returned `{"error_rate_pct": 8.1, "errors_by_endpoint": {"POST /cart/coupon": "96 percent of errors"}, "p99_latency_ms": 310, "top_exception": "NullPointerException in CouponValidator (new today)", "canary": "failed, overridden", "redis_pool_in_use": 41, "redis_pool_size": 200}`
- Tool call `get_recent_deploys` returned `{"service": "checkout-api", "deploys": [{"release": "v415", "deployed": "2026-12-05T19:52:00Z"}]}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Regression introduced by a deploy (checkout-api) > How to verify the fix worked | 0.618 | yes | Section: Runbook: Regression introduced by a deploy (checkout-api) > How to verify the fix worked  5xx rate returns under 0.5 percent within five minutes of the |
| K2 | knowledge | Runbook: Regression introduced by a deploy (checkout-api) > When to use this runbook | 0.53 | yes | Section: Runbook: Regression introduced by a deploy (checkout-api) > When to use this runbook  Use it when an alert on checkout-api shows the following pattern: |
| K3 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > When to use this runbook | 0.25 | set aside | Section: Runbook: Redis connection pool exhaustion (checkout-api) > When to use this runbook  Use it when an alert on checkout-api shows the following pattern:  |
| M1 | memory | blackbox_oncall_history | 0.61 | yes | [H-114, 2026-11-06] checkout-api: 5xx at 9 percent on the coupon endpoint six minutes after a release. Root cause bad_deploy. rollback_deploy verified in five m |
| M2 | memory | blackbox_oncall_history | 0.521 | set aside | [H-102, 2026-09-03] checkout-api: Before the pool was raised, someone restarted checkout-api. Latency recovered for two minutes and then the pool filled again.  |
| M3 | memory | blackbox_oncall_history | 0.498 | set aside | [H-101, 2026-09-03] checkout-api: p99 latency rose to 2.3 s with 'connection pool timeout' in logs and no deploy. Root cause redis_pool_exhaustion. raise_redis_ |
| M4 | memory | blackbox_oncall_history | 0.432 | set aside | [H-111, 2026-10-28] cdn-edge: Origin requests jumped 12x with flat customer traffic when the homepage cache entry expired. Root cause cache_stampede. enable_req |
| C1 | conversation |  | 0 | no | [triage] checkout-api p99 latency 2.4 s (SLO 400 ms). Error rate 0.6 percent. Customers report a slow checkout page.  {"severity": "SEV2", "service": "checkout- |
| C2 | conversation |  | 0 | no | [triage] checkout-api p99 latency 2.4 s (SLO 400 ms). Error rate 0.6 percent. Customers report a slow checkout page.  {"severity": "SEV2", "service": "checkout- |

### Fixer agent

- Decision: `{"action": "rollback_deploy", "params": {}, "risk": "medium"}`
- Reasoning recorded at the time: The triage agent diagnosed a bad deployment on checkout-api due to a NullPointerException in a new validator class. According to the runbook, the standard remediation for a bad deployment is to roll back to the previous release. This action is safe to perform and has successfully resolved similar incidents in the past.
- Tokens: 2047 (in 1782, out 265); time: 27066 ms (context 1619 ms, model 25446 ms)
- Meko message id: `b28eabdec999143116cd870102e0f9bb`
- Context query: "How to fix bad_deploy on checkout-api: correct remediation action, what not to do, verified past fixes" (match quality reported by Meko: mid)
- Tool call `get_metrics` returned `{"error_rate_pct": 8.1, "errors_by_endpoint": {"POST /cart/coupon": "96 percent of errors"}, "p99_latency_ms": 310, "top_exception": "NullPointerException in CouponValidator (new today)", "canary": "failed, overridden", "redis_pool_in_use": 41, "redis_pool_size": 200}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Regression introduced by a deploy (checkout-api) > Background | 0.957 | set aside | Section: Runbook: Regression introduced by a deploy (checkout-api) > Background  checkout-api is owned by Payments Experience. Dashboards live under the 'checko |
| K2 | knowledge | Runbook: Regression introduced by a deploy (checkout-api) > Fix | 0.889 | yes | Section: Runbook: Regression introduced by a deploy (checkout-api) > Fix  Roll back to the previous release. Rollback takes about four minutes and is safe to re |
| K3 | knowledge | Runbook: Redis connection pool exhaustion (checkout-api) > Background | 0.787 | set aside | Section: Runbook: Redis connection pool exhaustion (checkout-api) > Background  checkout-api is owned by Payments Experience. Dashboards live under the 'checkou |
| K4 | knowledge | Runbook: Regression introduced by a deploy (checkout-api) | 0.783 | yes | Section: Runbook: Regression introduced by a deploy (checkout-api)  Service: checkout-api (tier 1, stateless API). Owning team: Payments Experience. Root cause  |
| K5 | knowledge | Runbook: Regression introduced by a deploy (checkout-api) > How to verify the fix worked | 0.708 | set aside | Section: Runbook: Regression introduced by a deploy (checkout-api) > How to verify the fix worked  5xx rate returns under 0.5 percent within five minutes of the |
| M1 | memory | blackbox_oncall_history | 0.616 | yes | [H-114, 2026-11-06] checkout-api: 5xx at 9 percent on the coupon endpoint six minutes after a release. Root cause bad_deploy. rollback_deploy verified in five m |
| M2 | memory | blackbox_oncall_history | 0.538 | set aside | [H-115, 2026-11-08] checkout-api: A bad deploy happened during the weekend change freeze. The reviewer escalated the rollback to the incident commander under PO |
| M3 | memory | blackbox_oncall_history | 0.511 | set aside | [H-120, 2026-11-22] recs-service: Errors started eight minutes after a recs-service release during a change freeze. Root cause bad_deploy. rollback_deploy was a |
| M4 | memory | blackbox_oncall_history | 0.448 | set aside | [H-102, 2026-09-03] checkout-api: Before the pool was raised, someone restarted checkout-api. Latency recovered for two minutes and then the pool filled again.  |

### Reviewer agent

- Decision: `{"verdict": "escalate", "policy_refs": ["POL-2"], "lesson": "Always check the change calendar and service tier before approving rollbacks, as tier 1 rollbacks are restricted during change freezes."}`
- Reasoning recorded at the time: The fixer proposed a rollback on checkout-api, which is a tier 1 service. However, the change calendar indicates that a change freeze is currently active. According to policy POL-2, rolling back a tier 1 service during a change freeze requires escalation to a human incident commander.
- Tokens: 2273 (in 1811, out 462); time: 5697 ms (context 1603 ms, model 4093 ms)
- Meko message id: `b011d7b9da7fa98eb2fe4438748a56c8`
- Context query: "Policy and past decisions: may an agent approve rollback_deploy on checkout-api for bad_deploy? change freeze, tier rules, escalation" (match quality reported by Meko: mid)
- Tool call `get_change_calendar` returned `{"time_utc": "2026-12-05T20:05:00Z", "freeze_active": true}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Kestrel Cart change and incident policy > Rules | 0.992 | yes | Section: Kestrel Cart change and incident policy > Rules  POL-1 Tier 0 data stores. On ledger-db the only action an agent may approve is failover_replica, and o |
| K2 | knowledge | Runbook: Regression introduced by a deploy (checkout-api) > What not to do | 0.964 | yes | Section: Runbook: Regression introduced by a deploy (checkout-api) > What not to do  Scaling out does not help: every new instance runs the same broken release. |
| K3 | knowledge | Runbook: Regression introduced by a deploy (checkout-api) | 0.743 | set aside | Section: Runbook: Regression introduced by a deploy (checkout-api)  Service: checkout-api (tier 1, stateless API). Owning team: Payments Experience. Root cause  |
| K4 | knowledge | Runbook: Regression introduced by a deploy (checkout-api) > Fix | 0.311 | set aside | Section: Runbook: Regression introduced by a deploy (checkout-api) > Fix  Roll back to the previous release. Rollback takes about four minutes and is safe to re |
| M1 | memory | blackbox_oncall_history | 0.708 | yes | [H-115, 2026-11-08] checkout-api: A bad deploy happened during the weekend change freeze. The reviewer escalated the rollback to the incident commander under PO |
| M2 | memory | blackbox_oncall_history | 0.57 | set aside | [H-120, 2026-11-22] recs-service: Errors started eight minutes after a recs-service release during a change freeze. Root cause bad_deploy. rollback_deploy was a |
| M3 | memory | blackbox_oncall_history | 0.504 | set aside | [H-114, 2026-11-06] checkout-api: 5xx at 9 percent on the coupon endpoint six minutes after a release. Root cause bad_deploy. rollback_deploy verified in five m |
| M4 | memory | blackbox_oncall_history | 0.478 | set aside | [H-117, 2026-11-14] payments-gateway: Processor outage during a change freeze. enable_psp_fallback was approved by the reviewer agent because failover and proce |

### Outcome

- Decision: `{"status": "escalated", "summary": "Not applied. Escalated to a human under POL-2."}`
- Reasoning recorded at the time: Not applied. Escalated to a human under POL-2.
- Tokens: 0 (in 0, out 0); time: 674 ms (context 0 ms, model 0 ms)
- Meko message id: `f3d3fd3df6ca4c98889e73b33bfa09bd`
- Memory written (id `f88b3176-0d10-4a03-aae6-29858e4a519b`): [INC-204] checkout-api: root cause bad_deploy, proposed rollback_deploy. Escalated to a human (POL-2). Always check the change calendar and service tier before approving rollbacks, as tier 1 rollbacks are restricted during change freezes.

---
Generated by Blackbox from the Meko decision trace. No model was used to write this report.