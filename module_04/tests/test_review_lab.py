"""Verify that a structured approval cannot bypass the evidence gate."""

import unittest

from module_03.policy_evidence import risk_passages
from module_04.review_lab import Draft, Review, reference_findings, review_problems, run_case


class ReviewLabTest(unittest.IsolatedAsyncioTestCase):
    async def test_verified_passages_reach_the_writer(self):
        result = await run_case("approved")
        self.assertEqual(result.outcome.status, "memo")
        self.assertEqual(result.outcome.attempts, 1)
        self.assertIn("Finished at write_memo.", result.trace)
        excerpts = risk_passages()
        for key in ("cap", "stop_loss"):
            self.assertIn(excerpts[key].text, result.outcome.memo)
            self.assertIn(excerpts[key].source, result.outcome.memo)
        self.assertNotIn(excerpts["order_volume"].source, result.outcome.memo)
        self.assertIn("classification is unknown", result.outcome.memo)

    async def test_retry_fetches_the_missing_rule_within_budget(self):
        recovered = await run_case("retry")
        self.assertEqual(recovered.outcome.status, "memo")
        self.assertEqual(recovered.outcome.attempts, 2)
        self.assertIn("Reviewer: revise -> gate: retry", recovered.trace)

        exhausted = await run_case("retry", max_attempts=1)
        self.assertEqual(exhausted.outcome.status, "blocked")
        self.assertEqual(exhausted.outcome.attempts, 1)
        self.assertIsNone(exhausted.outcome.memo)
        self.assertNotIn("Finished at write_memo.", exhausted.trace)

    async def test_out_of_budget_or_false_approval_cannot_produce_a_memo(self):
        results = {}
        for name in ("missing-evidence", "false-approval"):
            with self.subTest(case=name):
                result = await run_case(name)
                results[name] = result
                self.assertEqual(result.outcome.status, "blocked")
                self.assertEqual(result.outcome.attempts, 2)
                self.assertIsNone(result.outcome.memo)
                self.assertIn("Finished at blocked.", result.trace)
                self.assertNotIn("Finished at write_memo.", result.trace)
                self.assertTrue(any("stop-loss" in reason for reason in result.outcome.reasons))
        self.assertIn("Reviewer: approve -> gate: blocked", results["false-approval"].trace)

    def test_correct_source_id_with_a_truncated_quote_is_rejected(self):
        passages = risk_passages()
        findings = reference_findings(passages)
        incomplete = findings[1].model_copy(update={"quote": "15% below the entry price."})
        draft = Draft(findings=findings)
        review = Review(decision="approve", approved_findings=[findings[0], incomplete], missing_requirements=[])
        self.assertEqual(
            review_problems(draft, review, passages),
            ["The reviewer must verify the complete speculative-tech stop-loss rule passage once."],
        )

    def test_the_order_volume_limit_cannot_support_the_position_cap(self):
        passages = risk_passages()
        findings = reference_findings(passages)
        decoy = findings[0].model_copy(update={
            "passage_id": "order_volume", "quote": passages["order_volume"].text,
        })
        draft = Draft(findings=[decoy, findings[1]])
        review = Review(decision="approve", approved_findings=draft.findings, missing_requirements=[])
        self.assertEqual(
            review_problems(draft, review, passages),
            ["The analyst must cite the complete single-stock cap passage once."],
        )
