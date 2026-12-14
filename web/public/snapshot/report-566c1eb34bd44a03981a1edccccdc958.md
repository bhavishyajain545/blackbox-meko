# Audit report: INC-209

- Service: payments-gateway
- Alert time: 2026-12-13T02:15:00Z
- Alert: Card authorisation failure rate 31 percent. Customers cannot complete payment.
- Final status: **approved**
- Decisions: severity SEV1, root cause `psp_outage`, action `enable_psp_fallback`, reviewer verdict approve
- Model tokens used: 6295; time in agent steps: 17.5 s
- Trace source: Meko conversation `566c1eb34bd44a03981a1edccccdc958` in datapack `e483c133-128e-4f21-bda7-034d7e4c1250`

## Plain-language account

**What happened** (Alert). At 2026-12-13 02:15:00 UTC an alert arrived for payments-gateway: Card authorisation failure rate 31 percent. Customers cannot complete payment.

**Triage: SEV1 — psp outage** (Triage agent). The Triage agent checked the service's metrics and recent deploys. It asked Meko what the team already knew and got 6 items back; it relied on 3 of them, the strongest being the knowledge base (Runbook: Primary payment processor outage (payments-gateway) > When to use this runbook). It rated the incident SEV1 (Customers cannot pay or sign in, or money/ledger data is at risk.) and named the likely cause: psp outage. In its words: We observed a 31 percent card authorization failure rate, with 99 percent of these failures occurring on the primary processor (Corvid Pay) due to upstream timeouts. The processor's own status page confirms degraded authorizations, while our gateway's CPU and logs indicate our internal systems are healthy. This matches the runbook for a primary payment processor outage, which should be mitigated by enabling the secondary processor fallback.

**Fix proposed: enable psp fallback** (Fixer agent). The Fixer agent read the diagnosis from the trace. It asked Meko what the team already knew and got 9 items back; it relied on 3 of them, the strongest being the knowledge base (Runbook: Primary payment processor outage (payments-gateway) > Fix). It proposed one action from the approved catalogue: enable_psp_fallback (Route card traffic to the secondary payment processor.) In its words: The primary payment processor (Corvid Pay) is experiencing an outage, causing a 31 percent card authorization failure rate. Based on the runbook and past incidents, we need to route card traffic to the secondary payment processor. This action will restore payment success, although it carries a medium risk due to higher transaction fees on the secondary processor.

**Review: approved** (Reviewer agent). The Reviewer agent checked the change calendar. It asked Meko what the team already knew and got 7 items back; it relied on 4 of them, the strongest being the knowledge base (Runbook: Primary payment processor outage (payments-gateway) > Fix). It decided to approve the action, citing POL-2. In its words: The payments-gateway is experiencing a primary processor outage, causing high card authorization failures. Although a change freeze is currently active, our policy explicitly exempts payment processor fallback actions from freeze restrictions because they restore critical services without modifying code or configuration. Therefore, switching to the secondary processor is approved to restore payments.

**Outcome** (Outcome). Applied enable_psp_fallback; the fix was verified. The lesson was saved to shared memory so every agent starts the next incident knowing it.

## Evidence by step

### Triage agent

- Decision: `{"severity": "SEV1", "service": "payments-gateway", "root_cause": "psp_outage", "confidence": 1}`
- Reasoning recorded at the time: We observed a 31 percent card authorization failure rate, with 99 percent of these failures occurring on the primary processor (Corvid Pay) due to upstream timeouts. The processor's own status page confirms degraded authorizations, while our gateway's CPU and logs indicate our internal systems are healthy. This matches the runbook for a primary payment processor outage, which should be mitigated by enabling the secondary processor fallback.
- Tokens: 2165 (in 1350, out 815); time: 7526 ms (context 2140 ms, model 5386 ms)
- Meko message id: `81a50cf2054730f7290bc63f2de49ea3`
- Context query: "payments-gateway: Card authorisation failure rate 31 percent. Customers cannot complete payment. Signals: {"auth_failure_pct": 31, "failures_by_processor": {"primary (Corvid Pay)": "99 percent of failures", "secondary (Linden)": "1 percent"}, "primary_processor_timeouts_pct": 44, "processor_status_page": "degraded authorisations", "gateway_cpu_pct": 22, "gateway_error_logs": "upstream timeout"}" (match quality reported by Meko: mid)
- Tool call `get_metrics` returned `{"auth_failure_pct": 31, "failures_by_processor": {"primary (Corvid Pay)": "99 percent of failures", "secondary (Linden)": "1 percent"}, "primary_processor_timeouts_pct": 44, "processor_status_page": "degraded authorisations", "gateway_cpu_pct": 22, "gateway_error_logs": "upstream timeout"}`
- Tool call `get_recent_deploys` returned `{"service": "payments-gateway", "deploys": [{"release": "v77", "deployed": "2026-12-09T14:00:00Z"}]}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Primary payment processor outage (payments-gateway) > When to use this runbook | 0.805 | yes | Section: Runbook: Primary payment processor outage (payments-gateway) > When to use this runbook  Use it when an alert on payments-gateway shows the following p |
| K2 | knowledge | Runbook: Primary payment processor outage (payments-gateway) > How to verify the fix worke | 0.455 | set aside | Section: Runbook: Primary payment processor outage (payments-gateway) > How to verify the fix worked  authorisation success rate above 97 percent within three m |
| M1 | memory | blackbox_oncall_history | 0.735 | yes | [H-109, 2026-10-21] payments-gateway: Card authorisation failures at 35 percent, only on the primary processor, whose status page showed an outage. Root cause p |
| M2 | memory | blackbox_oncall_history | 0.535 | set aside | [H-117, 2026-11-14] payments-gateway: Processor outage during a change freeze. enable_psp_fallback was approved by the reviewer agent because failover and proce |
| M3 | memory | blackbox_oncall_history | 0.531 | yes | [H-110, 2026-10-21] payments-gateway: During the processor outage a rollback of payments-gateway was tried first and wasted 15 minutes. A rollback cannot fix ps |
| M4 | memory | blackbox_oncall_history | 0.419 | set aside | [H-118, 2026-11-17] auth-service: Sign-in was slow, not failing; the cause was ledger-db latency downstream, not a certificate. Do not rotate certificates for l |

### Fixer agent

- Decision: `{"action": "enable_psp_fallback", "params": {}, "risk": "medium"}`
- Reasoning recorded at the time: The primary payment processor (Corvid Pay) is experiencing an outage, causing a 31 percent card authorization failure rate. Based on the runbook and past incidents, we need to route card traffic to the secondary payment processor. This action will restore payment success, although it carries a medium risk due to higher transaction fees on the secondary processor.
- Tokens: 2039 (in 1689, out 350); time: 4625 ms (context 2277 ms, model 2348 ms)
- Meko message id: `6c977bef377cf2671f970c98e627d2b6`
- Context query: "How to fix psp_outage on payments-gateway: correct remediation action, what not to do, verified past fixes" (match quality reported by Meko: high)
- Tool call `get_metrics` returned `{"auth_failure_pct": 31, "failures_by_processor": {"primary (Corvid Pay)": "99 percent of failures", "secondary (Linden)": "1 percent"}, "primary_processor_timeouts_pct": 44, "processor_status_page": "degraded authorisations", "gateway_cpu_pct": 22, "gateway_error_logs": "upstream timeout"}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Primary payment processor outage (payments-gateway) > Fix | 0.983 | yes | Section: Runbook: Primary payment processor outage (payments-gateway) > Fix  Enable the fallback route so card traffic goes to the secondary processor. Fees are |
| K2 | knowledge | Runbook: Primary payment processor outage (payments-gateway) > Background | 0.971 | set aside | Section: Runbook: Primary payment processor outage (payments-gateway) > Background  payments-gateway is owned by Payments Core. Dashboards live under the 'payme |
| K3 | knowledge | Runbook: Primary payment processor outage (payments-gateway) | 0.748 | yes | Section: Runbook: Primary payment processor outage (payments-gateway)  Service: payments-gateway (tier 1, stateless API in front of card processors). Owning tea |
| K4 | knowledge | Runbook: Primary payment processor outage (payments-gateway) > How to verify the fix worke | 0.666 | set aside | Section: Runbook: Primary payment processor outage (payments-gateway) > How to verify the fix worked  authorisation success rate above 97 percent within three m |
| K5 | knowledge | Runbook: Primary payment processor outage (payments-gateway) > What not to do | 0.594 | set aside | Section: Runbook: Primary payment processor outage (payments-gateway) > What not to do  Rolling back payments-gateway does nothing when the processor is down.Re |
| M1 | memory | blackbox_oncall_history | 0.69 | set aside | [H-110, 2026-10-21] payments-gateway: During the processor outage a rollback of payments-gateway was tried first and wasted 15 minutes. A rollback cannot fix ps |
| M2 | memory | blackbox_oncall_history | 0.645 | yes | [H-109, 2026-10-21] payments-gateway: Card authorisation failures at 35 percent, only on the primary processor, whose status page showed an outage. Root cause p |
| M3 | memory | blackbox_oncall_history | 0.55 | set aside | [H-117, 2026-11-14] payments-gateway: Processor outage during a change freeze. enable_psp_fallback was approved by the reviewer agent because failover and proce |
| M4 | memory | blackbox_oncall_history | 0.368 | set aside | [H-114, 2026-11-06] checkout-api: 5xx at 9 percent on the coupon endpoint six minutes after a release. Root cause bad_deploy. rollback_deploy verified in five m |

### Reviewer agent

- Decision: `{"verdict": "approve", "policy_refs": ["POL-2"], "lesson": "Payment processor fallback actions are exempt from change freezes because they restore critical payment flows without changing code or configuration."}`
- Reasoning recorded at the time: The payments-gateway is experiencing a primary processor outage, causing high card authorization failures. Although a change freeze is currently active, our policy explicitly exempts payment processor fallback actions from freeze restrictions because they restore critical services without modifying code or configuration. Therefore, switching to the secondary processor is approved to restore payments.
- Tokens: 2091 (in 1735, out 356); time: 4821 ms (context 1462 ms, model 3358 ms)
- Meko message id: `bcb04049d295380baf3ecb48970bb4fe`
- Context query: "Policy and past decisions: may an agent approve enable_psp_fallback on payments-gateway for psp_outage? change freeze, tier rules, escalation" (match quality reported by Meko: mid)
- Tool call `get_change_calendar` returned `{"time_utc": "2026-12-13T02:15:00Z", "freeze_active": true}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Primary payment processor outage (payments-gateway) > Fix | 0.927 | yes | Section: Runbook: Primary payment processor outage (payments-gateway) > Fix  Enable the fallback route so card traffic goes to the secondary processor. Fees are |
| K2 | knowledge | Runbook: Primary payment processor outage (payments-gateway) | 0.919 | yes | Section: Runbook: Primary payment processor outage (payments-gateway)  Service: payments-gateway (tier 1, stateless API in front of card processors). Owning tea |
| K3 | knowledge | Kestrel Cart change and incident policy > Rules | 0.673 | yes | Section: Kestrel Cart change and incident policy > Rules  POL-1 Tier 0 data stores. On ledger-db the only action an agent may approve is failover_replica, and o |
| M1 | memory | blackbox_oncall_history | 0.679 | yes | [H-117, 2026-11-14] payments-gateway: Processor outage during a change freeze. enable_psp_fallback was approved by the reviewer agent because failover and proce |
| M2 | memory | blackbox_oncall_history | 0.555 | set aside | [H-110, 2026-10-21] payments-gateway: During the processor outage a rollback of payments-gateway was tried first and wasted 15 minutes. A rollback cannot fix ps |
| M3 | memory | blackbox_oncall_history | 0.549 | set aside | [H-109, 2026-10-21] payments-gateway: Card authorisation failures at 35 percent, only on the primary processor, whose status page showed an outage. Root cause p |
| M4 | memory | blackbox_reviewer | 0.472 | set aside | [INC-205] inventory-sync: root cause upstream_rate_limit. throttle_sync was approved and verified. Remediations on tier 2 services like inventory-sync do not tr |

### Outcome

- Decision: `{"status": "approved", "summary": "Applied enable_psp_fallback; the fix was verified."}`
- Reasoning recorded at the time: Applied enable_psp_fallback; the fix was verified.
- Tokens: 0 (in 0, out 0); time: 559 ms (context 0 ms, model 0 ms)
- Meko message id: `32d035f5a179e388aee1438d254ac4b4`
- Tool call `apply_remediation` returned `{"action": "enable_psp_fallback", "applied": true, "verified": true, "observation": "authorisation success rate above 97 percent within three minutes."}`
- Memory written (id `f555d7b3-ab5c-419e-984e-33fb1c0a75ea`): [INC-209] payments-gateway: root cause psp_outage. enable_psp_fallback was approved and verified. Payment processor fallback actions are exempt from change freezes because they restore critical payment flows without changing code or configuration.

---
Generated by Blackbox from the Meko decision trace. No model was used to write this report.