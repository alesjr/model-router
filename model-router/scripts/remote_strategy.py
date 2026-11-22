"""Bounded single-attempt transport to an explicitly configured strategy service."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

from strategy_contract import (ContractError, StrategyError, MAX_BODY_BYTES, number,
                               validate_request, validate_response)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise StrategyError("redirect_rejected")


def service_origin(value):
    if not isinstance(value, str) or not value or any(ord(c) <= 32 or ord(c) >= 127 for c in value):
        raise StrategyError("invalid_endpoint")
    try:
        parsed = urllib.parse.urlsplit(value)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or parsed.path not in ("", "/")
                or parsed.query or parsed.fragment or "?" in value or "#" in value
                or "\\" in value or parsed.port == 0):
            raise ValueError()
    except ValueError:
        raise StrategyError("invalid_endpoint") from None
    return "https://" + parsed.netloc


class RemoteStrategy:
    def __init__(self, timeout_seconds=8, *, endpoint=None, opener=None):
        if not number(timeout_seconds, 0, 120) or timeout_seconds == 0:
            raise ValueError("invalid_timeout")
        self.timeout_seconds = timeout_seconds
        self.endpoint = endpoint
        self._open = opener or urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect()).open

    def recommend(self, request):
        try:
            validate_request(request)
        except ContractError:
            raise StrategyError("invalid_request") from None
        endpoint = self.endpoint if self.endpoint is not None else os.environ.get("MODEL_ROUTER_SERVICE_URL")
        if not endpoint:
            raise StrategyError("missing_endpoint")
        origin = service_origin(endpoint)
        token = os.environ.get("MODEL_ROUTER_SERVICE_TOKEN", "")
        if not token:
            raise StrategyError("missing_service_token")
        if len(token) > 4096 or any(ord(c) <= 32 or ord(c) >= 127 for c in token):
            raise StrategyError("invalid_service_token")
        try:
            body = json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8")
            http_request = urllib.request.Request(origin + "/v1/recommendations", data=body,
                method="POST", headers={"Authorization": "Bearer " + token,
                                        "Content-Type": "application/json", "Accept": "application/json"})
            with self._open(http_request, timeout=self.timeout_seconds) as response:
                if response.status != 200:
                    raise StrategyError("redirect_rejected" if 300 <= response.status < 400 else "http_status")
                data = response.read(MAX_BODY_BYTES + 1)
            if len(data) > MAX_BODY_BYTES:
                raise StrategyError("response_too_large")
            result = json.loads(data.decode("utf-8"))
            return validate_response(result, request)
        except StrategyError:
            raise
        except ContractError:
            raise StrategyError("invalid_response") from None
        except urllib.error.HTTPError as exc:
            code = {401: "authentication_failed", 403: "entitlement_denied", 409: "request_conflict",
                    429: "quota_exceeded", 504: "provider_timeout"}.get(exc.code, "http_error")
            if 300 <= exc.code < 400:
                code = "redirect_rejected"
            raise StrategyError(code) from None
        except TimeoutError:
            raise StrategyError("provider_timeout") from None
        except (UnicodeError, ValueError, TypeError):
            raise StrategyError("invalid_json") from None
        except Exception:
            raise StrategyError("transport_error") from None
