"""Fixed retrieval results from Module 2 for the routing and review labs."""

from dataclasses import dataclass

from module_02.rag_lab import load_corpus, load_questions


PROPOSED_WEIGHT_PCT = 8
PROPOSED_STOP_LOSS_PCT = 20
POLICY_QUESTION = (
    f"For a proposed {PROPOSED_WEIGHT_PCT}% LUMR position with a stop-loss "
    f"{PROPOSED_STOP_LOSS_PCT}% below entry, state the single-stock cap and whether "
    "the proposed weight exceeds it. State the required stop-loss percentage for "
    "speculative technology positions as a separate finding. Cite both passage IDs. "
    "Can we tell whether the stop-loss rule applies if LUMR's classification is unknown?"
)


@dataclass(frozen=True)
class PolicyPassage:
    id: str
    source: str
    text: str


def risk_passages() -> dict[str, PolicyPassage]:
    """Keep the Module 2 answer-key passages and their original source lines."""
    corpus = load_corpus()
    evidence = {question.id: question.evidence for question in load_questions(corpus)}
    excerpts = {
        "cap": evidence["stock-cap"][0],
        "stop_loss": evidence["risk-limits"][1],
        "order_volume": evidence["order-volume"][0],
    }
    return {
        key: PolicyPassage(key, f"module_02/corpus/{excerpt.label(corpus)}", excerpt.text)
        for key, excerpt in excerpts.items()
    }
