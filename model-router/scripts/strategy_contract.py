"""Model Router neutral strategy protocol v1. No provider or execution authority."""
from __future__ import annotations

import json
import math
import re
from typing import Protocol
import uuid

VERSION = 1
CAPABILITY = "decisions.next_step"
MAX_BODY_BYTES = 65536
STAGES = {"plan": "analysis", "analyze": "analysis", "implement": "implementation",
          "document": "implementation", "write_tests": "test_authoring", "run_tests": "test_execution",
          "review": "review", "operate": "operations"}
STRATEGY_CODES = {"missing_endpoint", "invalid_endpoint", "missing_service_token", "invalid_service_token",
                  "request_too_large", "response_too_large", "invalid_json", "http_status",
                  "authentication_failed", "entitlement_denied", "quota_exceeded", "request_conflict",
                  "redirect_rejected", "http_error", "provider_timeout", "transport_error",
                  "invalid_response", "invalid_request", "invalid_usage", "strategy_error"}


class ContractError(ValueError):
    """A stable code only; input data must never appear in an error."""


class StrategyError(RuntimeError):
    """A sanitized transport or service failure."""


class Strategy(Protocol):
    def recommend(self, request: dict) -> dict: ...


def number(value, low=0, high=1):
    try:
        return type(value) in (int, float) and math.isfinite(value) and low <= value <= high
    except (OverflowError, ValueError):
        return False


def parse_usage(value):
    if value is None:
        return None
    fields = {"input_tokens", "output_tokens", "total_tokens"}
    if (not isinstance(value, dict) or set(value) != fields
            or any(type(v) is not int or v < 0 for v in value.values())
            or value["total_tokens"] != value["input_tokens"] + value["output_tokens"]):
        raise ContractError("invalid_usage")
    return dict(value)


def _exact(value, fields, code):
    if not isinstance(value, dict) or set(value) != set(fields.split()):
        raise ContractError(code)


def _bounded(value, code):
    try:
        if len(json.dumps(value, allow_nan=False, ensure_ascii=False).encode("utf-8")) > MAX_BODY_BYTES:
            raise ContractError(code)
    except (TypeError, ValueError, UnicodeError, OverflowError, RecursionError):
        raise ContractError(code) from None


def validate_request(request):
    code = "invalid_request"
    _exact(request, "version request_id capability context candidates", code)
    if type(request["version"]) is not int or request["version"] != VERSION or request["capability"] != CAPABILITY:
        raise ContractError(code)
    try:
        if not isinstance(request["request_id"], str) or str(uuid.UUID(request["request_id"])) != request["request_id"]:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise ContractError(code) from None
    context = request["context"]
    _exact(context, "objective outcomes attempts assessment_requested", code)
    objective = context["objective"]
    if (not isinstance(objective, str) or not objective.strip() or len(objective) > 1000
            or any(ord(c) < 32 or ord(c) == 127 for c in objective)
            or type(context["attempts"]) is not int or context["attempts"] < 0
            or type(context["assessment_requested"]) is not bool):
        raise ContractError(code)
    _exact(context["outcomes"], "accepted failed rejected authorization_blocked", code)
    if any(type(v) is not int or v < 0 for v in context["outcomes"].values()):
        raise ContractError(code)
    candidates = request["candidates"]
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= 100:
        raise ContractError(code)
    seen = set()
    for candidate in candidates:
        _exact(candidate, "id stage task_type complexity mechanism", code)
        key, stage = candidate["id"], candidate["stage"]
        if (not isinstance(key, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_:.-]{0,63}", key) is None
                or key in seen or not isinstance(stage, str) or stage not in STAGES
                or candidate["task_type"] != STAGES[stage]
                or candidate["complexity"] not in ("low", "medium", "high")
                or candidate["mechanism"] not in ("native", "cli")):
            raise ContractError(code)
        seen.add(key)
    _bounded(request, code)
    return request


def validate_response(response, request):
    validate_request(request)
    code = "invalid_response"
    _exact(response, "version request_id capability selected_candidate confidence assessment usage cost", code)
    if (type(response["version"]) is not int
            or any(response[field] != request[field] for field in ("version", "request_id", "capability"))
            or not isinstance(response["selected_candidate"], str)
            or response["selected_candidate"] not in {c["id"] for c in request["candidates"]}
            or response["confidence"] is not None and not number(response["confidence"])
            or response["cost"] is not None):
        raise ContractError(code)
    _exact(response["assessment"], "proceed_probability quality_score quality_confidence", code)
    if any(value is not None and not number(value) for value in response["assessment"].values()):
        raise ContractError(code)
    parse_usage(response["usage"])
    _bounded(response, code)
    return response
