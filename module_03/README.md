# Module 3 | Compare Direct Tool Use and Delegation

Run the same financial questions through two ADK designs. Give a single agent
both tools, then give a manager two `AgentTool` specialists. The specialists
share the same simulated quote data and policy excerpts as the single agent.

| Design | ADK wiring |
| --- | --- |
| Single agent | Two `FunctionTool` instances for quotes and policy passages. |
| Manager | Two `AgentTool` instances. The financial quant and policy analyst each call their own `FunctionTool`. |

The quote tool uses the Module 1 price fixture. The policy tool returns fixed
passages and source lines from the Module 2 answer key. The order-volume
passage also mentions 5%, so check what each cited percentage measures.

## Rehearse the five cases

Open [the notebook](03_workflow_agent.ipynb) or run these commands from the
repository root in the workshop Python environment.

```bash
python -m module_03.routing_lab
python -m module_03.routing_lab --case mixed --case quote-timeout --trace
```

| Case | What a correct run must do |
| --- | --- |
| Quote | Report the simulated LUMR quote of $245.50 USD. |
| Policy | Cite the 5% cap and the 15% speculative-tech stop-loss rule. Flag that LUMR's classification is unknown. |
| Mixed | Return both sections. The proposed 8% position breaches the cap. |
| Unknown ticker | Return an explicit missing-quote status for ZZZZ. |
| Quote timeout | Report the timed-out quote and still complete the policy assessment. |

An ADK callback supplies scripted model decisions offline. The runner still
executes the tools and specialists and captures their arguments and results.
The answer check grades each requested section against the case rubric. The
route check compares actual tool calls with the required calls, including
calls inside the specialists. A grounded answer needs the correct data and
the correct route.

## Measure the live trade-off

```bash
python -m module_03.routing_lab --live --case mixed --case quote-timeout --trace
```

Gemini 3.5 Flash-Lite replaces the scripted turns and uses the same tools and
rubric. Use `--live` alone to compare every case. The scorecard counts model
turns across the parent and specialists and measures end-to-end elapsed time.
The default five-second spacing counts toward that elapsed time. Use
`--pause-seconds 0` when your quota permits a timing comparison without
deliberate pauses.

Start with the mixed question. Find the part of the trace where the manager
combines both specialist results. Then compare how each design handles the
quote timeout. Which design would you ship for this tool set, and what would
make you revisit that choice?

## Original manager with Chroma MCP

The [original manager app](manager_agent/agent.py) delegates to the Module 1
assistant and the bundled Module 2 Chroma MCP agent. This diagram and
`python module_03/test_module_3.py` exercise that integration.

![Original Module 3 manager and MCP architecture](adk-workshop-module3.png)
