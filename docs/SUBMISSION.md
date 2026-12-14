# Submission text (ContextCon, theme 7: Best auditability)

**Title**

Blackbox: why did the agent do that? Answered from the Meko trace

**Description**

Blackbox is an incident-response crew of three agents (triage, fixer, reviewer) that makes real decisions for a synthetic online shop: how severe an incident is, what caused it, which action fixes it, and whether the crew may apply that action or must hand it to a human under a written change policy.

Every agent turn is written to Meko: the decision, the agent's reasoning, each item it retrieved and whether it used it, tool calls, token counts and timings. One incident is one Meko conversation. The app has no database of its own, so everything it shows is rebuilt from Meko:

- Decision timeline with step-by-step replay.
- "Explain this decision": a plain-language account for a non-technical reader, assembled from trace fields with no model call.
- Audit report generated from trace data and stored back in Meko as an artifact.
- Resume: a workflow killed half way continues from its stored turns; finished steps are not run or paid for again.
- Shared memory: after each incident the reviewer writes a lesson; on a later incident another agent retrieves it and the trace shows who wrote it. A person can promote a lesson to collective memory.
- Context health: Meko's self-learning report of which crew searches matched weakly.

Meko features used through the one MCP endpoint: datapacks, knowledge base (10 runbooks and a policy uploaded and indexed), context_search, knowledgebase_search, memory (add and search), memory_promote (collective memory, retrieved again by the crew on later incidents), conversations with reasoning and plan, track_token_usage, artifacts, selflearning_status.

Measured (12 incidents, 3 repetitions, so 36 runs per arm; same model, prompts and tools): with Meko the crew used 3.53x fewer tokens than pasting every runbook and all history into each prompt (6,424 against 22,677 tokens per incident; 3.50x to 3.56x across repetitions). 34 of 36 runs were fully right with Meko, 36 of 36 with stuffing and 24 of 36 with no context; both Meko misses are the same borderline severity rating on one incident. Time per incident was about the same (23.1 s against 23.8 s). With a knowledge base 8 times larger the gap grew to 21.9x (one run per incident; 9 of 12 fully right with Meko, 12 of 12 with stuffing). Cost uses Google's published price for the model. Method, answer key and limits are in docs/METRICS.md.

The hosted read-only copy holds 14 decisions, including one resumed after a crash before the reviewer and one resumed after the fix was applied but before it was recorded. 46 automated tests run offline, including Playwright runs of the UI; four more Playwright tests drive the UI against the live Meko datapack, read-only.

**Theme**: Best auditability (Show Your Work)

**Repository**: https://github.com/bhavishyajain545/blackbox-meko

**Demo link**: https://bhavishyajain545.github.io/blackbox-meko/

**Video**: https://youtu.be/ov98FK7Ko_g (also https://bhavishyajain545.github.io/blackbox-meko/video.html)

**Presentation**: docs/Blackbox-ContextCon.pdf
