"""Vendor-neutral strategy wire contract tests."""
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "model-router" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import strategy_contract as contract


class StrategyContractTests(unittest.TestCase):
    def request(self):
        return {
            "version": 1, "request_id": "6e6f7d64-68a8-42b8-80fa-423735103014",
            "capability": "decisions.next_step",
            "context": {"objective": "Approved summary", "outcomes": {"accepted": 0, "failed": 0,
                "rejected": 0, "authorization_blocked": 0}, "attempts": 0, "assessment_requested": False},
            "candidates": [{"id": "c0", "stage": "implement", "task_type": "implementation",
                "complexity": "medium", "mechanism": "native"}],
        }

    def response(self, request):
        return {"version": 1, "request_id": request["request_id"], "capability": request["capability"],
                "selected_candidate": "c0", "confidence": 0.9,
                "assessment": {"proceed_probability": None, "quality_score": None,
                               "quality_confidence": None}, "usage": None, "cost": None}

    def test_accepts_exact_neutral_request_and_response(self):
        request = contract.validate_request(self.request())
        self.assertEqual(contract.validate_response(self.response(request), request)["selected_candidate"], "c0")

    def test_rejects_echo_mismatch_unknown_candidate_and_extra_provider_fields(self):
        request = self.request()
        for mutate in (
            lambda value: value.update(request_id="00000000-0000-0000-0000-000000000000"),
            lambda value: value.update(capability="other"),
            lambda value: value.update(selected_candidate="not-in-request"),
            lambda value: value.update(model="untrusted-provider-model"),
            lambda value: value.update(command="run something"),
        ):
            with self.subTest(mutate=mutate):
                invalid = self.response(request)
                mutate(invalid)
                with self.assertRaises(contract.ContractError):
                    contract.validate_response(invalid, request)

    def test_rejects_boolean_nonfinite_and_out_of_range_metrics(self):
        request = self.request()
        for field, value in (("confidence", True), ("confidence", float("nan")),
                             ("confidence", 1.01)):
            invalid = self.response(request)
            invalid[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(contract.ContractError):
                contract.validate_response(invalid, request)
        for key, value in (("proceed_probability", False), ("quality_score", float("inf")),
                           ("quality_confidence", -0.1)):
            invalid = self.response(request)
            invalid["assessment"][key] = value
            with self.subTest(key=key), self.assertRaises(contract.ContractError):
                contract.validate_response(invalid, request)

    def test_request_rejects_private_prompt_fields_and_unbounded_candidates(self):
        invalid = self.request()
        invalid["context"]["instructions"] = "private worker prompt"
        with self.assertRaises(contract.ContractError):
            contract.validate_request(invalid)
        invalid = self.request()
        invalid["candidates"] *= 101
        with self.assertRaises(contract.ContractError):
            contract.validate_request(invalid)

    def test_number_and_usage_reject_boolean_nonfinite_or_inconsistent_values(self):
        for value in (True, float("nan"), float("inf")):
            with self.subTest(value=value):
                self.assertFalse(contract.number(value))
        for usage in ({"input_tokens": True, "output_tokens": 0, "total_tokens": 1},
                      {"input_tokens": 2, "output_tokens": 1, "total_tokens": 4},
                      {"input_tokens": -1, "output_tokens": 0, "total_tokens": -1}):
            with self.subTest(usage=usage), self.assertRaises(contract.ContractError):
                contract.parse_usage(usage)


if __name__ == "__main__":
    unittest.main()
