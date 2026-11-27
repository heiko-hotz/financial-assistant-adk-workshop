"""Exercise the ADK routing and failure fixtures without calling Gemini."""

import unittest

from module_03.routing_lab import Answer, CASES, answer_issues, benchmark


class RoutingLabTest(unittest.IsolatedAsyncioTestCase):
    async def test_both_designs_execute_the_expected_routes(self):
        results = [result async for result in benchmark()]
        self.assertEqual(len(results), 2 * len(CASES))
        for result in results:
            with self.subTest(case=result.case, design=result.architecture):
                self.assertTrue(result.route_ok, result.trace)
                self.assertEqual(result.issues, (), result.answer)
        mixed = {row.architecture: row.model_turns for row in results if row.case == "mixed"}
        self.assertEqual(mixed, {"single": 3, "manager": 7})

    async def test_quote_timeout_still_returns_policy(self):
        async for result in benchmark(("quote-timeout",)):
            with self.subTest(design=result.architecture):
                answer = Answer.model_validate_json(result.answer)
                self.assertEqual(answer.quote.status, "timeout")
                self.assertIsNone(answer.quote.price)
                self.assertEqual(answer.policy.cap_citation, "cap")
                self.assertTrue(any(
                    step.startswith("lookup_quote ->") and '"timeout"' in step
                    for step in result.trace
                ))

    def test_correct_numbers_with_wrong_citation_do_not_pass(self):
        expected = CASES["mixed"].expected
        answer = expected.model_copy(deep=True)
        answer.policy.cap_citation = "order_volume"
        self.assertEqual(answer_issues(answer.model_dump_json(), expected), ("policy",))
