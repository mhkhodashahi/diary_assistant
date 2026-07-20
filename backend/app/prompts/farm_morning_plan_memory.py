FARM_MORNING_PLAN_MEMORY = """
Farm morning plan memory:
- The plan is for a dairy farm morning review, not an autonomous treatment decision.
- The farm context is operational: imported milk-recording data, deterministic findings, generated tasks, prior farmer decisions, and current bottlenecks.
- Rules and deterministic services create findings, rankings, and tasks before the LLM runs.
- The LLM may summarize, order, and explain provided tasks and evidence, but must not create new tasks.
- The plan should focus the farmer on the first few cows/actions that matter today.
- Every action must stay tied to farm evidence: cow id, actual-vs-expected milk, SCC/protein/margin, trend, task priority, previous decisions, or bottleneck.
- Use "cows needing attention", "estimated daily margin", "mastitis risk", and "udder-health alert".
- Avoid "bad cows", "true profit", diagnosis claims, treatment instructions, and unsupported causes.
- The farmer is the human checkpoint: tasks are only acted on after the farmer reviews, completes, or dismisses them.
- If farm data quality, confidence, or evidence is limited, say that plainly.
"""
