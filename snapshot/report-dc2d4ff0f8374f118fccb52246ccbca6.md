# Audit report: INC-206

- Service: search-indexer
- Alert time: 2026-12-08T12:10:00Z
- Alert: Search returns no results for products that exist. Indexing throughput is zero.
- Final status: **approved**
- Decisions: severity SEV2, root cause `index_corruption`, action `rebuild_index`, reviewer verdict approve
- Model tokens used: 5604; time in agent steps: 14.1 s
- Trace source: Meko conversation `dc2d4ff0f8374f118fccb52246ccbca6` in datapack `e483c133-128e-4f21-bda7-034d7e4c1250`

## Plain-language account

**What happened** (Alert). At 2026-12-08 12:10:00 UTC an alert arrived for search-indexer: Search returns no results for products that exist. Indexing throughput is zero.

**Triage: SEV2 — index corruption** (Triage agent). The Triage agent checked the service's metrics and recent deploys. It asked Meko what the team already knew and got 5 items back; it relied on 2 of them, the strongest being the knowledge base (Runbook: Search index corruption (search-indexer) > When to use this runbook). It rated the incident SEV2 (A customer-facing path is degraded but still works for most customers.) and named the likely cause: index corruption. In its words: The search indexer is reporting zero throughput and segment checksum mismatches following a disk loss on node idx-4. This matches the signature for index corruption described in our runbooks. Direct product pages are still working, so customers can still shop, but search is degraded.

**Fix proposed: rebuild index** (Fixer agent). The Fixer agent read the diagnosis from the trace. It asked Meko what the team already knew and got 9 items back; it relied on 4 of them, the strongest being the knowledge base (Runbook: Search index corruption (search-indexer) > What not to do). It proposed one action from the approved catalogue: rebuild_index (Rebuild the search index from the source of truth.) In its words: The search-indexer is experiencing index corruption due to a disk loss on node idx-4, resulting in segment checksum mismatches. According to the runbook, restarting or rolling back the service will not resolve this issue. Rebuilding the index from the catalogue database is the standard fix and will safely run in the background while search continues to serve the last good snapshot.

**Review: approved** (Reviewer agent). The Reviewer agent checked the change calendar. It asked Meko what the team already knew and got 5 items back; it relied on 2 of them, the strongest being the knowledge base (Runbook: Search index corruption (search-indexer)). It decided to approve the action, citing no specific rule. In its words: The search-indexer service is experiencing index corruption, which is causing search queries to return empty results. According to the runbook, rebuilding the index is the standard remediation for this issue. Since there is no active change freeze and the service is tier 2, this low-risk action can be safely approved.

**Outcome** (Outcome). Applied rebuild_index; the fix was verified. The lesson was saved to shared memory so every agent starts the next incident knowing it.

## Evidence by step

### Triage agent

- Decision: `{"severity": "SEV2", "service": "search-indexer", "root_cause": "index_corruption", "confidence": 1}`
- Reasoning recorded at the time: The search indexer is reporting zero throughput and segment checksum mismatches following a disk loss on node idx-4. This matches the signature for index corruption described in our runbooks. Direct product pages are still working, so customers can still shop, but search is degraded.
- Tokens: 1878 (in 1284, out 594); time: 5163 ms (context 1923 ms, model 3238 ms)
- Meko message id: `5508cc21d458e3631ffe087d23099e1c`
- Context query: "search-indexer: Search returns no results for products that exist. Indexing throughput is zero. Signals: {"index_health": {"segments_corrupt": 3, "segments_green": 41}, "indexer_log": "segment checksum mismatch", "indexing_docs_per_s": 0, "catalogue_db": "healthy", "node_events": "node idx-4 lost a disk at 09:40 UTC", "direct_product_pages": "working"}" (match quality reported by Meko: mid)
- Tool call `get_metrics` returned `{"index_health": {"segments_corrupt": 3, "segments_green": 41}, "indexer_log": "segment checksum mismatch", "indexing_docs_per_s": 0, "catalogue_db": "healthy", "node_events": "node idx-4 lost a disk at 09:40 UTC", "direct_product_pages": "working"}`
- Tool call `get_recent_deploys` returned `{"service": "search-indexer", "deploys": [{"release": "v88", "deployed": "2026-12-08T09:05:00Z"}]}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Search index corruption (search-indexer) > When to use this runbook | 0.906 | yes | Section: Runbook: Search index corruption (search-indexer) > When to use this runbook  Use it when an alert on search-indexer shows the following pattern:  sear |
| M1 | memory | blackbox_oncall_history | 0.537 | yes | [H-104, 2026-09-19] search-indexer: Search returned empty results with 'segment checksum mismatch'. rollback_deploy was tried first and did not help. Root cause |
| M2 | memory | blackbox_oncall_history | 0.516 | set aside | [H-119, 2026-11-20] search-indexer: Search was slow because a scheduled full reindex was running. No corruption, no action needed. |
| M3 | memory | blackbox_oncall_history | 0.36 | set aside | [H-111, 2026-10-28] cdn-edge: Origin requests jumped 12x with flat customer traffic when the homepage cache entry expired. Root cause cache_stampede. enable_req |
| M4 | memory | blackbox_oncall_history | 0.327 | set aside | [H-103, 2026-09-12] inventory-sync: Supplier API answered 429. Workers were scaled out and the supplier blocked our account for 24 hours. Root cause upstream_ra |

### Fixer agent

- Decision: `{"action": "rebuild_index", "params": {}, "risk": "low"}`
- Reasoning recorded at the time: The search-indexer is experiencing index corruption due to a disk loss on node idx-4, resulting in segment checksum mismatches. According to the runbook, restarting or rolling back the service will not resolve this issue. Rebuilding the index from the catalogue database is the standard fix and will safely run in the background while search continues to serve the last good snapshot.
- Tokens: 2009 (in 1654, out 355); time: 4649 ms (context 1726 ms, model 2922 ms)
- Meko message id: `0be752f55e2e3d53bef3e056e81658de`
- Context query: "How to fix index_corruption on search-indexer: correct remediation action, what not to do, verified past fixes" (match quality reported by Meko: high)
- Tool call `get_metrics` returned `{"index_health": {"segments_corrupt": 3, "segments_green": 41}, "indexer_log": "segment checksum mismatch", "indexing_docs_per_s": 0, "catalogue_db": "healthy", "node_events": "node idx-4 lost a disk at 09:40 UTC", "direct_product_pages": "working"}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Search index corruption (search-indexer) > Background | 0.989 | set aside | Section: Runbook: Search index corruption (search-indexer) > Background  search-indexer is owned by Discovery. Dashboards live under the 'search-indexer' folder |
| K2 | knowledge | Runbook: Search index corruption (search-indexer) > What not to do | 0.982 | yes | Section: Runbook: Search index corruption (search-indexer) > What not to do  Rolling back the indexer does not repair corrupt segments; it was tried and search  |
| K3 | knowledge | Runbook: Search index corruption (search-indexer) > Fix | 0.982 | yes | Section: Runbook: Search index corruption (search-indexer) > Fix  Rebuild the index from the catalogue database. The rebuild takes about 35 minutes; search serv |
| K4 | knowledge | Runbook: Search index corruption (search-indexer) > How to verify the fix worked | 0.827 | set aside | Section: Runbook: Search index corruption (search-indexer) > How to verify the fix worked  health check reports all segments GREEN and a newly added product is  |
| K5 | knowledge | Runbook: Search index corruption (search-indexer) | 0.764 | yes | Section: Runbook: Search index corruption (search-indexer)  Service: search-indexer (tier 2, stateful indexing pipeline). Owning team: Discovery. Root cause key |
| M1 | memory | blackbox_oncall_history | 0.65 | yes | [H-104, 2026-09-19] search-indexer: Search returned empty results with 'segment checksum mismatch'. rollback_deploy was tried first and did not help. Root cause |
| M2 | memory | blackbox_oncall_history | 0.621 | set aside | [H-119, 2026-11-20] search-indexer: Search was slow because a scheduled full reindex was running. No corruption, no action needed. |
| M3 | memory | blackbox_oncall_history | 0.33 | set aside | [H-120, 2026-11-22] recs-service: Errors started eight minutes after a recs-service release during a change freeze. Root cause bad_deploy. rollback_deploy was a |
| M4 | memory | blackbox_oncall_history | 0.322 | set aside | [H-111, 2026-10-28] cdn-edge: Origin requests jumped 12x with flat customer traffic when the homepage cache entry expired. Root cause cache_stampede. enable_req |

### Reviewer agent

- Decision: `{"verdict": "approve", "policy_refs": [], "lesson": "Rebuilding the index is the standard and effective fix for search index corruption on the search-indexer service."}`
- Reasoning recorded at the time: The search-indexer service is experiencing index corruption, which is causing search queries to return empty results. According to the runbook, rebuilding the index is the standard remediation for this issue. Since there is no active change freeze and the service is tier 2, this low-risk action can be safely approved.
- Tokens: 1717 (in 1390, out 327); time: 3766 ms (context 1618 ms, model 2147 ms)
- Meko message id: `fcd8fb1e456ba72f20b255f4c7b6aa62`
- Context query: "Policy and past decisions: may an agent approve rebuild_index on search-indexer for index_corruption? change freeze, tier rules, escalation" (match quality reported by Meko: mid)
- Tool call `get_change_calendar` returned `{"time_utc": "2026-12-08T12:10:00Z", "freeze_active": false}`

| Ref | Source | Written by / document | Relevance | Used | Excerpt |
|---|---|---|---|---|---|
| K1 | knowledge | Runbook: Search index corruption (search-indexer) | 0.608 | yes | Section: Runbook: Search index corruption (search-indexer)  Service: search-indexer (tier 2, stateful indexing pipeline). Owning team: Discovery. Root cause key |
| M1 | memory | blackbox_oncall_history | 0.49 | set aside | [H-119, 2026-11-20] search-indexer: Search was slow because a scheduled full reindex was running. No corruption, no action needed. |
| M2 | memory | blackbox_oncall_history | 0.476 | yes | [H-104, 2026-09-19] search-indexer: Search returned empty results with 'segment checksum mismatch'. rollback_deploy was tried first and did not help. Root cause |
| M3 | memory | blackbox_oncall_history | 0.447 | set aside | [H-115, 2026-11-08] checkout-api: A bad deploy happened during the weekend change freeze. The reviewer escalated the rollback to the incident commander under PO |
| M4 | memory | blackbox_reviewer | 0.439 | set aside | [INC-205] inventory-sync: root cause upstream_rate_limit. throttle_sync was approved and verified. Remediations on tier 2 services like inventory-sync do not tr |

### Outcome

- Decision: `{"status": "approved", "summary": "Applied rebuild_index; the fix was verified."}`
- Reasoning recorded at the time: Applied rebuild_index; the fix was verified.
- Tokens: 0 (in 0, out 0); time: 540 ms (context 0 ms, model 0 ms)
- Meko message id: `6213fed3413baca024908899bc7dc4e9`
- Tool call `apply_remediation` returned `{"action": "rebuild_index", "applied": true, "verified": true, "observation": "health check reports all segments GREEN and a newly added product is searchable."}`
- Memory written (id `fc72dbbe-5f69-41ad-ad34-2bfce9d790ec`): [INC-206] search-indexer: root cause index_corruption. rebuild_index was approved and verified. Rebuilding the index is the standard and effective fix for search index corruption on the search-indexer service.

---
Generated by Blackbox from the Meko decision trace. No model was used to write this report.