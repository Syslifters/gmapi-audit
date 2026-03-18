from __future__ import annotations

from typing import Optional

import httpx

from .http import body_snippet, safe_json


def explain_failure(resp: httpx.Response) -> str:
    """
    Best-effort, user-friendly explanation for why a GMP request failed.
    Works across mixed error shapes (legacy Maps JSON + AIP `error` objects).
    """
    status = resp.status_code
    data = safe_json(resp)

    msg = _extract_message(data) or body_snippet(resp) or f"HTTP {status}"
    msg_l = msg.lower()

    # Most common restriction failures
    if "api_key_http_referrer_blocked" in msg_l or ("referrer" in msg_l and "blocked" in msg_l):
        return (
            "Blocked by HTTP referrer restriction. Provide `--referer` with an allowed value (must match the key’s "
            "restriction pattern exactly), or update key restrictions in Google Cloud Console."
        )

    if "api_key_ip_address_blocked" in msg_l or ("ip" in msg_l and "blocked" in msg_l):
        return (
            "Blocked by IP restriction. This tool can’t spoof your source IP; run it from an allowed IP or change "
            "the key restriction type."
        )

    if "api key not valid" in msg_l or "invalid api key" in msg_l:
        return "API key is invalid (typo / deleted key / wrong project)."

    if "api_key_service_blocked" in msg_l or "not authorized to use this api" in msg_l:
        return "Key is valid, but this API is not enabled/allowed for the key (enable the API and/or adjust key restrictions)."

    if "billing" in msg_l and ("not enabled" in msg_l or "inactive" in msg_l or "account" in msg_l):
        return "Billing is not enabled/active for the project."

    if "quota" in msg_l or "rate limit" in msg_l or "resource_exhausted" in msg_l:
        return "Quota/rate limit exceeded for this API/project."

    if status == 403:
        return "Permission denied (403). Usually: API not enabled, billing missing, or key restriction mismatch."

    if status == 400:
        return "Bad request (400). This can happen if an API requires extra headers (like field masks) or parameters."

    return f"Request failed (HTTP {status}). Message: {msg}"


def _extract_message(data: object) -> Optional[str]:
    if isinstance(data, dict):
        if isinstance(data.get("error_message"), str):
            return data["error_message"]
        if isinstance(data.get("errorMessage"), str):
            return data["errorMessage"]
        err = data.get("error")
        if isinstance(err, dict) and isinstance(err.get("message"), str):
            return err["message"]
        if isinstance(data.get("message"), str):
            return data["message"]
    return None

