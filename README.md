# AI Agent Workshop 🚀

Welcome to the **AI Agent Workshop**. In this hands-on course, you will learn how to architect, build, and deploy production-grade AI Agents using the **Google Agent Development Kit (ADK)** and **Gemini** models.

## Project Overview

You will build an **Autonomous Financial Research Team** designed for enterprise use. This system evolves from a simple script into a sophisticated, multi-agent organization capable of complex financial reasoning, deep research, and executive reporting.

## The Agent Evolution

The workshop follows a progressive "Crawl, Walk, Run" methodology, where you build layers of capability module by module:

### Phase 1: The Specialist (Module 1 & 2)
You start by building individual experts:
*   **The Quant**: uses simulated quotes and holdings to run portfolio stress tests, and can draft reusable ADK skills.
*   **The Analyst**: grounded in internal knowledge (Investment Policies, Strategy Papers) using Retrieval-Augmented Generation (RAG).

### Phase 2: The Manager (Module 3)
You introduce hierarchy:
*   **The Manager**: Compare an agent with direct access to both tools against a manager that delegates to specialists. Measure answer quality, routing, model turns, and elapsed time.

### Phase 3: The Organization (Module 4)
You implement complex orchestration:
*   **The Research Team**: Run a bounded ADK review loop. Verify structured findings against retrieved passages, then write a cited memo or explain which evidence is missing.

## Workshop Structure

| Module | Topic | Key Concepts |
| :--- | :--- | :--- |
| **[Module 1](module_01/)** | **From a Quote Tool to Portfolio Skills** | Function Calling, Skill Loading, Skill Authoring |
| **[Module 2](module_02/)** | **Build and Benchmark a RAG Analyst** | Chunking, Retrieval Evaluation, Grounding, MCP |
| **[Module 3](module_03/)** | **Compare Direct Tool Use and Delegation** | AgentTool, Routing, Traces, Failure Handling |
| **[Module 4](module_04/)** | **Review Evidence Before Writing a Memo** | Workflow Graphs, Structured Output, Retries, Evidence Gates |

## Getting Started

### 1. Prerequisites
-   Python 3.10+ *(64-bit Python 3.11 or 3.12 is recommended on Windows so `pip` installs prebuilt wheels without needing Visual Studio C++ Build Tools)*
-   Google ADK 2.8.0+ *(installed in the next step)*
-   A free Google AI Studio API key (instructions below)

### 2. Environment Setup

#### macOS / Linux
1.  **Clone the repository**:
    ```bash
    git clone https://github.com/heiko-hotz/financial-assistant-adk-workshop.git
    cd financial-assistant-adk-workshop
    ```

2.  **Create and activate a virtual environment**:
    ```bash
    python3 -m venv .venv
    source .venv/bin/activate
    ```

3.  **Install dependencies**:
    ```bash
    pip install "google-adk[mcp]" google-genai python-dotenv chromadb uv jupyter
    ```
    *(Optional — if running the Module 2 MCP section or `adk web`, pre-install `chroma-mcp` into `.venv/bin`):*
    ```bash
    UV_TOOL_BIN_DIR=.venv/bin uv tool install --force --with "pydantic<2.14" chroma-mcp
    ```

#### Windows (PowerShell / Command Prompt)
1.  **Clone the repository**:
    ```powershell
    git clone https://github.com/heiko-hotz/financial-assistant-adk-workshop.git
    cd financial-assistant-adk-workshop
    ```

2.  **Create and activate a virtual environment** *(use `python` or `py -3` instead of `python3`)*:
    *   **PowerShell**:
        ```powershell
        python -m venv .venv
        .venv\Scripts\Activate.ps1
        ```
        *(If PowerShell blocks script execution, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process` first, then rerun `.venv\Scripts\Activate.ps1`.)*
    *   **Command Prompt (`cmd`)**:
        ```cmd
        python -m venv .venv
        .venv\Scripts\activate.bat
        ```

3.  **Install dependencies** *(use double quotes around `"google-adk[mcp]"`)*:
    ```powershell
    python -m pip install --upgrade pip
    pip install "google-adk[mcp]" google-genai python-dotenv chromadb uv jupyter
    ```
    *(If `numpy` fails with `metadata-generation-failed`, your Python version may be too new or 32-bit without prebuilt wheels. Retry with `pip install --only-binary=:all: "google-adk[mcp]" google-genai python-dotenv chromadb uv jupyter`, or recreate `.venv` with 64-bit Python 3.12 — deactivate first so Windows does not lock `uv.exe` inside the `.venv` being replaced:)*
    ```powershell
    deactivate
    python -m pip install --user uv
    python -m uv venv --python 3.12 --clear --seed .venv
    ```
    *(Works in both PowerShell and Command Prompt. Afterward, reactivate `.venv` from step 2 and rerun the `pip install` command above.)*

    *(Optional — if running the Module 2 MCP section or `adk web`, pre-install `chroma-mcp` into `.venv\Scripts`):*
    *   **PowerShell**:
        ```powershell
        $env:UV_TOOL_BIN_DIR = "$PWD\.venv\Scripts"
        uv tool install --force --with "pydantic<2.14" chroma-mcp
        ```
    *   **Command Prompt (`cmd`)**:
        ```cmd
        set "UV_TOOL_BIN_DIR=%CD%\.venv\Scripts" && uv tool install --force --with "pydantic<2.14" chroma-mcp
        ```

### 3. Get a free Gemini API key

1. Open the [Google AI Studio API Keys page](https://aistudio.google.com/app/api-keys), sign in, and click **Create API key**.

   ![Google AI Studio API Keys page with the Create API key button highlighted](assets/gemini-api-key/01-create-api-key.png)

2. In the project selector, choose **Create project** if you do not already have
   a suitable Google Cloud project.

   ![Google AI Studio project selector with Create project highlighted](assets/gemini-api-key/02-create-project.png)

3. Select a project without billing enabled for free-tier use, then click
   **Create key**.

   ![Google AI Studio Create a new key dialog with Create key highlighted](assets/gemini-api-key/03-create-key.png)

4. Click **Copy key**, then create a `.env.local` file in the repository root with your key:

   ![Google AI Studio API key details dialog with Copy key highlighted](assets/gemini-api-key/04-copy-api-key.png)

   *   **macOS / Linux**:
       ```bash
       printf 'GOOGLE_API_KEY=your_api_key_here\n' > .env.local
       ```
   *   **Windows (PowerShell)** *(avoids a hidden `.txt` extension from Notepad)*:
       ```powershell
       Set-Content -Path .env.local -Value "GOOGLE_API_KEY=your_api_key_here" -Encoding utf8
       ```
   *   **Windows (Command Prompt)** *(keep no space before `>` so no trailing space is added to the key)*:
       ```cmd
       echo GOOGLE_API_KEY=your_api_key_here>.env.local
       ```

The API key itself is free, and Gemini 3.5 Flash-Lite currently offers free-tier input and output subject to project-specific limits. Check **Rate Limit** in AI Studio for the limits that apply to your project. Free-tier prompts may be used to improve Google's products, so use only the simulated workshop documents—not confidential or customer data. Never commit `.env.local` or share your API key.

### 4. Running the Workshop
Run all commands below from the **repository root** with `.venv` activated (`source .venv/bin/activate` on macOS/Linux, `.venv\Scripts\Activate.ps1` in PowerShell, or `.venv\Scripts\activate.bat` in Command Prompt).

Each module includes both a Jupyter Notebook (`.ipynb`) and a terminal CLI (`python -m ...`). All `python -m` commands work identically on macOS/Linux, PowerShell, and Command Prompt.

Start JupyterLab directly from your virtual environment:
*   **macOS / Linux / PowerShell**:
    ```bash
    python -m jupyter lab module_01/01_fast_track_agent.ipynb
    ```
*   **Windows (Command Prompt)**:
    ```cmd
    python -m jupyter lab module_01\01_fast_track_agent.ipynb
    ```
*(Running via `python -m jupyter lab` ensures Jupyter executes directly within your activated `.venv` and uses its installed packages and MCP tools.)*

Or run each module from the terminal (same command on macOS, Linux, and Windows):

| Module | Notebook | Terminal CLI |
| :--- | :--- | :--- |
| **[Module 1](module_01/)** | `module_01/01_fast_track_agent.ipynb` | `python -m module_01.portfolio_lab --model-call-interval 5` |
| **[Module 2](module_02/)** | `module_02/02_rag_agent.ipynb` | `python -m module_02.rag_lab` |
| **[Module 3](module_03/)** | `module_03/03_workflow_agent.ipynb` | `python -m module_03.routing_lab` |
| **[Module 4](module_04/)** | `module_04/04_complex_workflows.ipynb` | `python -m module_04.review_lab` |

### Free-tier rate limits

Gemini limits are applied per project and can vary. Check the active limits for
your project on the [AI Studio Rate Limit dashboard](https://aistudio.google.com/rate-limit)
before running several agents back-to-back. As of **6 August 2026**, the free
test project used to validate this workshop showed limits of **15 requests per
minute (RPM)**, **250,000 input tokens per minute (TPM)**, and **500 requests per
day (RPD)** for Gemini 3.5 Flash-Lite. Treat these as a dated reference rather
than guaranteed limits for your project.

The later modules make multiple model requests for planning, retrieval, review,
and reporting, so rapidly executing every notebook and smoke script can exhaust
a free project's requests-per-minute allowance even though each module works on
its own.

If you receive `429 RESOURCE_EXHAUSTED`, wait for the retry interval shown in
the error (or until the minute window clears), then rerun that module. This is a
temporary quota limit, not evidence that the API key is invalid. See Google's
[Gemini API rate-limit guide](https://ai.google.dev/gemini-api/docs/rate-limits)
for the current rules.

## Technologies Used
-   **Google ADK**: Framework for agent construction, orchestration, and evaluation.
-   **Gemini 3.5 Flash-Lite**: Fast, cost-effective LLM for high-throughput agent tasks.
-   **ChromaDB**: Open-source embedding database for RAG.
-   **Model Context Protocol (MCP)**: Standard interface for connecting AI models to data.
