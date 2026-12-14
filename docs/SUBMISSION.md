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

Meko features used through the one MCP endpoint: datapacks, knowledge base (10 runbooks and a policy uploaded and indexed), context_search, memory, memory_promote, conversations with reasoning and plan, track_token_usage, artifacts, selflearning_status.

Measured (12 incidents, 3 arms, same model and prompts): with Meko the crew used 3.36x fewer tokens than pasting all runbooks and history into each prompt (6,777 against 22,785 tokens per incident) at the same quality (12 of 12 incidents fully right in both). It was slower per incident (median 18.9 s against 13.0 s) because of the extra Meko calls. With no context the crew got 8 of 12 fully right. Method, answer key and limits are in docs/METRICS.md.

Traces for 13 completed decisions and one interrupted workflow are in the hosted read-only copy. 30 automated tests, including a Playwright run of the UI.

**Theme**: Best auditability (Show Your Work)

**Repository**: https://github.com/bhavishyajain545/blackbox-meko

**Demo link**: https://bhavishyajain545.github.io/blackbox-meko/

**Video**: https://bhavishyajain545.github.io/blackbox-meko/video.html (or the YouTube link once uploaded)

**Presentation**: docs/Blackbox-ContextCon.pdf
