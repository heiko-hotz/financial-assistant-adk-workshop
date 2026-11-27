"""Use a bounded ADK workflow to review the evidence for a simulated trade memo."""

import argparse
import asyncio
import json
import re
from contextlib import AsyncExitStack
from dataclasses import asdict, dataclass
from typing import Literal

from google.adk import Event, Workflow
from google.adk.agents import Agent, Context
from google.adk.models import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import errors, types
from pydantic import BaseModel, ConfigDict, ValidationError

from module_03.policy_evidence import (
    POLICY_QUESTION,
    PROPOSED_STOP_LOSS_PCT,
    PROPOSED_WEIGHT_PCT,
    PolicyPassage,
    risk_passages,
)
from module_03.routing_lab import ModelPacer, workshop_model


Requirement = Literal["position_cap", "stop_loss_rule"]
REQUIRED_PASSAGES: dict[Requirement, str] = {"position_cap": "cap", "stop_loss_rule": "stop_loss"}
REQUIREMENT_NAMES = {"position_cap": "single-stock cap", "stop_loss_rule": "speculative-tech stop-loss rule"}
COMPLETE = ("cap", "stop_loss", "order_volume")
INCOMPLETE = ("cap", "order_volume")
CASES = {
    "approved": (COMPLETE,),
    "retry": (INCOMPLETE, COMPLETE),
    "missing-evidence": (INCOMPLETE,),
    "false-approval": (INCOMPLETE,),
}


class Finding(BaseModel):
    model_config = ConfigDict(strict=True)

    requirement: Requirement
    passage_id: str
    quote: str


class Draft(BaseModel):
    model_config = ConfigDict(strict=True)

    findings: list[Finding]


class Review(BaseModel):
    model_config = ConfigDict(strict=True)

    decision: Literal["approve", "revise"]
    approved_findings: list[Finding]
    missing_requirements: list[Requirement]


class Outcome(BaseModel):
    status: Literal["memo", "blocked"]
    attempts: int
    reasons: list[str]
    memo: str | None = None


@dataclass(frozen=True)
class LabRun:
    outcome: Outcome
    trace: tuple[str, ...]


ANALYST_INSTRUCTION = (
    "Extract the single-stock portfolio cap as 'position_cap' and the rule about the "
    "stop-loss trigger for speculative technology positions as 'stop_loss_rule'. "
    "Provide one finding per supported requirement. Copy the passage ID and complete "
    "sentence verbatim for each finding. Omit a finding if its rule is absent. "
    "Review the rule separately from whether it applies to LUMR. "
    "The regular order-volume limit concerns a different metric."
)
REVIEWER_INSTRUCTION = (
    "Review the analyst's draft against the retrieved passages. For each requirement, "
    "verify the passage ID and complete verbatim quote and confirm the passage states "
    "that rule. Check 'position_cap' for the cap on a single stock as a share of the "
    "portfolio and 'stop_loss_rule' for the trigger below entry for speculative technology. "
    "Copy supported draft findings to approved_findings. Put every other requirement "
    "in missing_requirements. Approve only if both requirements are supported, with "
    "missing_requirements empty. 'Approve' applies to the evidence for the memo."
)


def reference_findings(available: dict[str, PolicyPassage]) -> list[Finding]:
    return [
        Finding(requirement=requirement, passage_id=passage_id, quote=available[passage_id].text)
        for requirement, passage_id in REQUIRED_PASSAGES.items() if passage_id in available
    ]


def review_problems(draft: Draft, review: Review, available: dict[str, PolicyPassage]) -> list[str]:
    """Require both findings, with exact quotes from the current retrieval results."""
    problems = []
    for requirement, passage_id in REQUIRED_PASSAGES.items():
        label = REQUIREMENT_NAMES[requirement]
        if passage_id not in available:
            problems.append(f"Retrieve the missing {label} passage.")
            continue
        supported = Finding(requirement=requirement, passage_id=passage_id, quote=available[passage_id].text)
        proposed = [finding for finding in draft.findings if finding.requirement == requirement]
        accepted = [finding for finding in review.approved_findings if finding.requirement == requirement]
        if proposed != [supported]:
            problems.append(f"The analyst must cite the complete {label} passage once.")
        elif accepted != [supported] or requirement in review.missing_requirements:
            problems.append(f"The reviewer must verify the complete {label} passage once.")
    if review.decision == "revise" and not problems:
        problems.append("The reviewer requested another pass.")
    return problems


def build_workflow(name: str, passages: dict[str, PolicyPassage], max_attempts: int, model, before_model) -> Workflow:
    batches = CASES[name]

    def retrieve(ctx: Context, node_input) -> str:
        attempt = ctx.state.get("attempt", 0) + 1
        ids = batches[min(attempt - 1, len(batches) - 1)]
        ctx.state["attempt"] = attempt
        ctx.state["passage_ids"] = list(ids)
        return json.dumps({
            "question": POLICY_QUESTION,
            "passages": [asdict(passages[id_]) for id_ in ids],
            "feedback": ctx.state.get("problems", []),
        })

    def prepare_review(ctx: Context, node_input: Draft) -> str:
        ctx.state["draft"] = node_input.model_dump()
        return json.dumps({
            "draft": node_input.model_dump(),
            "passages": [asdict(passages[id_]) for id_ in ctx.state["passage_ids"]],
        })

    def gate(ctx: Context, node_input: Review) -> Event:
        available = {id_: passages[id_] for id_ in ctx.state["passage_ids"]}
        draft = Draft.model_validate(ctx.state["draft"])
        problems = review_problems(draft, node_input, available)
        ctx.state["problems"] = problems
        attempt = ctx.state["attempt"]
        payload = {"attempts": attempt, "reasons": problems, "review": node_input.model_dump()}
        if problems:
            route = "retry" if attempt < max_attempts else "blocked"
            return Event(route=route, output=payload)
        payload["evidence"] = {id_: asdict(available[id_]) for id_ in REQUIRED_PASSAGES.values()}
        return Event(route="write_memo", output=payload)

    def write_memo(node_input: dict) -> Outcome:
        """Format the approved passages and the assessment of the simulated proposal."""
        cap = PolicyPassage(**node_input["evidence"]["cap"])
        stop_loss = PolicyPassage(**node_input["evidence"]["stop_loss"])
        cap_pct = float(re.search(r"(\d+(?:\.\d+)?)%", cap.text)[1])
        cap_assessment = "exceeds" if PROPOSED_WEIGHT_PCT > cap_pct else "is within"
        memo = (
            "# Lumenridge Financial Group | Simulated pre-trade memo\n\n"
            f"The proposal is an **{PROPOSED_WEIGHT_PCT}% LUMR position** with a "
            f"stop-loss **{PROPOSED_STOP_LOSS_PCT}% below entry**.\n\n"
            f"- **Position sizing.** The proposed weight {cap_assessment} the cap. "
            f"{cap.text} [{cap.source}]\n"
            f"- **Stop order.** {stop_loss.text} [{stop_loss.source}] "
            "LUMR's classification is unknown, so the rule's applicability is unresolved.\n"
        )
        return Outcome(status="memo", attempts=node_input["attempts"], reasons=[], memo=memo)

    def blocked(node_input: dict) -> Outcome:
        return Outcome(status="blocked", attempts=node_input["attempts"], reasons=node_input["reasons"])

    settings = {
        "model": model,
        "mode": "single_turn",
        "before_model_callback": before_model,
        "generate_content_config": types.GenerateContentConfig(temperature=0),
    }
    analyst = Agent(name="analyst", instruction=ANALYST_INSTRUCTION, output_schema=Draft, **settings)
    reviewer = Agent(name="reviewer", instruction=REVIEWER_INSTRUCTION, output_schema=Review, **settings)
    return Workflow(
        name="review_lab",
        edges=[
            ("START", retrieve, analyst, prepare_review, reviewer, gate),
            (gate, {"retry": retrieve, "write_memo": write_memo, "blocked": blocked}),
        ],
    )


async def run_case(name: str, *, live=False, max_attempts=2, pacer=None) -> LabRun:
    if max_attempts < 1:
        raise ValueError("Use at least one review attempt.")
    if live:
        if name == "false-approval":
            raise ValueError("The false-approval fixture uses a scripted reviewer.")
        pacer = pacer or ModelPacer(5.0)
    passages = risk_passages()
    trace = []

    async def before_model(callback_context, llm_request):
        agent = callback_context.agent_name
        if live:
            await pacer.wait()
            return None
        ids = callback_context.state["passage_ids"]
        available = {id_: passages[id_] for id_ in ids}
        findings = reference_findings(available)
        if agent == "analyst":
            response = Draft(findings=findings)
        elif name == "false-approval":
            response = Review(
                decision="approve", approved_findings=reference_findings(passages), missing_requirements=[]
            )
        else:
            missing = [rule for rule, id_ in REQUIRED_PASSAGES.items() if id_ not in available]
            response = Review(
                decision="revise" if missing else "approve",
                approved_findings=findings,
                missing_requirements=missing,
            )
        return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=response.model_dump_json())]))

    attempts = 0
    outcome = None
    async with AsyncExitStack() as resources:
        model = await resources.enter_async_context(workshop_model(live))
        workflow = build_workflow(name, passages, max_attempts, model, before_model)
        runner = await resources.enter_async_context(InMemoryRunner(node=workflow, app_name="review_lab"))
        session = await runner.session_service.create_session(app_name=runner.app_name, user_id="learner")
        try:
            async for event in runner.run_async(
                user_id=session.user_id, session_id=session.id,
                new_message=types.Content(role="user", parts=[types.Part(text=POLICY_QUESTION)]),
            ):
                if event.output is None or event.node_info is None:
                    continue
                node = event.node_info.path.rsplit("/", 1)[-1].split("@", 1)[0]
                if node == "retrieve":
                    attempts += 1
                    retrieved = json.loads(event.output)["passages"]
                    trace.append(f"Attempt {attempts} retrieved {', '.join(item['id'] for item in retrieved)}")
                elif node == "gate":
                    review = Review.model_validate(event.output["review"])
                    cited = ", ".join(finding.passage_id for finding in review.approved_findings)
                    trace.append(f"Reviewer cited: {cited or '(none)'}")
                    trace.append(f"Reviewer: {review.decision} -> gate: {event.actions.route}")
                    trace.extend(event.output["reasons"])
                elif node in {"write_memo", "blocked"}:
                    outcome = Outcome.model_validate(event.output)
                    trace.append(f"Finished at {node}.")
        except ValidationError:
            return LabRun(
                Outcome(status="blocked", attempts=attempts, reasons=["A workflow response failed schema validation."]),
                tuple(trace),
            )
    if outcome is None:
        raise RuntimeError("The review workflow finished without an outcome.")
    return LabRun(outcome, tuple(trace))


def print_run(name: str, result: LabRun):
    print(f"\n{name} ({result.outcome.attempts} attempt(s))", flush=True)
    for step in result.trace:
        print(f"  {step}")
    if result.outcome.memo:
        print(f"\n{result.outcome.memo}")
    else:
        print("Memo withheld. " + " ".join(result.outcome.reasons), flush=True)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, action="append", help="Run one case. Repeat to select more.")
    parser.add_argument("--max-attempts", type=int, default=2, help="Maximum review attempts per case.")
    parser.add_argument("--live", action="store_true", help="Use Gemini for the analyst and reviewer.")
    args = parser.parse_args()
    names = args.case or [name for name in CASES if not args.live or name != "false-approval"]
    if args.max_attempts < 1:
        parser.error("--max-attempts must be positive")
    if args.live and "false-approval" in names:
        parser.error("false-approval uses a scripted reviewer")
    pacer = ModelPacer(5.0)
    failed = False
    try:
        for name in names:
            result = await run_case(name, live=args.live, max_attempts=args.max_attempts, pacer=pacer)
            print_run(name, result)
            expected = "memo" if name == "approved" or (name == "retry" and args.max_attempts > 1) else "blocked"
            failed |= result.outcome.status != expected
    except errors.APIError as exc:
        raise SystemExit(f"Gemini request failed (HTTP {exc.code}).") from None
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
