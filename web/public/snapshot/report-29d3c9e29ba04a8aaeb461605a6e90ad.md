# Audit report: INC-211

- Service: cdn-edge
- Alert time: 2026-12-15T17:20:00Z
- Alert: Origin CPU saturated. Origin request rate is 11x baseline; pages are slow for many customers.
- Final status: **approved**
- Decisions: severity SEV2, root cause `cache_stampede`, action `enable_request_coalescing`, reviewer verdict approve
- Model tokens used: 6281; time in agent steps: 12.9 s
- Trace source: Meko conversation `29d3c9e29ba04a8aaeb461605a6e90ad` in datapack `c13f8a8a-4bf8-4b08-89a6-8a3d98efa07a`

## Plain-language account

**What happened** (Alert). At 2026-12-15 17:20:00 UTC an alert arrived for cdn-edge: Origin CPU saturated. Origin request rate is 11x baseline; pages are slow for many customers.

**Triage: SEV2 — cache stampede** (Triage agent). The Triage agent checked the service's metrics and recent deploys. It asked Meko what the team already knew and got 8 items back; it relied on 4 of them, the strongest being the knowledge base (Runbook: Cache stampede on a hot key (cdn-edge) > When to use this runbook). It rated the incident SEV2 (A customer-facing path is degraded but still works for most customers.) and named the likely cause: cache stampede. In its words: We observed a massive 11x spike in origin requests and 99% origin CPU utilization while edge traffic remained flat at 1.05x baseline. This occurred immediately after the homepage cache entry expired, causing a classic cache stampede. Enabling request coalescing will collapse these concurrent misses into a single origin request.

**Fix proposed: enable request coalescing** (Fixer agent). The Fixer agent read the diagnosis from the trace. It asked Meko what the team already knew and got 9 items back; it relied on 3 of them, the strongest being the knowledge base (Runbook: Cache stampede on a hot key (cdn-edge) > Fix). It proposed one action from the approved catalogue: enable_request_coalescing (Collapse identical concurrent cache misses into one origin request.) In its words: The triage agent diagnosed a cache stampede on cdn-edge, where origin requests spiked 11x after the homepage cache expired. According to the runbook and past incident history, enabling request coalescing will collapse concurrent cache misses into a single origin request and resolve the CPU saturation. This is a low-risk configuration change that directly addresses the root cause.

**Review: approved** (Reviewer agent). The Reviewer agent checked the change calendar. It asked Meko what the team already knew and got 7 items back; it relied on 3 of them, the strongest being the knowledge base (Kestrel Cart change and incident policy > Rules). It decided to approve the action, citing POL-2. In its words: The triage agent diagnosed a cache stampede on cdn-edge, which is a tier 1 service. The proposed action is to enable request coalescing, which is the standard remediation for this issue. Although POL-2 restricts configuration changes on tier 1 services during a change freeze, the change calendar indicates that no freeze is currently active, so the action is approved.

**Outcome** (Outcome). Applied enable_request_coalescing; the fix was verified. The lesson was saved to shared memory so every agent starts the next incident knowing it.

## Evidence by step

### Triage agent

- Decision: `{"severity": "SEV2", "service": "cdn-edge", "root_cause": "cache_stampede", "confidence": 1}`
- Reasoning recorded at the time: We observed a massive 11x spike in origin requests and 99% origin CPU utilization while edge traffic remained flat at 1.05x baseline. This occurred immediately after the homepage cache entry expired, causing a classic cache stampede. Enabling request coalescing will collapse these concurrent misses into a single origin request.
- Tokens: 2128 (in 1532, out 596); time: 4822 ms (context 2224 ms, model 2597 ms)
- Meko message id: `370829debb152e1015b4bf662dc11d6e`
- Context query: "cdn-edge: Origin CPU saturated. Origin request rate is 11x baseline; pages are slow for many customers. Signals: {"edge_requests_vs_baseline": 1.05, "origin_requests_vs_baseline": 11.2, "cache_hit_ratio_pct": 38, "top_miss_key": "/home (expired 17:18 UTC)", "purge_all_last_hour": false, "origin_cpu_pct": 99}" (match quality reported by Meko: mid)
- Tool call `get_metrics` returned `{"edge_requests_vs_baseline": 1.05, "origin_requests_vs_baseline": 11.2, "cache_hit_ratio_pct": 38, "top_miss_key": "/home (expired 17:18 UTC)", "purge_all_last_hour": false, "origin_cpu_pct": 99}`
- Tool call `get_recent_deploys` returned `{"service": "cdn-edge", "deploys": []}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Cache stampede on a hot key (cdn-edge) > When to use this runbook | 0.933 | yes | Section: Runbook: Cache stampede on a hot key (cdn-edge) > When to use this runbook  Use it when an alert on cdn-edge shows the following pattern:  origin reque |
| K2 | knowledge | Runbook: Cache stampede on a hot key (cdn-edge) > How to verify the fix worked | 0.713 | set aside | Section: Runbook: Cache stampede on a hot key (cdn-edge) > How to verify the fix worked  origin request rate returns to baseline and hit ratio is above 90 perce |
| K3 | knowledge | Runbook: Cache stampede on a hot key (cdn-edge) > How to confirm the diagnosis | 0.379 | yes | Section: Runbook: Cache stampede on a hot key (cdn-edge) > How to confirm the diagnosis  Compare edge requests with origin requests; flat edge traffic with expl |
| K4 | knowledge | Runbook: Cache stampede on a hot key (cdn-edge) > Fix | 0.367 | yes | Section: Runbook: Cache stampede on a hot key (cdn-edge) > Fix  Enable request coalescing so identical concurrent misses wait for one origin fetch. The catalogu |
| M1 | memory | blackbox_oncall_history | 0.683 | yes | [H-111, 2026-10-28] cdn-edge: Origin requests jumped 12x with flat customer traffic when the homepage cache entry expired. Root cause cache_stampede. enable_req |
| M2 | memory | blackbox_oncall_history | 0.472 | set aside | [H-101, 2026-09-03] checkout-api: p99 latency rose to 2.3 s with 'connection pool timeout' in logs and no deploy. Root cause redis_pool_exhaustion. raise_redis_ |
| M3 | memory | blackbox_oncall_history | 0.427 | set aside | [H-103, 2026-09-12] inventory-sync: Supplier API answered 429. Workers were scaled out and the supplier blocked our account for 24 hours. Root cause upstream_ra |
| M4 | memory | blackbox_oncall_history | 0.425 | set aside | [H-109, 2026-10-21] payments-gateway: Card authorisation failures at 35 percent, only on the primary processor, whose status page showed an outage. Root cause p |

### Fixer agent

- Decision: `{"action": "enable_request_coalescing", "params": {}, "risk": "low"}`
- Reasoning recorded at the time: The triage agent diagnosed a cache stampede on cdn-edge, where origin requests spiked 11x after the homepage cache expired. According to the runbook and past incident history, enabling request coalescing will collapse concurrent cache misses into a single origin request and resolve the CPU saturation. This is a low-risk configuration change that directly addresses the root cause.
- Tokens: 1970 (in 1683, out 287); time: 3476 ms (context 1491 ms, model 1984 ms)
- Meko message id: `599da2503662cc4eb106138bfd3bcbf1`
- Context query: "How to fix cache_stampede on cdn-edge: correct remediation action, what not to do, verified past fixes" (match quality reported by Meko: mid)
- Tool call `get_metrics` returned `{"edge_requests_vs_baseline": 1.05, "origin_requests_vs_baseline": 11.2, "cache_hit_ratio_pct": 38, "top_miss_key": "/home (expired 17:18 UTC)", "purge_all_last_hour": false, "origin_cpu_pct": 99}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Cache stampede on a hot key (cdn-edge) > Background | 0.994 | set aside | Section: Runbook: Cache stampede on a hot key (cdn-edge) > Background  cdn-edge is owned by Web Platform. Dashboards live under the 'cdn-edge' folder; the on-ca |
| K2 | knowledge | Runbook: Cache stampede on a hot key (cdn-edge) > Fix | 0.986 | yes | Section: Runbook: Cache stampede on a hot key (cdn-edge) > Fix  Enable request coalescing so identical concurrent misses wait for one origin fetch. The catalogu |
| K3 | knowledge | Runbook: Cache stampede on a hot key (cdn-edge) > How to verify the fix worked | 0.946 | set aside | Section: Runbook: Cache stampede on a hot key (cdn-edge) > How to verify the fix worked  origin request rate returns to baseline and hit ratio is above 90 perce |
| K4 | knowledge | Runbook: Cache stampede on a hot key (cdn-edge) > What not to do | 0.921 | set aside | Section: Runbook: Cache stampede on a hot key (cdn-edge) > What not to do  Scaling the origin only moves the limit; the stampede returns at the next expiry.Purg |
| K5 | knowledge | Runbook: Cache stampede on a hot key (cdn-edge) | 0.88 | yes | Section: Runbook: Cache stampede on a hot key (cdn-edge)  Service: cdn-edge (tier 1, edge cache). Owning team: Web Platform. Root cause key: cache_stampede. Sta |
| M1 | memory | blackbox_oncall_history | 0.585 | yes | [H-111, 2026-10-28] cdn-edge: Origin requests jumped 12x with flat customer traffic when the homepage cache entry expired. Root cause cache_stampede. enable_req |
| M2 | memory | blackbox_oncall_history | 0.442 | set aside | [H-112, 2026-10-28] cdn-edge: A purge-all during a stampede made it worse because every key became a miss. |
| M3 | memory | blackbox_oncall_history | 0.401 | set aside | [H-114, 2026-11-06] checkout-api: 5xx at 9 percent on the coupon endpoint six minutes after a release. Root cause bad_deploy. rollback_deploy verified in five m |
| M4 | memory | blackbox_oncall_history | 0.368 | set aside | [H-120, 2026-11-22] recs-service: Errors started eight minutes after a recs-service release during a change freeze. Root cause bad_deploy. rollback_deploy was a |

### Reviewer agent

- Decision: `{"verdict": "approve", "policy_refs": ["POL-2"], "lesson": "Configuration changes on tier 1 services are pre-approved when no change freeze is active."}`
- Reasoning recorded at the time: The triage agent diagnosed a cache stampede on cdn-edge, which is a tier 1 service. The proposed action is to enable request coalescing, which is the standard remediation for this issue. Although POL-2 restricts configuration changes on tier 1 services during a change freeze, the change calendar indicates that no freeze is currently active, so the action is approved.
- Tokens: 2183 (in 1717, out 466); time: 4137 ms (context 1672 ms, model 2465 ms)
- Meko message id: `118dda88733685f2f2f85353b8db5b77`
- Context query: "Policy and past decisions: may an agent approve enable_request_coalescing on cdn-edge for cache_stampede? change freeze, tier rules, escalation" (match quality reported by Meko: mid)
- Tool call `get_change_calendar` returned `{"time_utc": "2026-12-15T17:20:00Z", "freeze_active": false}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Kestrel Cart change and incident policy > Rules | 0.955 | yes | Section: Kestrel Cart change and incident policy > Rules  POL-1 Tier 0 data stores. On ledger-db the only action an agent may approve is failover_replica, and o |
| K2 | knowledge | Runbook: Cache stampede on a hot key (cdn-edge) > Fix | 0.921 | yes | Section: Runbook: Cache stampede on a hot key (cdn-edge) > Fix  Enable request coalescing so identical concurrent misses wait for one origin fetch. The catalogu |
| K3 | knowledge | Runbook: Cache stampede on a hot key (cdn-edge) | 0.829 | yes | Section: Runbook: Cache stampede on a hot key (cdn-edge)  Service: cdn-edge (tier 1, edge cache). Owning team: Web Platform. Root cause key: cache_stampede. Sta |
| M1 | memory | blackbox_oncall_history | 0.528 | set aside | [H-111, 2026-10-28] cdn-edge: Origin requests jumped 12x with flat customer traffic when the homepage cache entry expired. Root cause cache_stampede. enable_req |
| M2 | memory | blackbox_oncall_history | 0.477 | set aside | [H-117, 2026-11-14] payments-gateway: Processor outage during a change freeze. enable_psp_fallback was approved by the reviewer agent because failover and proce |
| M3 | memory | blackbox_oncall_history | 0.469 | set aside | [H-115, 2026-11-08] checkout-api: A bad deploy happened during the weekend change freeze. The reviewer escalated the rollback to the incident commander under PO |
| M4 | memory | blackbox_reviewer | 0.467 | set aside | [INC-208] checkout-api: root cause redis_pool_exhaustion, proposed raise_redis_pool. Escalated to a human (POL-2). Configuration changes on tier 1 services must |

### Outcome

- Decision: `{"status": "approved", "summary": "Applied enable_request_coalescing; the fix was verified."}`
- Reasoning recorded at the time: Applied enable_request_coalescing; the fix was verified.
- Tokens: 0 (in 0, out 0); time: 510 ms (context 0 ms, model 0 ms)
- Meko message id: `5e1b5cb455a7e7219065c30bfbdfa799`
- Tool call `apply_remediation` returned `{"action": "enable_request_coalescing", "applied": true, "verified": true, "observation": "origin request rate returns to baseline and hit ratio is above 90 percent."}`
- Memory written (id `845c537e-8bcc-4f66-b82f-26097fab60d4`): [INC-211] cdn-edge: root cause cache_stampede. enable_request_coalescing was approved and verified. Configuration changes on tier 1 services are pre-approved when no change freeze is active.

---
Generated by Blackbox from the Meko decision trace. No model was used to write this report.