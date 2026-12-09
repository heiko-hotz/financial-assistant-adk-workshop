# Module 4 | Review Evidence Before Writing a Memo

Build on the LUMR policy case from Module 3. An analyst and a reviewer inspect
the retrieved passages for a proposed 8% position with a 20% stop-loss. A Python
gate chooses what the ADK workflow does with their structured responses.

```mermaid
flowchart LR
    Retrieve[Retrieve passages] --> Analyst[Analyst cites findings]
    Analyst --> Review[Reviewer verifies citations]
    Review --> Gate{Python evidence gate}
    Gate -->|Complete evidence and approval| Memo[Write cited memo]
    Gate -->|Attempts remain| Retrieve
    Gate -->|Attempt limit reached| Stop[Return missing evidence]
```

The two ADK agents use Pydantic output schemas. The analyst supplies the
required finding, passage ID, and full source sentence. The reviewer returns
an approve or revise decision, the accepted findings, and any missing
requirements. The [gate](review_lab.py) checks both findings against the
passages retrieved on that attempt. It requires the single-stock cap and the
complete speculative-tech stop-loss rule, including its qualification.
The conditional edges and retry back-edge are part of the ADK
[workflow graph](https://adk.dev/graphs/routes/).

## Run the four cases

Open [the notebook](04_complex_workflows.ipynb), or run these commands from the
repository root with `.venv` activated (`source .venv/bin/activate` on
macOS/Linux, `.venv\Scripts\Activate.ps1` in Windows PowerShell, or
`.venv\Scripts\activate.bat` in Command Prompt). All `python -m` commands below
work identically on macOS, Linux, and Windows.

```bash
python -m module_04.review_lab
python -m module_04.review_lab --case retry --max-attempts 1
```

| Case | First retrieval and review | Outcome with two attempts |
| --- | --- | --- |
| Ready (`approved`) | Both required passages are retrieved and verified. | Write the memo on attempt 1. |
| Recoverable (`retry`) | The stop-loss passage is missing. | Retrieve the missing passage and write the memo on attempt 2. |
| Missing evidence | Every attempt lacks the stop-loss passage. | Stop after attempt 2 and name the missing evidence. |
| False approval | The scripted reviewer cites a passage that was never retrieved. | Reject the approval and withhold the memo. |

The writer receives only the passages that passed the gate. Its template
shows that the proposed weight breaches the cap and flags that LUMR's
classification is unknown. The reviewer is approving the evidence for a
memo about the simulated proposal.

## Use Gemini for the analyst and reviewer

```bash
python -m module_04.review_lab --live --case retry --case missing-evidence
```

The live workflow uses Gemini 3.5 Flash-Lite with the same fixed passage sets
and attempt limits. It loads `GOOGLE_API_KEY` from `.env.local` and spaces
Gemini calls at least five seconds apart. The offline false-approval case
lets you exercise the gate against an intentionally incorrect review.

Compare the first review in the retry case with the second. Then set the
attempt limit to one and inspect why the same first review leads to a
different outcome. Explain how the gate distinguishes the 5% cap on position
size from the 5% daily order-volume threshold.

## Original research team with Chroma MCP

The [original research team](complex_agent/agent.py) uses `SequentialAgent`,
`LoopAgent`, and the Module 2 MCP analyst. The diagram shows that flow.
Run `python module_04/test_module_4.py` (`python module_04\test_module_4.py` in
Windows Command Prompt) for its live smoke test.

![Original Module 4 research team and MCP architecture](adk-workshop-module4.png)
