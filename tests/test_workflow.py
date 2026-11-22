"""Generic workflow orchestration contracts, independent of any premium provider."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "model-router" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import workflow
import router
from remote_strategy import RemoteStrategy

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "workflow.json"


class FakeStrategy:
    def __init__(self, selected=None, stage=None):
        self.selected = selected
        self.stage = stage
        self.requests = []

    def recommend(self, request):
        self.requests.append(request)
        return {
            "version": 1,
            "request_id": request["request_id"],
            "capability": request["capability"],
            "selected_candidate": self.selected or next(
                (item["id"] for item in reversed(request["candidates"]) if item["stage"] == self.stage),
                request["candidates"][-1]["id"]),
            "confidence": 0.91,
            "assessment": {"proceed_probability": None, "quality_score": None,
                           "quality_confidence": None},
            "usage": None,
            "cost": None,
        }


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self._service_environment = patch.dict(os.environ, {
            "MODEL_ROUTER_SERVICE_URL": "",
            "MODEL_ROUTER_SERVICE_TOKEN": "",
        })
        self._service_environment.start()
        self.addCleanup(self._service_environment.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.policy = {
            "cost_order": ["gpt-6-luna", "gpt-6.1-sol", "gpt-6-astra"],
            "complexity_profiles": {"low": "economy", "medium": "standard", "high": "strong"},
            "profiles": {
                "economy": {"model": "gpt-6-luna", "reasoning_effort": "low", "allowed_efforts": ["low", "medium", "high"]},
                "standard": {"model": "gpt-6.1-sol", "reasoning_effort": "medium", "allowed_efforts": ["low", "medium", "high"]},
                "strong": {"model": "gpt-6-astra", "reasoning_effort": "high", "allowed_efforts": ["low", "medium", "high"]},
            },
            "strategy": {"enabled": True, "provider": "remote", "timeout_seconds": 8,
                         "minimum_confidence": 0.65, "fail_mode": "fallback",
                         "max_decisions_per_task": 12, "max_retries_per_stage": 2,
                         "max_transitions": 24},
        }

    def select(self, strategy=None, plan=None, policy=None, dry_run=False, state_name="state.json"):
        return workflow.select_next(plan or self.plan, policy or self.policy,
                                    self.root / state_name, strategy=strategy,
                                    dry_run=dry_run)

    def test_disabled_and_single_candidate_modes_never_call_strategy(self):
        spy = FakeStrategy()
        disabled = json.loads(json.dumps(self.policy))
        disabled["strategy"]["enabled"] = False
        result = self.select(spy, policy=disabled, state_name="disabled.json")
        self.assertEqual(result["source"], "deterministic")
        self.assertEqual(spy.requests, [])
        one = json.loads(json.dumps(self.plan))
        one["agents"] = one["agents"][:1]
        result = self.select(spy, plan=one, state_name="single.json")
        self.assertEqual(result["source"], "deterministic")
        self.assertEqual(spy.requests, [])

    def test_strategy_selects_only_eligible_catalogued_agent_and_free_route_stays_authoritative(self):
        result = self.select(FakeStrategy())
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["selected_id"], "worker-native")
        self.assertEqual(result["task"]["model"], "gpt-6.1-sol")
        self.assertFalse(result["dispatch"]["model_verified"])

        plan = json.loads(json.dumps(self.plan))
        plan["agents"] = [dict(agent, model_selection=False) if agent["id"] == "worker-native" else agent
                           for agent in plan["agents"]]
        blocked_selection = self.select(FakeStrategy("unknown"), plan=plan, state_name="ineligible.json")
        self.assertNotEqual(blocked_selection["selected_id"], "worker-native")


    def test_strategy_request_contains_only_approved_summary_and_never_contract_prompt(self):
        plan = json.loads(json.dumps(self.plan))
        plan["steps"][0]["contract"]["instructions"] = "PRIVATE_PROMPT_CANARY"
        plan["steps"][0]["contract"]["acceptance_criteria"] = ["PRIVATE_CRITERIA_CANARY"]
        plan["objective"] = "Approved summary"
        strategy = FakeStrategy()
        self.select(strategy, plan=plan)
        serialized = json.dumps(strategy.requests[0])
        self.assertIn("Approved summary", serialized)
        self.assertNotIn("PRIVATE_PROMPT_CANARY", serialized)
        self.assertNotIn("PRIVATE_CRITERIA_CANARY", serialized)
        self.assertNotIn("instructions", serialized)

    def test_missing_strategy_and_remote_failure_use_deterministic_fallback(self):
        result = self.select(state_name="missing-strategy.json")
        self.assertEqual(result["source"], "deterministic")
        class Broken:
            def recommend(self, request):
                raise RuntimeError("private endpoint credential must not leak")
        result = self.select(Broken(), state_name="broken-strategy.json")
        self.assertEqual(result["source"], "deterministic")
        self.assertNotIn("credential", json.dumps(result).lower())

    def test_remote_http_error_falls_back_without_exposing_service_token(self):
        token = "service-token-canary"
        def server_error(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 500, "upstream detail", {}, None)
        strategy = RemoteStrategy(endpoint="https://strategy.example", opener=server_error)
        with patch.dict(os.environ, {"MODEL_ROUTER_SERVICE_TOKEN": token}):
            result = self.select(strategy, state_name="http-error.json")
        self.assertEqual(result["source"], "deterministic")
        self.assertNotIn(token, json.dumps(result))

    def test_test_authoring_execution_and_operations_always_resolve_economy_low(self):
        for task_type, stage in (("test_authoring", "write_tests"),
                                 ("test_execution", "run_tests"), ("operations", "operate")):
            with self.subTest(task_type=task_type):
                plan = json.loads(json.dumps(self.plan))
                plan["steps"][0]["stage"] = stage
                plan["steps"][0]["contract"].update(task_type=task_type, complexity="high")
                result = workflow.select_next(plan, self.policy, self.root / f"{task_type}.json")
                self.assertEqual(result["task"]["model"], "gpt-6-luna")
                self.assertEqual(result["task"]["reasoning_effort"], "low")

    def test_pending_reservation_is_not_redispatched(self):
        spy = FakeStrategy()
        first = self.select(spy)
        second = self.select(spy)
        self.assertEqual(first["status"], "ready")
        self.assertEqual(second["status"], "pending")
        self.assertEqual(len(spy.requests), 1)
        self.assertEqual(first["reservation"], second["reservation"])

    def test_outcomes_require_evidence_and_test_execution_acknowledgement(self):
        ready = self.select()
        reservation = ready["reservation"]
        for evidence, criteria in ((False, [True]), (True, [False])):
            with self.subTest(evidence=evidence, criteria=criteria), self.assertRaises(ValueError):
                workflow.record_outcome(self.plan, self.root / "state.json", {
                    "step_id": "implementation", "reservation": reservation, "status": "accepted",
                    "criteria_met": criteria, "evidence": evidence, "tests_passed": None})
        test_plan = json.loads(json.dumps(self.plan))
        test_plan["steps"][0]["stage"] = "run_tests"
        test_plan["steps"][0]["contract"]["task_type"] = "test_execution"
        test_ready = workflow.select_next(test_plan, self.policy, self.root / "test-state.json")
        with self.assertRaises(ValueError):
            workflow.record_outcome(test_plan, self.root / "test-state.json", {
                "step_id": "implementation", "reservation": test_ready["reservation"],
                "status": "accepted", "criteria_met": [True], "evidence": True, "tests_passed": False})

    def test_finish_requires_accepted_evidenced_outcome(self):
        ready = self.select()
        workflow.record_outcome(self.plan, self.root / "state.json", {
            "step_id": "implementation", "reservation": ready["reservation"], "status": "accepted",
            "criteria_met": [True], "evidence": True, "tests_passed": None})
        self.assertEqual(self.select().get("status"), "finish")

    def test_failure_retries_same_stage_and_caps_attempts_and_transitions(self):
        ready = self.select()
        workflow.record_outcome(self.plan, self.root / "state.json", {
            "step_id": "implementation", "reservation": ready["reservation"], "status": "failed",
            "criteria_met": [False], "evidence": True, "tests_passed": None})
        retry = self.select()
        self.assertEqual(retry["status"], "ready")
        self.assertEqual(retry["selected_id"], ready["selected_id"])

        limited = json.loads(json.dumps(self.policy))
        limited["strategy"]["max_transitions"] = 0
        result = workflow.select_next(self.plan, limited, self.root / "limited.json")
        self.assertEqual(result["status"], "blocked")


    def test_project_authorization_block_stays_blocked_without_strategy_fallback(self):
        ready = self.select()
        workflow.record_outcome(self.plan, self.root / "state.json", {
            "step_id": "implementation", "reservation": ready["reservation"],
            "status": "authorization_blocked", "criteria_met": [False],
            "evidence": True, "tests_passed": None})
        strategy = FakeStrategy()
        result = self.select(strategy)
        self.assertEqual(result["status"], "blocked")
        second = self.select(strategy)
        self.assertEqual(second["status"], "blocked")
        self.assertEqual(strategy.requests, [])

    def test_retry_budget_falls_back_without_extra_remote_recommendation(self):
        policy = json.loads(json.dumps(self.policy))
        policy["strategy"]["max_decisions_per_task"] = 1
        strategy = FakeStrategy()
        ready = self.select(strategy, policy=policy)
        workflow.record_outcome(self.plan, self.root / "state.json", {
            "step_id": "implementation", "reservation": ready["reservation"], "status": "failed",
            "criteria_met": [False], "evidence": True, "tests_passed": None})
        self.select(strategy, policy=policy)
        self.assertEqual(len(strategy.requests), 1)


    def test_retry_cap_blocks_after_exhaustion_and_survives_reopen(self):
        policy = json.loads(json.dumps(self.policy))
        policy["strategy"]["max_retries_per_stage"] = 1
        current = self.select(policy=policy)
        workflow.record_outcome(self.plan, self.root / "state.json", {
            "step_id": "implementation", "reservation": current["reservation"], "status": "failed",
            "criteria_met": [False], "evidence": True, "tests_passed": None})
        retry = self.select(policy=policy)
        self.assertEqual(retry["status"], "ready")
        workflow.record_outcome(self.plan, self.root / "state.json", {
            "step_id": "implementation", "reservation": retry["reservation"], "status": "failed",
            "criteria_met": [False], "evidence": True, "tests_passed": None})
        restarted = self.select(policy=policy)
        self.assertEqual(restarted["status"], "blocked")

    def test_invalid_dag_contract_swap_stale_reservation_and_authorization_block(self):
        bad = json.loads(json.dumps(self.plan))
        bad["steps"].append({"id": "second", "stage": "review",
                             "contract": dict(bad["steps"][0]["contract"], task_type="review"),
                             "depends_on": ["ghost"]})
        with self.assertRaises(ValueError):
            self.select(plan=bad)
        cycle = json.loads(json.dumps(self.plan))
        cycle["steps"].append({"id": "second", "stage": "review",
                               "contract": dict(cycle["steps"][0]["contract"], task_type="review"),
                               "depends_on": ["implementation"]})
        cycle["steps"][0]["depends_on"] = ["second"]
        with self.assertRaises(ValueError):
            self.select(plan=cycle)
        self.select()
        changed = json.loads(json.dumps(self.plan))
        changed["objective"] = "different"
        with self.assertRaises(ValueError):
            self.select(plan=changed)
        with self.assertRaises(ValueError):
            workflow.record_outcome(self.plan, self.root / "state.json", {
                "step_id": "implementation", "reservation": "unknown", "status": "accepted",
                "criteria_met": [True], "evidence": True, "tests_passed": None})

    def test_dry_run_is_pure_and_does_not_call_strategy(self):
        spy = FakeStrategy()
        state = self.root / "dry-state.json"
        result = workflow.select_next(self.plan, self.policy, state, strategy=spy, dry_run=True)
        self.assertFalse(state.exists())
        self.assertEqual(spy.requests, [])
        self.assertIn("status", result)

    def test_workflow_cli_run_executes_once_then_pending_and_dry_run_never_executes(self):
        plan_path = self.root / "workflow.json"
        plan_path.write_text(json.dumps(self.plan), encoding="utf-8")
        state = self.root / "cli-state.json"
        args = ["run", "--workflow", str(plan_path), "--state", str(state), "--cwd", str(self.root)]
        stdout = io.StringIO()
        completed = subprocess.CompletedProcess([], 0, "done", "")
        with patch("router.subprocess.run", return_value=completed) as run, contextlib.redirect_stdout(stdout):
            code = router.main(args)
        self.assertEqual(code, 0)
        run.assert_called_once()
        self.assertEqual(json.loads(stdout.getvalue())["status"], "pending")

        stdout = io.StringIO()
        with patch("router.subprocess.run", return_value=completed) as run, contextlib.redirect_stdout(stdout):
            code = router.main(args)
        self.assertEqual(code, 0)
        run.assert_not_called()
        self.assertEqual(json.loads(stdout.getvalue())["status"], "pending")

        dry_state = self.root / "dry-cli-state.json"
        dry_args = ["run", "--workflow", str(plan_path), "--state", str(dry_state),
                    "--cwd", str(self.root), "--dry-run"]
        with patch("router.subprocess.run") as run, contextlib.redirect_stdout(io.StringIO()):
            code = router.main(dry_args)
        self.assertEqual(code, 0)
        run.assert_not_called()

    def test_legacy_task_route_and_run_argument_forms_remain_compatible(self):
        task_path = self.root / "task.json"
        task_path.write_text(json.dumps({"id": "existing", "task_type": "implementation",
            "complexity": "medium", "instructions": "Implement",
            "acceptance_criteria": ["Works"]}), encoding="utf-8")
        policy_path = self.root / "policy.toml"
        policy_path.write_text(
            'cost_order = ["gpt-6-luna", "gpt-6.1-sol", "gpt-6-astra"]\n'
            '[complexity_profiles]\nlow="economy"\nmedium="standard"\nhigh="strong"\n'
            '[profiles.economy]\nmodel="gpt-6-luna"\nreasoning_effort="low"\n'
            'allowed_efforts=["low","medium","high"]\n'
            '[profiles.standard]\nmodel="gpt-6.1-sol"\nreasoning_effort="medium"\n'
            'allowed_efforts=["low","medium","high"]\n'
            '[profiles.strong]\nmodel="gpt-6-astra"\nreasoning_effort="high"\n'
            'allowed_efforts=["low","medium","high"]\n', encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            route_code = router.main(["route", "--task", str(task_path), "--policy", str(policy_path)])
        self.assertEqual(route_code, 0)
        with patch("router.subprocess.run", return_value=subprocess.CompletedProcess([], 0, "ok", "")) as run, \
             contextlib.redirect_stdout(io.StringIO()):
            run_code = router.main(["run", "--task", str(task_path), "--policy", str(policy_path),
                                    "--cwd", str(self.root), "--dry-run"])
        self.assertEqual(run_code, 0)
        run.assert_not_called()

    def test_ready_dag_steps_allow_agent_selection_and_interleave_dependencies(self):
        plan = json.loads(json.dumps(self.plan))
        second = json.loads(json.dumps(plan["steps"][0]))
        second.update(id="second", stage="review", depends_on=[])
        second["contract"].update(id="review-contract", task_type="review", complexity="low")
        plan["steps"].append(second)
        strategy = FakeStrategy(stage="review")
        first = self.select(strategy, plan=plan)
        self.assertEqual(first["step_id"], "second")
        self.assertEqual(first["selected_id"], "worker-native")
        candidate_ids = [candidate["id"] for candidate in strategy.requests[0]["candidates"]]
        self.assertTrue(candidate_ids)
        self.assertTrue(all(candidate_id != "worker-native" for candidate_id in candidate_ids))
        pending = self.select(strategy, plan=plan)
        self.assertEqual(pending["status"], "pending")
        self.assertEqual(len(strategy.requests), 1)


if __name__ == "__main__":
    unittest.main()
