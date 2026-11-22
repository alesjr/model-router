"""Optional constrained next-step selection around the deterministic router."""
from __future__ import annotations

import os
from pathlib import Path
import re
import time
import uuid

from strategy_contract import ContractError, StrategyError, STAGES, STRATEGY_CODES, number, validate_request, validate_response
from remote_strategy import RemoteStrategy, service_origin
from workflow_state import State, digest

DEFAULTS = {"enabled": False, "provider": "remote", "timeout_seconds": 8,
            "minimum_confidence": 0.65, "fail_mode": "fallback",
            "max_decisions_per_task": 12, "max_retries_per_stage": 2, "max_transitions": 24}


def load_config(policy):
    if "strategy" in policy and "decisions" in policy:
        raise ValueError("ambiguous_strategy_config")
    legacy = "decisions" in policy
    settings = policy.get("decisions" if legacy else "strategy", {})
    allowed = set(DEFAULTS) | {"endpoint"} | ({"model"} if legacy else set())
    if not isinstance(settings, dict) or set(settings) - allowed:
        raise ValueError("invalid_strategy_config")
    if legacy and "model" in settings and (not isinstance(settings["model"], str) or not settings["model"].strip()):
        raise ValueError("invalid_strategy_config")
    config = {**DEFAULTS, **{k: v for k, v in settings.items() if k != "model"}}
    if (type(config["enabled"]) is not bool or config["provider"] != "remote"
            or config["fail_mode"] != "fallback" or not number(config["minimum_confidence"])):
        raise ValueError("invalid_strategy_config")
    if not number(config["timeout_seconds"], 0, 120) or config["timeout_seconds"] == 0:
        raise ValueError("invalid_strategy_timeout")
    if "endpoint" in config:
        try:
            service_origin(config["endpoint"])
        except StrategyError:
            raise ValueError("invalid_strategy_endpoint") from None
    for field in ("max_decisions_per_task", "max_retries_per_stage", "max_transitions"):
        if type(config[field]) is not int or not 0 <= config[field] <= 10000:
            raise ValueError("invalid_strategy_limit")
    return config


def _id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value) is not None


def validate_plan(plan, policy):
    from router import resolve_task, TASK_TYPES
    if (not isinstance(plan, dict) or set(plan) != {"id", "objective", "steps", "agents"}
            or not _id(plan["id"]) or not isinstance(plan["objective"], str)
            or not plan["objective"].strip() or len(plan["objective"]) > 2000
            or not isinstance(plan["steps"], list) or not plan["steps"] or len(plan["steps"]) > 100
            or not isinstance(plan["agents"], list) or len(plan["agents"]) > 100):
        raise ValueError("invalid_workflow")
    steps, agents = {}, {}
    for step in plan["steps"]:
        if (not isinstance(step, dict) or set(step) != {"id", "stage", "contract", "depends_on"}
                or not _id(step["id"]) or step["id"] in steps
                or not isinstance(step["stage"], str) or step["stage"] not in STAGES
                or not isinstance(step["depends_on"], list)
                or not all(_id(dep) for dep in step["depends_on"])
                or len(set(step["depends_on"])) != len(step["depends_on"])):
            raise ValueError("invalid_step")
        task = resolve_task(step["contract"], policy)
        if task["task_type"] != STAGES[step["stage"]]:
            raise ValueError("stage_contract_mismatch")
        steps[step["id"]] = {**step, "task": task}
    visited, visiting = set(), set()
    def visit(key):
        if key not in steps or key in visiting:
            raise ValueError("invalid_dependencies")
        if key in visited:
            return
        visiting.add(key)
        for dep in steps[key]["depends_on"]:
            visit(dep)
        visiting.remove(key)
        visited.add(key)
    for key in steps:
        visit(key)
    for agent in plan["agents"]:
        required = {"id", "task_types", "mechanism", "available", "model_selection", "effort_selection"}
        optional = {"context_all", "models", "efforts"}
        if (not isinstance(agent, dict) or not required <= set(agent) or set(agent) - required - optional
                or not _id(agent["id"]) or agent["id"] in agents
                or agent["mechanism"] not in ("cli", "native")
                or not isinstance(agent["task_types"], list)
                or not all(isinstance(t, str) and t in TASK_TYPES for t in agent["task_types"])
                or any(type(agent[f]) is not bool for f in ("available", "model_selection", "effort_selection"))
                or type(agent.get("context_all", False)) is not bool):
            raise ValueError("invalid_agent_capability")
        for field in ("models", "efforts"):
            if field in agent and (not isinstance(agent[field], list)
                    or not all(isinstance(v, str) and v for v in agent[field])):
                raise ValueError("invalid_agent_capability")
        agents[agent["id"]] = agent
    return steps, agents


def _state_evidence(data, steps, agents):
    if set(data["outcomes"]) - set(steps) or set(data["attempts"]) - set(steps):
        raise ValueError("invalid_state")
    for sid, outcome in data["outcomes"].items():
        _validate_outcome(outcome, steps[sid])
    for item in (data["pending"], data["retry"]):
        if item is not None and (item.get("step_id") not in steps or item.get("selected_id") not in agents):
            raise ValueError("invalid_state")
    for sid, outcome in data["outcomes"].items():
        if outcome["status"] == "accepted" and any(
                data["outcomes"].get(dep, {}).get("status") != "accepted" for dep in steps[sid]["depends_on"]):
            raise ValueError("invalid_state_dependencies")


def _candidates(steps, agents, data, mechanism):
    candidates = []
    for si, step in enumerate(steps.values()):
        sid = step["id"]
        if data["outcomes"].get(sid, {}).get("status") == "accepted":
            continue
        if any(data["outcomes"].get(dep, {}).get("status") != "accepted" for dep in step["depends_on"]):
            continue
        for ai, agent in enumerate(agents.values()):
            task = step["task"]
            if (not all(agent[f] for f in ("available", "model_selection", "effort_selection"))
                    or task["task_type"] not in agent["task_types"]
                    or mechanism is not None and agent["mechanism"] != mechanism
                    or task["context_mode"] == "all" and (agent["mechanism"] != "native" or not agent.get("context_all"))
                    or "models" in agent and task["model"] not in agent["models"]
                    or "efforts" in agent and task["reasoning_effort"] not in agent["efforts"]):
                continue
            retry = data["retry"]
            if retry and (retry["step_id"] != sid or retry["selected_id"] != agent["id"]):
                continue
            candidates.append((f"s{si}:a{ai}", step, agent))
            if len(candidates) == 100:
                return candidates
    return candidates


def _summary(value):
    # Only the coordinator-approved objective field is eligible for transmission.
    if len(value) > 2000 or any(ord(c) < 32 for c in value):
        raise ValueError("unsafe_summary")
    for name, secret in os.environ.items():
        if re.search(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL|AUTH", name, re.I):
            if secret:
                value = value.replace(secret, "[redacted]")
            value = value.replace(name, "[redacted]")
    value = re.sub(r"(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-)[A-Za-z0-9_-]+", "[redacted]", value)
    value = re.sub(r"(?i)(?:bearer\s+\S+|(?:password|secret|token|api[_-]?key)\s*[:=]\s*\S+)", "[redacted]", value)
    value = re.sub(r"[A-Za-z0-9_-]{24,}\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]+", "[redacted]", value)
    if "-----BEGIN" in value or re.search(r"https?://[^\s/]+:[^\s/]+@", value):
        raise ValueError("unsafe_summary")
    # Paths and URLs are not useful to remote selection and may disclose identities.
    value = re.sub(r"https?://\S+|(?:[A-Za-z]:[\\/]|/|~/)[^\s]+", "[redacted]", value)
    return value[:1000]


def _payload(plan, candidates, data, significant, reservation):
    return validate_request({"version": 1, "request_id": reservation,
        "capability": "decisions.next_step",
        "context": {"objective": _summary(plan["objective"]),
            "outcomes": {status: sum(o["status"] == status for o in data["outcomes"].values())
                         for status in ("accepted", "failed", "rejected", "authorization_blocked")},
            "attempts": data["transitions"], "assessment_requested": significant},
        "candidates": [{"id": key, "stage": step["stage"], "task_type": step["task"]["task_type"],
                        "complexity": step["task"]["complexity"], "mechanism": agent["mechanism"]}
                       for key, step, agent in candidates]})


def _result(status, reason=None):
    return {"status": status, "source": "deterministic", "validated": True,
            "fallback_reason": reason, "selected_id": None, "step_id": None,
            "task": None, "dispatch": None, "reservation": None,
            "decision": {"action": status, "confidence": None, "reason": "",
                         "proceed_probability": None, "quality_score": None, "quality_confidence": None},
            "recommended_id": None, "provider": None, "model_reported": None, "model_verified": False,
            "usage": None, "cost": None, "call_count": 0, "latency_ms": None}


def _selection(candidate):
    from router import _build_prompt
    key, step, agent = candidate
    result = _result("ready")
    task = step["task"]
    result.update(selected_id=agent["id"], step_id=step["id"], task=task,
                  dispatch={"mechanism": agent["mechanism"], "agent_id": agent["id"],
                            "model_selection": True, "effort_selection": True,
                            "worker_prompt": _build_prompt(task),
                            "requested": {"model": task["model"], "reasoning_effort": task["reasoning_effort"]},
                            "verified": {"model": None, "reasoning_effort": None}, "model_verified": False,
                            "fork_turns": "all" if task["context_mode"] == "all" else "none"})
    result["decision"]["action"] = step["stage"]
    return result


def select_next(plan, policy, state_path, *, strategy=None, dry_run=False,
                telemetry_project=None, execution_mechanism=None):
    config = load_config(policy)
    steps, agents = validate_plan(plan, policy)
    if execution_mechanism not in (None, "cli", "native"):
        raise ValueError("invalid_execution_mechanism")
    # Activation is an invocation preference; routing and budget limits stay bound.
    effective_policy = {k: v for k, v in policy.items() if k not in ("strategy", "decisions")}
    effective_policy["strategy"] = {k: v for k, v in config.items() if k != "enabled"}
    state = State(state_path, digest(plan), digest(effective_policy), readonly=dry_run)
    try:
        data = state.data
        _state_evidence(data, steps, agents)
        if data["blocked"]:
            return _result("blocked", data["blocked"])
        if data["pending"]:
            result = dict(data["pending"]["result"])
            result.update(status="pending", reservation=data["pending"]["reservation"])
            return result
        if all(data["outcomes"].get(sid, {}).get("status") == "accepted" for sid in steps):
            return _result("finish")
        reason = None
        if data["transitions"] >= config["max_transitions"]:
            reason = "transition_limit"
        elif data["retry"] and data["attempts"].get(data["retry"]["step_id"], 0) >= 1 + config["max_retries_per_stage"]:
            reason = "retry_limit"
        if reason:
            if not dry_run:
                data["blocked"] = reason
                state.checkpoint()
            return _result("blocked", reason)
        candidates = _candidates(steps, agents, data, execution_mechanism)
        if not candidates:
            return _result("blocked", "no_eligible_agent" if execution_mechanism is None else "no_eligible_" + execution_mechanism + "_agent")
        selected = candidates[0]
        result = _selection(selected)
        retry = data["retry"]
        significant = retry is not None and steps[retry["step_id"]]["task"]["task_type"] != "operations"
        eligible_call = config["enabled"] and (len(candidates) > 1 or significant)
        reason = ("dry_run" if dry_run else "disabled" if not config["enabled"] else
                  "decision_limit" if data["calls"] >= config["max_decisions_per_task"] else
                  "unique_candidate" if not eligible_call else None)
        reservation = str(uuid.uuid4())
        payload = None
        if reason is None:
            try:
                payload = _payload(plan, candidates, data, significant, reservation)
            except ValueError:
                reason = "unsafe_payload"
        result["fallback_reason"] = reason
        if dry_run:
            return result
        result["reservation"] = reservation
        data["transitions"] += 1
        data["attempts"][selected[1]["id"]] = data["attempts"].get(selected[1]["id"], 0) + 1
        data["pending"] = {"reservation": reservation, "step_id": selected[1]["id"],
                           "selected_id": selected[2]["id"], "phase": "selecting" if payload else "ready", "result": result}
        if payload:
            data["calls"] += 1
        result["call_count"] = data["calls"]
        state.checkpoint()  # The reservation and HTTP budget survive a crash or timeout.
        if payload:
            start = time.monotonic()
            result["provider"] = "remote"
            try:
                client = strategy if strategy is not None else RemoteStrategy(
                    config["timeout_seconds"], endpoint=config.get("endpoint"))
                recommendation = validate_response(client.recommend(payload), payload)
                result["usage"] = recommendation["usage"]
                selected_key = recommendation["selected_candidate"]
                result["recommended_id"] = next(c[2]["id"] for c in candidates if c[0] == selected_key)
                result["decision"].update(recommendation["assessment"])
                confidence = recommendation["confidence"]
                if confidence is not None and confidence < config["minimum_confidence"]:
                    raise ContractError("low_confidence")
                proceed = recommendation["assessment"]["proceed_probability"]
                if proceed is not None and proceed < 0.5:
                    raise ContractError("continuation_not_recommended")
                selected = next(c for c in candidates if c[0] == selected_key)
                result.update({k: v for k, v in _selection(selected).items()
                               if k in ("selected_id", "step_id", "task", "dispatch")})
                result["decision"].update(action=selected[1]["stage"], confidence=confidence)
                result.update(source="remote", fallback_reason=None)
            except (ContractError, StrategyError) as exc:
                allowed = STRATEGY_CODES | {"low_confidence", "continuation_not_recommended"}
                result["fallback_reason"] = str(exc) if str(exc) in allowed else "strategy_error"
            except Exception:
                result["fallback_reason"] = "strategy_error"
            result["latency_ms"] = round((time.monotonic() - start) * 1000, 3)
            state.resume()
            data = state.data
            if not data["pending"] or data["pending"]["reservation"] != reservation:
                return _result("blocked", "reservation_changed")
            old_sid = data["pending"]["step_id"]
            if old_sid != result["step_id"]:
                data["attempts"][old_sid] -= 1
                if data["attempts"][old_sid] == 0:
                    del data["attempts"][old_sid]
                data["attempts"][result["step_id"]] = data["attempts"].get(result["step_id"], 0) + 1
            data["pending"].update(step_id=result["step_id"], selected_id=result["selected_id"], phase="ready", result=result)
            state.checkpoint()
        _telemetry(telemetry_project, plan, steps, data, result)
        return result
    finally:
        state.close()


def _validate_outcome(outcome, step):
    fields = {"step_id", "reservation", "status", "criteria_met", "evidence", "tests_passed"}
    if (not isinstance(outcome, dict) or set(outcome) != fields
            or outcome["step_id"] != step["id"] or not isinstance(outcome["reservation"], str)
            or outcome["status"] not in ("accepted", "failed", "rejected", "authorization_blocked")
            or outcome["evidence"] is not True
            or not isinstance(outcome["criteria_met"], list)
            or len(outcome["criteria_met"]) != len(step["contract"]["acceptance_criteria"])
            or any(type(v) is not bool for v in outcome["criteria_met"])
            or outcome["tests_passed"] is not None and type(outcome["tests_passed"]) is not bool):
        raise ValueError("invalid_outcome_evidence")
    if outcome["status"] == "accepted" and (not all(outcome["criteria_met"])
            or step["contract"]["task_type"] == "test_execution" and outcome["tests_passed"] is not True):
        raise ValueError("acceptance_requires_verified_criteria")


def record_outcome(plan, state_path, outcome):
    # Plan was resolved when reserved; fingerprint prevents contract substitution.
    if not isinstance(plan, dict) or not isinstance(plan.get("steps"), list):
        raise ValueError("invalid_workflow")
    if not Path(state_path).exists():
        raise ValueError("missing_state")
    state = State(state_path, digest(plan))
    try:
        pending = state.data["pending"]
        if (not isinstance(outcome, dict) or pending is None
                or outcome.get("reservation") != pending["reservation"]
                or outcome.get("step_id") != pending["step_id"]):
            raise ValueError("stale_reservation")
        step = next(s for s in plan["steps"] if s["id"] == pending["step_id"])
        _validate_outcome(outcome, step)
        if pending["phase"] == "selecting" and outcome["status"] == "accepted":
            raise ValueError("selection_not_dispatched")
        state.data["outcomes"][step["id"]] = outcome
        state.data["pending"] = None
        state.data["retry"] = None if outcome["status"] == "accepted" else {
            "step_id": step["id"], "selected_id": pending["selected_id"]}
        if outcome["status"] == "authorization_blocked":
            state.data["blocked"] = "authorization_blocked"
        state.checkpoint()
        return {"status": outcome["status"], "step_id": step["id"], "reservation": outcome["reservation"]}
    finally:
        state.close()


def _telemetry(project, plan, steps, data, result):
    if project is None:
        return
    try:
        from telemetry_settings import get_settings
        if not get_settings(Path(project))["enabled"]:
            return
        from telemetry_core import Telemetry
        from telemetry_records import stamp
        collector = Telemetry(Path(project))
        try:
            previous = data["retry"]
            collector.record_decision({"decision_id": result["reservation"], "timestamp": stamp(),
                "task_id": plan["id"], "previous_stage": steps[previous["step_id"]]["stage"] if previous else None,
                "next_stage": steps[result["step_id"]]["stage"], "recommended_agent": result["recommended_id"],
                "selected_agent": result["selected_id"], "recommendation_accepted": result["source"] == "remote",
                "fallback_reason": result["fallback_reason"], "provider": result["provider"],
                "latency_ms": result["latency_ms"], "call_count": result["call_count"],
                "usage": result["usage"], "cost": None, "model_reported": result["model_reported"]})
        finally:
            collector.close()
    except Exception:
        result["telemetry_warning"] = "decision_telemetry_unavailable"
