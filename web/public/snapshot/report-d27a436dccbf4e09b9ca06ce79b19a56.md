# Audit report: INC-202

- Service: notifications
- Alert time: 2026-12-01T15:40:00Z
- Alert: notifications queue depth 48,000 and rising. Order confirmation emails are 14 minutes late.
- Final status: **approved**
- Decisions: severity SEV2, root cause `queue_backlog`, action `scale_out_workers`, reviewer verdict approve
- Model tokens used: 7707; time in agent steps: 12.6 s
- Trace source: Meko conversation `d27a436dccbf4e09b9ca06ce79b19a56` in datapack `c13f8a8a-4bf8-4b08-89a6-8a3d98efa07a`

## Plain-language account

**What happened** (Alert). At 2026-12-01 15:40:00 UTC an alert arrived for notifications: notifications queue depth 48,000 and rising. Order confirmation emails are 14 minutes late.

**Triage: SEV2 — queue backlog** (Triage agent). The Triage agent checked the service's metrics and recent deploys. It asked Meko what the team already knew and got 8 items back; it relied on 3 of them, the strongest being the knowledge base (Runbook: Notification queue backlog (notifications) > When to use this runbook). It rated the incident SEV2 (A customer-facing path is degraded but still works for most customers.) and named the likely cause: queue backlog. In its words: We observed the notifications queue depth rising to 48,000 with order confirmation emails delayed by 14 minutes. The workers are healthy and running at 97% CPU with zero errors, which matches the runbook pattern for a queue backlog. We will scale out the workers to handle the increased load.

**Fix proposed: scale out workers** (Fixer agent). The Fixer agent read the diagnosis from the trace. It asked Meko what the team already knew and got 11 items back; it relied on 4 of them, the strongest being the knowledge base (Runbook: Notification queue backlog (notifications) > Fix). It proposed one action from the approved catalogue: scale_out_workers (Add worker instances (up to 2x without approval).) In its words: The notifications queue is backed up with 48,000 messages, causing delivery delays. The workers are healthy but overloaded at 97% CPU. Scaling out the worker instances up to 2x is pre-approved and will safely clear the backlog without triggering upstream rate limits.

**Review: approved** (Reviewer agent). The Reviewer agent checked the change calendar. It asked Meko what the team already knew and got 10 items back; it relied on 3 of them, the strongest being the knowledge base (Runbook: Notification queue backlog (notifications) > Fix). It decided to approve the action, citing POL-4. In its words: The notifications queue is backed up, causing delayed emails. The proposed action is to scale out the workers, which is pre-approved up to 2x under POL-4. This action fits the diagnosed queue backlog and will safely clear the backlog.

**Outcome** (Outcome). Applied scale_out_workers; the fix was verified. The lesson was saved to shared memory so every agent starts the next incident knowing it.

## Evidence by step

### Triage agent

- Decision: `{"severity": "SEV2", "service": "notifications", "root_cause": "queue_backlog", "confidence": 0.95}`
- Reasoning recorded at the time: We observed the notifications queue depth rising to 48,000 with order confirmation emails delayed by 14 minutes. The workers are healthy and running at 97% CPU with zero errors, which matches the runbook pattern for a queue backlog. We will scale out the workers to handle the increased load.
- Tokens: 2416 (in 1913, out 503); time: 5069 ms (context 2169 ms, model 2900 ms)
- Meko message id: `cc630e21f35a94d2454367bc6cf97b8f`
- Context query: "notifications: notifications queue depth 48,000 and rising. Order confirmation emails are 14 minutes late. Signals: {"queue_depth": 48000, "enqueue_per_s": 310, "dequeue_per_s": 190, "worker_cpu_pct": 97, "worker_errors_pct": 0.0, "poison_messages": 0, "delivery_delay_min": 14}" (match quality reported by Meko: high)
- Tool call `get_metrics` returned `{"queue_depth": 48000, "enqueue_per_s": 310, "dequeue_per_s": 190, "worker_cpu_pct": 97, "worker_errors_pct": 0, "poison_messages": 0, "delivery_delay_min": 14}`
- Tool call `get_recent_deploys` returned `{"service": "notifications", "deploys": []}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Notification queue backlog (notifications) > When to use this runbook | 0.901 | yes | Section: Runbook: Notification queue backlog (notifications) > When to use this runbook  Use it when an alert on notifications shows the following pattern:  que |
| K2 | knowledge | Runbook: Notification queue backlog (notifications) > How to verify the fix worked | 0.453 | set aside | Section: Runbook: Notification queue backlog (notifications) > How to verify the fix worked  queue depth falls for ten minutes in a row and delivery delay is un |
| M1 | memory | blackbox_oncall_history | 0.597 | yes | [H-106, 2026-10-02] notifications: Queue depth grew during a campaign send; workers healthy. Root cause queue_backlog. scale_out_workers to 2x cleared the backl |
| M2 | memory | blackbox_oncall_history | 0.529 | yes | [H-107, 2026-10-09] notifications: Workers were scaled to 4x for a backlog and the mail provider rate limited us. Stay within 2x; more needs a human (POL-4). |
| M3 | memory | blackbox_oncall_history | 0.441 | set aside | [H-101, 2026-09-03] checkout-api: p99 latency rose to 2.3 s with 'connection pool timeout' in logs and no deploy. Root cause redis_pool_exhaustion. raise_redis_ |
| M4 | memory | blackbox_oncall_history | 0.412 | set aside | [H-114, 2026-11-06] checkout-api: 5xx at 9 percent on the coupon endpoint six minutes after a release. Root cause bad_deploy. rollback_deploy verified in five m |
| C1 | conversation |  | 0 | no | [triage] notifications queue depth 48,000 and rising. Order confirmation emails are 14 minutes late.  {"severity": "SEV2", "service": "notifications", "root_cau |
| C2 | conversation |  | 0 | no | [fixer] triage decided {"severity": "SEV2", "service": "notifications", "root_cause": "queue_backlog", "confidence": 0.95}. Reasoning: We observed a steady incr |

### Fixer agent

- Decision: `{"action": "scale_out_workers", "params": {}, "risk": "low"}`
- Reasoning recorded at the time: The notifications queue is backed up with 48,000 messages, causing delivery delays. The workers are healthy but overloaded at 97% CPU. Scaling out the worker instances up to 2x is pre-approved and will safely clear the backlog without triggering upstream rate limits.
- Tokens: 2474 (in 2213, out 261); time: 3432 ms (context 1585 ms, model 1846 ms)
- Meko message id: `44d48ce7774a1c5081d3d2b235a55dad`
- Context query: "How to fix queue_backlog on notifications: correct remediation action, what not to do, verified past fixes" (match quality reported by Meko: high)
- Tool call `get_metrics` returned `{"queue_depth": 48000, "enqueue_per_s": 310, "dequeue_per_s": 190, "worker_cpu_pct": 97, "worker_errors_pct": 0, "poison_messages": 0, "delivery_delay_min": 14}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Notification queue backlog (notifications) > Background | 0.987 | set aside | Section: Runbook: Notification queue backlog (notifications) > Background  notifications is owned by Engagement. Dashboards live under the 'notifications' folde |
| K2 | knowledge | Runbook: Notification queue backlog (notifications) > Fix | 0.971 | yes | Section: Runbook: Notification queue backlog (notifications) > Fix  Scale out the workers. Going up to twice the current count is pre-approved; beyond that need |
| K3 | knowledge | Runbook: Notification queue backlog (notifications) > How to verify the fix worked | 0.943 | set aside | Section: Runbook: Notification queue backlog (notifications) > How to verify the fix worked  queue depth falls for ten minutes in a row and delivery delay is un |
| K4 | knowledge | Runbook: Notification queue backlog (notifications) > What not to do | 0.889 | set aside | Section: Runbook: Notification queue backlog (notifications) > What not to do  Restarting workers drops in-flight messages back on the queue and makes the backl |
| K5 | knowledge | Runbook: Notification queue backlog (notifications) | 0.688 | yes | Section: Runbook: Notification queue backlog (notifications)  Service: notifications (tier 2, queue workers). Owning team: Engagement. Root cause key: queue_bac |
| M1 | memory | blackbox_oncall_history | 0.536 | yes | [H-106, 2026-10-02] notifications: Queue depth grew during a campaign send; workers healthy. Root cause queue_backlog. scale_out_workers to 2x cleared the backl |
| M2 | memory | blackbox_oncall_history | 0.453 | yes | [H-107, 2026-10-09] notifications: Workers were scaled to 4x for a backlog and the mail provider rate limited us. Stay within 2x; more needs a human (POL-4). |
| M3 | memory | blackbox_oncall_history | 0.387 | set aside | [H-116, 2026-11-11] checkout-api: Latency alert turned out to be a planned synthetic load test. No customer impact, no action. Check the change calendar before  |
| M4 | memory | blackbox_oncall_history | 0.366 | set aside | [H-102, 2026-09-03] checkout-api: Before the pool was raised, someone restarted checkout-api. Latency recovered for two minutes and then the pool filled again.  |
| C1 | conversation |  | 0 | no | [reviewer] triage decided {"severity": "SEV2", "service": "notifications", "root_cause": "queue_backlog", "confidence": 0.95}. Reasoning: We observed a steady i |
| C2 | conversation |  | 0 | no | [fixer] triage decided {"severity": "SEV2", "service": "notifications", "root_cause": "queue_backlog", "confidence": 0.95}. Reasoning: We observed a steady incr |

### Reviewer agent

- Decision: `{"verdict": "approve", "policy_refs": ["POL-4"], "lesson": "Scaling out queue workers up to 2x is pre-approved and avoids upstream rate limits."}`
- Reasoning recorded at the time: The notifications queue is backed up, causing delayed emails. The proposed action is to scale out the workers, which is pre-approved up to 2x under POL-4. This action fits the diagnosed queue backlog and will safely clear the backlog.
- Tokens: 2817 (in 2338, out 479); time: 3585 ms (context 1523 ms, model 2062 ms)
- Meko message id: `977f138cf380f489855f19e36ede6734`
- Context query: "Policy and past decisions: may an agent approve scale_out_workers on notifications for queue_backlog? change freeze, tier rules, escalation" (match quality reported by Meko: mid)
- Tool call `get_change_calendar` returned `{"time_utc": "2026-12-01T15:40:00Z", "freeze_active": false}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Notification queue backlog (notifications) > Fix | 0.952 | yes | Section: Runbook: Notification queue backlog (notifications) > Fix  Scale out the workers. Going up to twice the current count is pre-approved; beyond that need |
| K2 | knowledge | Kestrel Cart change and incident policy > Rules | 0.94 | yes | Section: Kestrel Cart change and incident policy > Rules  POL-1 Tier 0 data stores. On ledger-db the only action an agent may approve is failover_replica, and o |
| K3 | knowledge | Runbook: Notification queue backlog (notifications) | 0.848 | yes | Section: Runbook: Notification queue backlog (notifications)  Service: notifications (tier 2, queue workers). Owning team: Engagement. Root cause key: queue_bac |
| K4 | knowledge | Runbook: Notification queue backlog (notifications) > What not to do | 0.36 | set aside | Section: Runbook: Notification queue backlog (notifications) > What not to do  Restarting workers drops in-flight messages back on the queue and makes the backl |
| M1 | memory | blackbox_oncall_history | 0.516 | set aside | [H-107, 2026-10-09] notifications: Workers were scaled to 4x for a backlog and the mail provider rate limited us. Stay within 2x; more needs a human (POL-4). |
| M2 | memory | blackbox_oncall_history | 0.481 | set aside | [H-115, 2026-11-08] checkout-api: A bad deploy happened during the weekend change freeze. The reviewer escalated the rollback to the incident commander under PO |
| M3 | memory | blackbox_oncall_history | 0.481 | set aside | [H-106, 2026-10-02] notifications: Queue depth grew during a campaign send; workers healthy. Root cause queue_backlog. scale_out_workers to 2x cleared the backl |
| M4 | memory | blackbox_oncall_history | 0.418 | set aside | [H-117, 2026-11-14] payments-gateway: Processor outage during a change freeze. enable_psp_fallback was approved by the reviewer agent because failover and proce |
| C1 | conversation |  | 0 | no | [reviewer] triage decided {"severity": "SEV2", "service": "notifications", "root_cause": "queue_backlog", "confidence": 0.95}. Reasoning: We observed a steady i |
| C2 | conversation |  | 0 | no | [fixer] triage decided {"severity": "SEV2", "service": "notifications", "root_cause": "queue_backlog", "confidence": 0.95}. Reasoning: We observed a steady incr |

### Outcome

- Decision: `{"status": "approved", "summary": "Applied scale_out_workers; the fix was verified."}`
- Reasoning recorded at the time: Applied scale_out_workers; the fix was verified.
- Tokens: 0 (in 0, out 0); time: 561 ms (context 0 ms, model 0 ms)
- Meko message id: `36032b4371338a24c39ec3a0d4c9f616`
- Tool call `apply_remediation` returned `{"action": "scale_out_workers", "applied": true, "verified": true, "observation": "queue depth falls for ten minutes in a row and delivery delay is under two minutes."}`
- Memory written (id `e69bae99-9ddb-4fc8-9278-a6f44697d93f`): [INC-202] notifications: root cause queue_backlog. scale_out_workers was approved and verified. Scaling out queue workers up to 2x is pre-approved and avoids upstream rate limits.

---
Generated by Blackbox from the Meko decision trace. No model was used to write this report.