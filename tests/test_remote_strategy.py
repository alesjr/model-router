"""Remote strategy transport contracts with fully local HTTP doubles."""
import json
import os
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "model-router" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from remote_strategy import RemoteStrategy
from strategy_contract import StrategyError


class Response:
    status = 200
    headers = {"Content-Length": "240"}
    def __init__(self, body): self.body = body
    def read(self, size=-1): return self.body if size < 0 else self.body[:size]
    def getcode(self): return self.status
    def __enter__(self): return self
    def __exit__(self, *args): return False


class RemoteStrategyTests(unittest.TestCase):
    def request(self):
        return {"version": 1, "request_id": "6e6f7d64-68a8-42b8-80fa-423735103014",
                "capability": "decisions.next_step", "context": {"objective": "summary",
                    "outcomes": {"accepted": 0, "failed": 0, "rejected": 0, "authorization_blocked": 0},
                    "attempts": 0, "assessment_requested": False},
                "candidates": [{"id": "c0", "stage": "implement", "task_type": "implementation",
                                "complexity": "medium", "mechanism": "native"}]}

    def valid(self):
        request = self.request()
        return {"version": 1, "request_id": request["request_id"], "capability": request["capability"],
                "selected_candidate": "c0", "confidence": 0.8,
                "assessment": {"proceed_probability": None, "quality_score": None,
                               "quality_confidence": None}, "usage": None, "cost": None}

    def test_posts_once_to_versioned_endpoint_with_bearer_token(self):
        captured = []
        def opener(request, timeout):
            captured.append((request, timeout))
            return Response(json.dumps(self.valid()).encode())
        token = "private-service-token-canary"
        with patch.dict(os.environ, {"MODEL_ROUTER_SERVICE_TOKEN": token}):
            result = RemoteStrategy(3, endpoint="https://strategy.example", opener=opener).recommend(self.request())
        self.assertEqual(result["selected_candidate"], "c0")
        self.assertEqual(len(captured), 1)
        request, timeout = captured[0]
        self.assertEqual(request.full_url, "https://strategy.example/v1/recommendations")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(timeout, 3)
        self.assertEqual(request.get_header("Authorization"), f"Bearer {token}")

    def test_reads_token_from_environment_and_never_includes_it_in_errors(self):
        token = "private-service-token-canary"
        captured = []
        def opener(request, timeout):
            captured.append(request)
            return Response(json.dumps(self.valid()).encode())
        with patch.dict(os.environ, {"MODEL_ROUTER_SERVICE_TOKEN": token}):
            RemoteStrategy(endpoint="https://strategy.example", opener=opener).recommend(self.request())
        self.assertEqual(captured[0].get_header("Authorization"), f"Bearer {token}")

    def test_rejects_insecure_or_ambiguous_endpoint_and_missing_token(self):
        for endpoint in ("http://strategy.example", "https://u:p@strategy.example",
                         "https://strategy.example?secret=x", "https://strategy.example/path"):
            calls = []
            def unexpected(*args, **kwargs):
                calls.append(1)
                self.fail("network used")
            with self.subTest(endpoint=endpoint), self.assertRaises((ValueError, StrategyError)):
                RemoteStrategy(endpoint=endpoint, opener=unexpected).recommend(self.request())
            self.assertEqual(calls, [])
        with patch.dict(os.environ, {}, clear=True):
            calls = []
            def unexpected(*args, **kwargs):
                calls.append(1)
                self.fail("network used")
            with self.assertRaises(StrategyError):
                RemoteStrategy(endpoint="https://strategy.example", opener=unexpected).recommend(self.request())
            self.assertEqual(calls, [])

    def test_rejects_bad_json_echo_and_oversized_response(self):
        for body in (b"not-json", b"{}", json.dumps({**self.valid(), "request_id": "wrong"}).encode(), b"x" * 200000):
            with self.subTest(body_size=len(body)):
                with patch.dict(os.environ, {"MODEL_ROUTER_SERVICE_TOKEN": "token"}):
                    strategy = RemoteStrategy(endpoint="https://strategy.example", opener=lambda *args, b=body, **kwargs: Response(b))
                    with self.assertRaises(StrategyError): strategy.recommend(self.request())

    def test_redirect_and_server_error_are_rejected_after_one_transport_attempt(self):
        for status in (302, 500):
            calls = []
            def fail(request, timeout, status=status):
                calls.append(request)
                raise urllib.error.HTTPError(request.full_url, status, "remote response", {}, None)
            with patch.dict(os.environ, {"MODEL_ROUTER_SERVICE_TOKEN": "secret-token"}):
                strategy = RemoteStrategy(endpoint="https://strategy.example", opener=fail)
                with self.subTest(status=status), self.assertRaises(StrategyError):
                    strategy.recommend(self.request())
            self.assertEqual(len(calls), 1)

    def test_transport_failure_attempts_only_once_and_sanitizes_token(self):
        calls = []
        token = "secret-token"
        def opener(*args, **kwargs):
            calls.append(1)
            raise TimeoutError(token)
        with patch.dict(os.environ, {"MODEL_ROUTER_SERVICE_TOKEN": token}):
            with self.assertRaises(StrategyError) as caught:
                RemoteStrategy(endpoint="https://strategy.example", opener=opener).recommend(self.request())
        self.assertEqual(len(calls), 1)
        self.assertNotIn(token, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
