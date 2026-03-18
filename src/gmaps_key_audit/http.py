from __future__ import annotations

import json
from typing import Any, Dict, Optional

import httpx


def build_common_headers(
    *,
    referer: Optional[str],
    origin: Optional[str],
    api_key_header: Optional[str] = None,
) -> Dict[str, str]:
    headers: Dict[str, str] = {
        "User-Agent": "gmapi-audit/0.1 (+local)",
        "Accept": "application/json",
    }
    if referer:
        headers["Referer"] = referer
    if origin:
        headers["Origin"] = origin
    if api_key_header:
        headers["X-Goog-Api-Key"] = api_key_header
    return headers


def safe_json(resp: httpx.Response) -> Optional[Any]:
    try:
        return resp.json()
    except Exception:
        return None


def body_snippet(resp: httpx.Response, limit: int = 400) -> str:
    try:
        text = resp.text
    except Exception:
        return ""
    text = (text or "").strip()
    if len(text) > limit:
        return text[:limit] + "…"
    return text


def curl_command(
    *,
    method: str,
    url: str,
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Dict[str, Any]] = None,
) -> str:
    parts = ["curl", "-i", "-sS", "-X", method.upper()]
    for k, v in (headers or {}).items():
        parts += ["-H", f"{k}: {v}"]
    if json_body is not None:
        # Avoid duplicating Content-Type if caller already set it.
        has_ct = False
        for k in (headers or {}).keys():
            if k.lower() == "content-type":
                has_ct = True
                break
        if not has_ct:
            parts += ["-H", "Content-Type: application/json"]
        parts += ["--data", json.dumps(json_body, separators=(",", ":"))]
    parts += [url]
    return " ".join(_sh_quote(p) for p in parts)


def _sh_quote(s: str) -> str:
    if s == "":
        return "''"
    safe = True
    for c in s:
        if not (c.isalnum() or c in "._-/:?&=,@" or c == "%"):
            safe = False
            break
    if safe:
        return s
    return "'" + s.replace("'", "'\"'\"'") + "'"

