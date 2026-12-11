from __future__ import annotations

import json
from typing import Any, Dict, Optional

import httpx

from . import __version__

USER_AGENT = f"gmapi-audit/{__version__}"


def poc_headers(
    *,
    referer: Optional[str],
    origin: Optional[str],
    api_key_header: Optional[str] = None,
    extra: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    """Headers that matter for reproducing a request (shown in PoCs)."""
    headers: Dict[str, str] = {}
    if referer:
        headers["Referer"] = referer
    if origin:
        headers["Origin"] = origin
    if api_key_header:
        headers["X-Goog-Api-Key"] = api_key_header
    headers.update(extra or {})
    return headers


def request_headers(poc: Dict[str, str]) -> Dict[str, str]:
    """Headers actually sent by the tool: PoC headers + client identification."""
    return {"User-Agent": USER_AGENT, "Accept": "application/json", **poc}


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
    text = " ".join((text or "").split())
    if len(text) > limit:
        return text[:limit] + "…"
    return text


def curl_command(
    *,
    method: str,
    url: str,
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    output_file: Optional[str] = None,
    multiline: bool = False,
) -> str:
    parts = ["curl", "-sS"]
    if output_file:
        parts += ["-o", output_file, "-w", "%{http_code} %{content_type}\\n"]
    else:
        parts += ["-i"]
    if method.upper() != "GET" or json_body is not None:
        parts += ["-X", method.upper()]
    for k, v in (headers or {}).items():
        parts += ["-H", f"{k}: {v}"]
    if json_body is not None:
        if not any(k.lower() == "content-type" for k in (headers or {})):
            parts += ["-H", "Content-Type: application/json"]
        parts += ["--data", json.dumps(json_body, separators=(",", ":"))]
    if not multiline:
        return " ".join(sh_quote(p) for p in parts + [url])
    # Pretty form: curl flags on the first line, then one -H / --data per line, URL last.
    first, rest, i = [], [], 0
    while i < len(parts) and parts[i] not in ("-H", "--data"):
        first.append(parts[i])
        i += 1
    while i < len(parts):
        rest.append(f"{parts[i]} {sh_quote(parts[i + 1])}")
        i += 2
    lines = [" ".join(sh_quote(p) for p in first)] + ["  " + r for r in rest] + ["  " + sh_quote(url)]
    return " \\\n".join(lines)


def sh_quote(s: str) -> str:
    if s == "":
        return "''"
    if all(c.isalnum() or c in "._-/:,@%+" for c in s):
        return s
    return "'" + s.replace("'", "'\"'\"'") + "'"
