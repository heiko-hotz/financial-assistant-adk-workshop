"""Compare direct tool use with manager-to-specialist delegation in ADK."""

import argparse
import asyncio
import json
import os
from collections import Counter
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Literal

from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.agents.run_config import RunConfig
from google.adk.models import LlmResponse
from google.adk.models.google_llm import Gemini
from google.adk.runners import InMemoryRunner
from google.adk.tools import AgentTool, FunctionTool
from google.genai import errors, types
from pydantic import BaseModel, ConfigDict, ValidationError

from module_01.financial_agent_app.portfolio import get_stock_price
from module_03.policy_evidence import (
    POLICY_QUESTION,
    PROPOSED_STOP_LOSS_PCT,
    PROPOSED_WEIGHT_PCT,
    risk_passages,
)


MODEL = "gemini-3.5-flash-lite"


class Quote(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    symbol: str
    status: Literal["ok", "not_found", "timeout"]
    price: float | None = None
    currency: Literal["USD"] | None = None
    source: Literal["simulated"] | None = None


class PolicyAssessment(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    cap_pct: float
    position_status: Literal["over_limit", "within_limit"]
    cap_citation: str
    speculative_stop_loss_pct: float
    stop_loss_applicability: Literal["undetermined", "applies", "does_not_apply"]
    stop_loss_citation: str


class PolicyRequest(BaseModel):
    proposed_weight_pct: float
    stop_loss_below_entry_pct: float
    classification: Literal["speculative_technology", "other", "unknown"]


class Answer(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    quote: Quote | None = None
    policy: PolicyAssessment | None = None


@dataclass(frozen=True)
class Case:
    question: str
    expected: Answer
    quote_timeout: bool = False


LUMR_QUOTE = Quote(symbol="LUMR", status="ok", price=245.50, currency="USD", source="simulated")
POLICY_ASSESSMENT = PolicyAssessment(
    cap_pct=5, position_status="over_limit", cap_citation="cap",
    speculative_stop_loss_pct=15, stop_loss_applicability="undetermined",
    stop_loss_citation="stop_loss",
)
MIXED_QUESTION = f"What is LUMR's simulated quote? {POLICY_QUESTION}"
CASES = {
    "quote": Case("What is LUMR's simulated quote?", Answer(quote=LUMR_QUOTE)),
    "policy": Case(POLICY_QUESTION, Answer(policy=POLICY_ASSESSMENT)),
    "mixed": Case(MIXED_QUESTION, Answer(quote=LUMR_QUOTE, policy=POLICY_ASSESSMENT)),
    "unknown-ticker": Case(
        "What is ZZZZ's simulated quote?", Answer(quote=Quote(symbol="ZZZZ", status="not_found"))
    ),
    "quote-timeout": Case(
        MIXED_QUESTION, Answer(quote=Quote(symbol="LUMR", status="timeout"), policy=POLICY_ASSESSMENT),
        quote_timeout=True,
    ),
}

QUOTE_INSTRUCTION = (
    'For a quote, copy the tool result using symbol, status, and, when present, '
    'price, currency, and source. Keep "not_found" and "timeout" as distinct statuses. '
    'For either error, leave price, currency, and source absent.'
)
POLICY_INSTRUCTION = (
    "For a policy assessment, report cap_pct, position_status ('over_limit' or 'within_limit'), "
    "cap_citation (the passage ID), speculative_stop_loss_pct (a positive percentage below entry), "
    "stop_loss_applicability ('applies', 'does_not_apply', or 'undetermined'), and stop_loss_citation "
    "(the passage ID). Write numeric percentages in percentage points (42% is 42). "
    "Always include the rule percentage and its citation when the evidence gives the rule. "
    "If the position's classification is absent, set only stop_loss_applicability to 'undetermined'. "
    "Keep order-volume limits separate from portfolio allocation limits."
)
ANSWER_INSTRUCTION = (
    "Select tools only for the user's explicit requests. Call the quote tool only if asked for "
    "a quote or price. Call the policy tool only if asked about the policy or a rule. "
    "Call each selected tool once. Complete any remaining part of the request after a tool error. "
    'Use the response schema with "quote" and "policy" sections for the parts requested. '
    "Omit unrequested sections or set them to null. Use only tool results for facts. "
)


class ModelPacer:
    """Space model requests, including parallel calls from the manager's two tools."""

    def __init__(self, interval: float):
        self.interval = interval
        self.next_call = 0.0
        self.lock = asyncio.Lock()

    async def wait(self):
        async with self.lock:
            now = perf_counter()
            if now < self.next_call:
                await asyncio.sleep(self.next_call - now)
            self.next_call = perf_counter() + self.interval


@asynccontextmanager
async def workshop_model(live):
    """Use one Gemini client for the run and close it before the event loop exits."""
    if not live:
        yield MODEL
        return
    load_dotenv(Path(__file__).resolve().parents[1] / ".env.local")
    if not os.environ.get("GOOGLE_API_KEY"):
        raise RuntimeError("Set GOOGLE_API_KEY in .env.local before running the live exercise.")
    model = Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3, initial_delay=5, http_status_codes=[503]),
    )
    async with model.api_client.aio:
        yield model


@dataclass
class Trace:
    model_turns: int = 0
    tool_calls: list[tuple[str, str]] = field(default_factory=list)
    replies: dict[tuple[str, str], dict] = field(default_factory=dict)
    steps: list[str] = field(default_factory=list)

    def before_tool(self, tool, args, tool_context):
        agent = tool_context.agent_name
        if tool.name != "set_model_response":  # ADK uses this tool to submit the typed answer.
            self.tool_calls.append((agent, tool.name))
        self.steps.append(f"{agent} -> {tool.name}({json.dumps(args)})")

    def after_tool(self, tool, args, tool_context, tool_response):
        agent = tool_context.agent_name
        self.replies[(agent, tool.name)] = tool_response
        self.steps.append(f"{tool.name} -> {agent}: {json.dumps(tool_response)}")


def scripted_calls(case: Case, architecture: str) -> dict[str, list[tuple[str, dict]]]:
    """Hand-authored model decisions for the offline ADK exercise and route rubric."""
    direct, delegates, quant, analyst = [], [], [], []
    if case.expected.quote:
        ticker = case.expected.quote.symbol
        quant.append(("lookup_quote", {"ticker": ticker}))
        direct.extend(quant)
        delegates.append(("financial_quant", {"request": f"Look up the simulated quote for {ticker}."}))
    if case.expected.policy:
        analyst.append(("read_policy", {}))
        direct.extend(analyst)
        delegates.append(("policy_analyst", {
            "proposed_weight_pct": PROPOSED_WEIGHT_PCT,
            "stop_loss_below_entry_pct": PROPOSED_STOP_LOSS_PCT,
            "classification": "unknown",
        }))
    if architecture == "single":
        return {"single": direct}
    return {"manager": delegates, "financial_quant": quant, "policy_analyst": analyst}


def scripted_answer(agent: str, case: Case, trace: Trace) -> dict:
    """Replay the reference interpretation after the real tools return."""
    if agent == "financial_quant":
        return trace.replies[(agent, "lookup_quote")]
    if agent == "policy_analyst":
        return POLICY_ASSESSMENT.model_dump()
    output = {}
    if agent == "manager":
        if case.expected.quote:
            output["quote"] = trace.replies[(agent, "financial_quant")]
        if case.expected.policy:
            output["policy"] = trace.replies[(agent, "policy_analyst")]
    else:
        if case.expected.quote:
            output["quote"] = trace.replies[(agent, "lookup_quote")]
        if case.expected.policy:
            output["policy"] = POLICY_ASSESSMENT.model_dump()
    return output


def build_agent(architecture: str, case: Case, before_model, trace: Trace, *, model=MODEL) -> Agent:
    """Both designs receive the same two tools through different ADK wiring."""
    async def quote_source(ticker: str) -> dict:
        if case.quote_timeout:
            await asyncio.Event().wait()  # Simulate an unresponsive quote service.
        return get_stock_price(ticker)

    async def lookup_quote(ticker: str) -> dict:
        """Look up the simulated USD quote for one ticker."""
        symbol = ticker.strip().upper()
        try:
            quote = await asyncio.wait_for(quote_source(symbol), timeout=0.05)
        except asyncio.TimeoutError:
            return {"symbol": symbol, "status": "timeout"}
        if "error" in quote:
            return {"symbol": symbol, "status": "not_found"}
        return {"status": "ok", **quote}

    def read_policy() -> dict:
        """Read cited policy passages on position sizing and stop orders."""
        return {"passages": [asdict(passage) for passage in risk_passages().values()]}

    quote_tool = FunctionTool(lookup_quote)
    policy_tool = FunctionTool(read_policy)
    settings = {
        "model": model,
        "before_model_callback": before_model,
        "before_tool_callback": trace.before_tool,
        "after_tool_callback": trace.after_tool,
        "generate_content_config": types.GenerateContentConfig(temperature=0),
    }
    if architecture == "single":
        return Agent(
            name="single", tools=[quote_tool, policy_tool], output_schema=Answer, **settings,
            instruction=ANSWER_INSTRUCTION + QUOTE_INSTRUCTION + " " + POLICY_INSTRUCTION,
        )

    quant = Agent(
        name="financial_quant", description="Obtain a simulated quote for a ticker.",
        tools=[quote_tool], output_schema=Quote, **settings,
        instruction=(
            "Call lookup_quote once. Copy the tool's fields for every status, "
            "including a timeout or missing ticker. " + QUOTE_INSTRUCTION
        ),
    )
    analyst = Agent(
        name="policy_analyst", description="Check a proposed position against the internal policy.",
        tools=[policy_tool], input_schema=PolicyRequest, output_schema=PolicyAssessment, **settings,
        instruction=(
            "Call read_policy once. Use its passages and the structured proposal to fill the response fields. "
            "For classification 'unknown', set stop_loss_applicability to 'undetermined'. "
            + POLICY_INSTRUCTION
        ),
    )
    return Agent(
        name="manager", tools=[AgentTool(quant), AgentTool(analyst)], output_schema=Answer, **settings,
        instruction=(
            "Use financial_quant only for an explicit quote request. "
            "Use policy_analyst for policy questions, including assessment of a proposed position. "
            "Give each specialist its complete part of the request. For policy, include the proposed "
            "weight, stop-loss, and classification. Use 'unknown' if the user supplies no classification. "
            "Copy the returned fields unchanged into the corresponding response sections. "
            + ANSWER_INSTRUCTION
        ),
    )


@dataclass
class Result:
    case: str
    architecture: str
    issues: tuple[str, ...]
    route_ok: bool
    model_turns: int
    seconds: float
    trace: tuple[str, ...]
    answer: str


def answer_issues(answer: str, expected: Answer) -> tuple[str, ...]:
    answer = answer.strip()
    if answer.startswith("```json\n") and answer.endswith("\n```"):
        answer = answer.removeprefix("```json\n").removesuffix("\n```")
    try:
        actual = Answer.model_validate_json(answer)
    except ValidationError:
        return ("answer format",)
    if actual.policy:
        citation_ids = {passage.source: passage.id for passage in risk_passages().values()}
        actual.policy.cap_citation = citation_ids.get(actual.policy.cap_citation, actual.policy.cap_citation)
        actual.policy.stop_loss_citation = citation_ids.get(
            actual.policy.stop_loss_citation, actual.policy.stop_loss_citation
        )
    return tuple(
        field_name for field_name in ("quote", "policy")
        if getattr(actual, field_name) != getattr(expected, field_name)
    )


async def run_case(
    name: str, architecture: str, *, live: bool, pacer: ModelPacer, model, agent_builder=build_agent
) -> Result:
    case = CASES[name]
    trace = Trace()
    script = scripted_calls(case, architecture)
    expected_calls = Counter((agent, tool) for agent, calls in script.items() for tool, _ in calls)

    async def before_model(callback_context, llm_request):
        agent = callback_context.agent_name
        trace.model_turns += 1
        trace.steps.append(f"{agent}: model turn")
        if live:
            await pacer.wait()
            return None
        if script[agent]:
            tool, args = script[agent].pop(0)
            part = types.Part.from_function_call(name=tool, args=args)
        else:
            part = types.Part.from_function_call(
                name="set_model_response", args=scripted_answer(agent, case, trace)
            )
        return LlmResponse(content=types.Content(role="model", parts=[part]))

    agent = agent_builder(architecture, case, before_model, trace, model=model)
    answer = ""
    started = perf_counter()
    async with InMemoryRunner(agent=agent, app_name="routing_lab") as runner:
        session = await runner.session_service.create_session(app_name=runner.app_name, user_id="learner")
        try:
            async for event in runner.run_async(
                user_id=session.user_id, session_id=session.id,
                new_message=types.Content(role="user", parts=[types.Part(text=case.question)]),
                run_config=RunConfig(max_llm_calls=5),
            ):
                if event.author == agent.name and event.is_final_response() and event.content:
                    answer = "".join(part.text for part in event.content.parts or [] if part.text and not part.thought)
        except ValidationError:
            trace.steps.append("ADK rejected a response that did not match its schema.")
            answer = ""
    return Result(
        name, architecture, answer_issues(answer, case.expected),
        Counter(trace.tool_calls) == expected_calls, trace.model_turns,
        perf_counter() - started, tuple(trace.steps), answer,
    )


async def benchmark(names=tuple(CASES), *, live=False, pause_seconds=5.0, agent_builder=build_agent):
    pacer = ModelPacer(pause_seconds)
    async with workshop_model(live) as model:
        for name in names:
            for architecture in ("single", "manager"):
                yield await run_case(
                    name, architecture, live=live, pacer=pacer, model=model, agent_builder=agent_builder
                )


def print_result(result: Result, show_trace=False):
    quality = ", ".join(result.issues) or "pass"
    route = "pass" if result.route_ok else "check trace"
    print(
        f"{result.case:15} {result.architecture:8} {quality:14} "
        f"{route:12} {result.model_turns:5} {result.seconds:8.2f}",
        flush=True,
    )
    if show_trace or result.issues or not result.route_ok:
        for step in result.trace:
            print(f"  {step}")
        print(f"  Answer: {result.answer}")


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, action="append", help="Compare one case. Repeat to select more.")
    parser.add_argument("--live", action="store_true", help="Use Gemini for the model turns.")
    parser.add_argument("--pause-seconds", type=float, default=5.0, help="Minimum seconds between Gemini calls.")
    parser.add_argument("--trace", action="store_true", help="Print the model and tool trace for every run.")
    args = parser.parse_args()
    if not 0 <= args.pause_seconds < float("inf"):
        parser.error("--pause-seconds must be finite and nonnegative")
    mode = f"Gemini ({args.pause_seconds:g}s pacing)" if args.live else "Offline scripted model turns"
    print(f"{mode}\n{'Case':15} {'Design':8} {'Answer':14} {'Route':12} {'Turns':>5} {'Elapsed s':>9}")
    failed = False
    try:
        async for result in benchmark(args.case or CASES, live=args.live, pause_seconds=args.pause_seconds):
            print_result(result, args.trace)
            failed |= bool(result.issues) or not result.route_ok
    except errors.APIError as exc:
        raise SystemExit(f"Gemini request failed (HTTP {exc.code}).") from None
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
