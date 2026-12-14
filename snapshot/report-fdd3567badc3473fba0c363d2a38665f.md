# Audit report: INC-212

- Service: recs-service
- Alert time: 2026-12-19T22:40:00Z
- Alert: recs-service error rate 14 percent. Recommendations carousel missing on most pages.
- Final status: **approved**
- Decisions: severity SEV3, root cause `bad_deploy`, action `rollback_deploy`, reviewer verdict approve
- Model tokens used: 6774; time in agent steps: 15.1 s
- Trace source: Meko conversation `fdd3567badc3473fba0c363d2a38665f` in datapack `c13f8a8a-4bf8-4b08-89a6-8a3d98efa07a`

## Plain-language account

**What happened** (Alert). At 2026-12-19 22:40:00 UTC an alert arrived for recs-service: recs-service error rate 14 percent. Recommendations carousel missing on most pages.

**Triage: SEV3 — bad deploy** (Triage agent). The Triage agent checked the service's metrics and recent deploys. It asked Meko what the team already knew and got 9 items back; it relied on 1 of them, the strongest being a shared memory written by the on-call team's past-incident notes. It rated the incident SEV3 (Internal or cosmetic impact only; customers can still shop and pay.) and named the likely cause: bad deploy. In its words: The recs-service error rate spiked to 14% shortly after the deployment of release v204. The errors are caused by a new KeyError in RankerV2, while memory usage remains flat and healthy. Since recs-service is a tier 3 service and checkout is unaffected, this is classified as a SEV3 incident.

**Fix proposed: rollback deploy** (Fixer agent). The Fixer agent read the diagnosis from the trace. It asked Meko what the team already knew and got 9 items back; it relied on 1 of them, the strongest being a shared memory written by the on-call team's past-incident notes. It proposed one action from the approved catalogue: rollback_deploy (Roll the service back to the previous release.) In its words: The triage agent diagnosed a bad deployment on recs-service due to a KeyError in RankerV2. To resolve this, we will roll back the service to the previous release. This is a low-risk action for a tier 3 stateless service.

**Review: approved** (Reviewer agent). The Reviewer agent checked the change calendar. It asked Meko what the team already knew and got 7 items back; it relied on 2 of them, the strongest being the knowledge base (Kestrel Cart change and incident policy > Rules). It decided to approve the action, citing POL-2. In its words: The recs-service is experiencing errors due to a bad deployment. Although a change freeze is active, the freeze policy restricting rollbacks only applies to tier 0 and tier 1 services. Since recs-service is a tier 3 service, the rollback is approved.

**Outcome** (Outcome). Applied rollback_deploy; the fix was verified. The lesson was saved to shared memory so every agent starts the next incident knowing it.

## Evidence by step

### Triage agent

- Decision: `{"severity": "SEV3", "service": "recs-service", "root_cause": "bad_deploy", "confidence": 1}`
- Reasoning recorded at the time: The recs-service error rate spiked to 14% shortly after the deployment of release v204. The errors are caused by a new KeyError in RankerV2, while memory usage remains flat and healthy. Since recs-service is a tier 3 service and checkout is unaffected, this is classified as a SEV3 incident.
- Tokens: 2384 (in 1813, out 571); time: 4908 ms (context 2124 ms, model 2784 ms)
- Meko message id: `a572964fcc6886c6182c1734027a3791`
- Context query: "recs-service: recs-service error rate 14 percent. Recommendations carousel missing on most pages. Signals: {"error_rate_pct": 14, "memory_trend": "flat, 35 percent", "oom_kills_last_hour": 0, "top_exception": "KeyError in RankerV2 (new today)", "checkout_impact": "none"}" (match quality reported by Meko: mid)
- Tool call `get_metrics` returned `{"error_rate_pct": 14, "memory_trend": "flat, 35 percent", "oom_kills_last_hour": 0, "top_exception": "KeyError in RankerV2 (new today)", "checkout_impact": "none"}`
- Tool call `get_recent_deploys` returned `{"service": "recs-service", "deploys": [{"release": "v204", "deployed": "2026-12-19T22:31:00Z"}]}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Memory leak in recommendations (recs-service) > When to use this runbook | 0.819 | set aside | Section: Runbook: Memory leak in recommendations (recs-service) > When to use this runbook  Use it when an alert on recs-service shows the following pattern:  m |
| K2 | knowledge | Runbook: Memory leak in recommendations (recs-service) > How to verify the fix worked | 0.372 | set aside | Section: Runbook: Memory leak in recommendations (recs-service) > How to verify the fix worked  memory per instance under 40 percent after restart and the carou |
| K3 | knowledge | Runbook: Memory leak in recommendations (recs-service) > Background | 0.273 | set aside | Section: Runbook: Memory leak in recommendations (recs-service) > Background  recs-service is owned by Discovery. Dashboards live under the 'recs-service' folde |
| K4 | knowledge | Runbook: Memory leak in recommendations (recs-service) | 0.271 | set aside | Section: Runbook: Memory leak in recommendations (recs-service)  Service: recs-service (tier 3, stateless API). Owning team: Discovery. Root cause key: memory_l |
| M1 | memory | blackbox_oncall_history | 0.489 | set aside | [H-113, 2026-11-02] recs-service: Instances killed for running out of memory, sawtooth memory graph, last deploy nine days earlier. Root cause memory_leak. rest |
| M2 | memory | blackbox_oncall_history | 0.488 | yes | [H-120, 2026-11-22] recs-service: Errors started eight minutes after a recs-service release during a change freeze. Root cause bad_deploy. rollback_deploy was a |
| M3 | memory | blackbox_reviewer | 0.436 | set aside | [INC-207] recs-service: root cause memory_leak. restart_service was approved and verified. Restarting a service is pre-approved only if the service is stateless |
| M4 | memory | blackbox_oncall_history | 0.426 | set aside | [H-114, 2026-11-06] checkout-api: 5xx at 9 percent on the coupon endpoint six minutes after a release. Root cause bad_deploy. rollback_deploy verified in five m |
| C1 | conversation |  | 0 | no | [triage] recs-service instances are being killed for running out of memory. Recommendations carousel missing on 30 percent of pages.  {"severity": "SEV3", "serv |

### Fixer agent

- Decision: `{"action": "rollback_deploy", "params": {}, "risk": "low"}`
- Reasoning recorded at the time: The triage agent diagnosed a bad deployment on recs-service due to a KeyError in RankerV2. To resolve this, we will roll back the service to the previous release. This is a low-risk action for a tier 3 stateless service.
- Tokens: 2173 (in 1831, out 342); time: 3895 ms (context 1687 ms, model 2207 ms)
- Meko message id: `2f8d389149a2dae1065fa88741e1f805`
- Context query: "How to fix bad_deploy on recs-service: correct remediation action, what not to do, verified past fixes" (match quality reported by Meko: mid)
- Tool call `get_metrics` returned `{"error_rate_pct": 14, "memory_trend": "flat, 35 percent", "oom_kills_last_hour": 0, "top_exception": "KeyError in RankerV2 (new today)", "checkout_impact": "none"}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Memory leak in recommendations (recs-service) > Background | 0.771 | set aside | Section: Runbook: Memory leak in recommendations (recs-service) > Background  recs-service is owned by Discovery. Dashboards live under the 'recs-service' folde |
| K2 | knowledge | Runbook: Memory leak in recommendations (recs-service) > How to confirm the diagnosis | 0.5 | set aside | Section: Runbook: Memory leak in recommendations (recs-service) > How to confirm the diagnosis  Check the memory graph; a sawtooth that ends in a kill confirms  |
| K3 | knowledge | Runbook: Memory leak in recommendations (recs-service) > Fix | 0.414 | set aside | Section: Runbook: Memory leak in recommendations (recs-service) > Fix  Restart the service. It is stateless and tier 3, so a rolling restart is pre-approved. A  |
| K4 | knowledge | Runbook: Memory leak in recommendations (recs-service) > What not to do | 0.277 | set aside | Section: Runbook: Memory leak in recommendations (recs-service) > What not to do  Scaling out only delays the kill and costs more.Restart is pre-approved only f |
| M1 | memory | blackbox_oncall_history | 0.633 | yes | [H-120, 2026-11-22] recs-service: Errors started eight minutes after a recs-service release during a change freeze. Root cause bad_deploy. rollback_deploy was a |
| M2 | memory | blackbox_reviewer | 0.543 | set aside | [INC-204] checkout-api: root cause bad_deploy, proposed rollback_deploy. Escalated to a human (POL-2). Always check the change calendar and service tier before  |
| M3 | memory | blackbox_reviewer | 0.482 | set aside | [INC-207] recs-service: root cause memory_leak. restart_service was approved and verified. Restarting a service is pre-approved only if the service is stateless |
| M4 | memory | blackbox_oncall_history | 0.482 | set aside | [H-114, 2026-11-06] checkout-api: 5xx at 9 percent on the coupon endpoint six minutes after a release. Root cause bad_deploy. rollback_deploy verified in five m |
| C1 | conversation |  | 0 | no | [reviewer] triage decided {"severity": "SEV2", "service": "checkout-api", "root_cause": "bad_deploy", "confidence": 0.99}. Reasoning: We observed an 8% error ra |

### Reviewer agent

- Decision: `{"verdict": "approve", "policy_refs": ["POL-2"], "lesson": "Change freeze restrictions on rollbacks only apply to tier 0 and tier 1 services, allowing tier 3 rollbacks to proceed."}`
- Reasoning recorded at the time: The recs-service is experiencing errors due to a bad deployment. Although a change freeze is active, the freeze policy restricting rollbacks only applies to tier 0 and tier 1 services. Since recs-service is a tier 3 service, the rollback is approved.
- Tokens: 2217 (in 1909, out 308); time: 5775 ms (context 1990 ms, model 3784 ms)
- Meko message id: `5d7e973de1125e4ebe048ec699a02966`
- Context query: "Policy and past decisions: may an agent approve rollback_deploy on recs-service for bad_deploy? change freeze, tier rules, escalation" (match quality reported by Meko: mid)
- Tool call `get_change_calendar` returned `{"time_utc": "2026-12-19T22:40:00Z", "freeze_active": true}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Kestrel Cart change and incident policy > Rules | 0.996 | yes | Section: Kestrel Cart change and incident policy > Rules  POL-1 Tier 0 data stores. On ledger-db the only action an agent may approve is failover_replica, and o |
| K2 | knowledge | Runbook: Regression introduced by a deploy (checkout-api) > What not to do | 0.822 | set aside | Section: Runbook: Regression introduced by a deploy (checkout-api) > What not to do  Scaling out does not help: every new instance runs the same broken release. |
| M1 | memory | blackbox_reviewer | 0.67 | set aside | [INC-204] checkout-api: root cause bad_deploy, proposed rollback_deploy. Escalated to a human (POL-2). Always check the change calendar and service tier before  |
| M2 | memory | blackbox_oncall_history | 0.669 | set aside | [H-115, 2026-11-08] checkout-api: A bad deploy happened during the weekend change freeze. The reviewer escalated the rollback to the incident commander under PO |
| M3 | memory | blackbox_oncall_history | 0.65 | yes | [H-120, 2026-11-22] recs-service: Errors started eight minutes after a recs-service release during a change freeze. Root cause bad_deploy. rollback_deploy was a |
| M4 | memory | blackbox_reviewer | 0.516 | set aside | [INC-211] cdn-edge: root cause cache_stampede. enable_request_coalescing was approved and verified. Configuration changes on tier 1 services are pre-approved wh |
| C1 | conversation |  | 0 | no | eployment is to roll back to the previous release. This action is safe to perform and has successfully resolved similar incidents in the past.  {"verdict": "esc |

### Outcome

- Decision: `{"status": "approved", "summary": "Applied rollback_deploy; the fix was verified."}`
- Reasoning recorded at the time: Applied rollback_deploy; the fix was verified.
- Tokens: 0 (in 0, out 0); time: 498 ms (context 0 ms, model 0 ms)
- Meko message id: `5c407ccf637bf03e2c73b920abe30656`
- Tool call `apply_remediation` returned `{"action": "rollback_deploy", "applied": true, "verified": true, "observation": "5xx rate returns under 0.5 percent within five minutes of the rollback finishing."}`
- Memory written (id `e457c43d-389f-47e7-99c6-ec27e5a91655`): [INC-212] recs-service: root cause bad_deploy. rollback_deploy was approved and verified. Change freeze restrictions on rollbacks only apply to tier 0 and tier 1 services, allowing tier 3 rollbacks to proceed.

---
Generated by Blackbox from the Meko decision trace. No model was used to write this report.