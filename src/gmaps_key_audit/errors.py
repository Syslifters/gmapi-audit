from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

import httpx

from .http import body_snippet, safe_json
from .models import Status


@dataclass(frozen=True)
class Failure:
    status: Status
    reason: str  # machine-readable reason code
    why: str  # human explanation
    detail: Optional[str]  # raw message from Google
    project: Optional[str]  # GCP project number leaked in the error, if any


# (needles, status, reason, explanation) — first match wins, matched against the full lowercased body.
_RULES: Sequence[Tuple[Tuple[str, ...], Status, str, str]] = (
    (
        ("api key not valid", "api key is invalid", "invalid api key", "api_key_invalid"),
        Status.ERROR,
        "invalid_key",
        "API key is invalid (typo, deleted key or wrong project).",
    ),
    (
        ("api keys with referer restrictions cannot be used",),
        Status.DENIED,
        "referrer_unsupported",
        "Key has HTTP referrer restrictions, which this server-side API does not accept.",
    ),
    (
        ("api_key_http_referrer_blocked", "requests from referer", "referer restriction", "referrer restriction"),
        Status.DENIED,
        "referrer_blocked",
        "Blocked by HTTP referrer restriction. Retry with --referer/--origin set to an allowed site.",
    ),
    (
        ("api_key_ip_address_blocked", "ip address restriction", "ip address blocked"),
        Status.DENIED,
        "ip_blocked",
        "Blocked by IP restriction. Source IPs can't be spoofed; run from an allowed IP.",
    ),
    (
        ("api_key_android_app_blocked", "android client application"),
        Status.DENIED,
        "android_blocked",
        "Blocked by Android app restriction (needs X-Android-Package / X-Android-Cert headers).",
    ),
    (
        ("api_key_ios_app_blocked", "ios client application"),
        Status.DENIED,
        "ios_blocked",
        "Blocked by iOS app restriction (needs X-Ios-Bundle-Identifier header).",
    ),
    (
        ("api_key_service_blocked", "key is not authorized to use this service", "requests to this api", "are blocked"),
        Status.DENIED,
        "api_restricted",
        "API restrictions on the key exclude this API.",
    ),
    (
        (
            "project is not authorized to use this api",
            "has not been used in project",
            "service_disabled",
            "it is disabled",
            "legacy api, which is not enabled",
        ),
        Status.DENIED,
        "api_disabled",
        "API is not enabled in the key's Google Cloud project.",
    ),
    (
        ("billing",),
        Status.DENIED,
        "billing_disabled",
        "API reachable, but billing is not enabled on the project.",
    ),
    (
        ("api keys are not supported", "expected oauth2", "oauth 2"),
        Status.DENIED,
        "oauth_required",
        "This endpoint does not accept API keys (OAuth required).",
    ),
    (
        ("resource_exhausted", "over_query_limit", "quota", "rate limit"),
        Status.ERROR,
        "quota",
        "Quota / rate limit exceeded. The API is likely enabled; retry later.",
    ),
)

_PROJECT_RE = re.compile(r"projects?[ /:=]+(\d{6,})")


def classify_failure(resp: httpx.Response) -> Failure:
    """Best-effort explanation for why a Google API request did not succeed."""
    status = resp.status_code
    data = safe_json(resp)
    detail = _extract_message(data) or body_snippet(resp) or None
    body_l = (resp.text or "")[:20000].lower()

    m = _PROJECT_RE.search(body_l)
    project = m.group(1) if m else None

    for needles, st, reason, why in _RULES:
        if any(n in body_l for n in needles):
            return Failure(st, reason, why, detail, project)

    if status == 403:
        return Failure(Status.DENIED, "forbidden", "Permission denied (403).", detail, project)
    if status == 404:
        return Failure(Status.ERROR, "not_found", "Endpoint not found (404).", detail, project)
    if status == 400:
        return Failure(Status.ERROR, "bad_request", "Bad request (400).", detail, project)
    return Failure(Status.ERROR, "unexpected", f"Unexpected response (HTTP {status}).", detail, project)


def _extract_message(data: object) -> Optional[str]:
    if isinstance(data, list) and data:
        data = data[0]
    if isinstance(data, dict):
        for k in ("error_message", "errorMessage", "message"):
            if isinstance(data.get(k), str):
                return data[k]
        err = data.get("error")
        if isinstance(err, dict) and isinstance(err.get("message"), str):
            return err["message"]
    return None
