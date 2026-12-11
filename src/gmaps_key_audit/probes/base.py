from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Union

import httpx

from ..errors import classify_failure
from ..http import curl_command, poc_headers, request_headers, safe_json
from ..models import Poc, ProbeContext, ProbeResult, Status
from ..pricing import pricing_for_probe

# A check receives the response and parsed JSON (or None).
# It returns False on failure, True on success, or a string = success message.
Check = Callable[[httpx.Response, Any], Union[bool, str]]


@dataclass(frozen=True)
class Outcome:
    """What a probe's request(s) produced, before it is turned into a ProbeResult."""

    ok: bool
    message: str = "OK"
    response: Optional[httpx.Response] = None


@dataclass(frozen=True)
class Probe:
    id: str
    label: str
    category: str
    endpoint: str  # URL without query string
    method: str = "GET"
    params: str = ""  # pre-encoded query string, without the key
    body: Optional[Dict[str, Any]] = None
    headers: Dict[str, str] = field(default_factory=dict)
    key_in_header: bool = False
    check: Optional[Check] = None
    image: bool = False  # response is an image -> PoC saves to file
    docs: str = ""
    impact: str = ""
    high_risk: bool = False
    manual: bool = False  # cannot be verified server-side
    # Multi-step probes override request execution and PoC generation.
    custom_run: Optional[Callable[[httpx.Client, ProbeContext], Outcome]] = None
    custom_poc: Optional[Callable[[ProbeContext], Poc]] = None

    # ---- request building -------------------------------------------------

    def url(self, ctx: ProbeContext) -> str:
        if self.key_in_header:
            return self.endpoint + (f"?{self.params}" if self.params else "")
        q = f"{self.params}&key={ctx.api_key}" if self.params else f"key={ctx.api_key}"
        return f"{self.endpoint}?{q}"

    def poc_headers(self, ctx: ProbeContext) -> Dict[str, str]:
        return poc_headers(
            referer=ctx.referer,
            origin=ctx.origin,
            api_key_header=ctx.api_key if self.key_in_header else None,
            extra=self.headers,
        )

    def poc(self, ctx: ProbeContext) -> Poc:
        if self.custom_poc:
            return self.custom_poc(ctx)
        hdrs = self.poc_headers(ctx)
        url = self.url(ctx)
        if self.method == "GET" and not hdrs and self.body is None:
            return Poc("url", url)
        kw = dict(method=self.method, url=url, headers=hdrs, json_body=self.body,
                  output_file=f"{self.id}.png" if self.image else None)
        return Poc("curl", curl_command(**kw), curl_command(**kw, multiline=True))

    # ---- execution --------------------------------------------------------

    def _default_run(self, client: httpx.Client, ctx: ProbeContext) -> Outcome:
        resp = client.request(
            self.method,
            self.url(ctx),
            headers=request_headers(self.poc_headers(ctx)),
            json=self.body,
            timeout=ctx.timeout_s,
        )
        res = self.check(resp, safe_json(resp)) if self.check else resp.status_code == 200
        if res is False:
            return Outcome(False, response=resp)
        return Outcome(True, res if isinstance(res, str) else "OK", resp)

    def run(self, client: Optional[httpx.Client], ctx: ProbeContext) -> ProbeResult:
        base = dict(
            probe_id=self.id,
            label=self.label,
            category=self.category,
            endpoint=self.endpoint,
            poc=self.poc(ctx),
            pricing=pricing_for_probe(self.id),
            high_risk=self.high_risk,
            impact=self.impact,
        )
        if self.manual:
            return ProbeResult(status=Status.MANUAL, why=self.impact or "Verify the PoC manually.", **base)
        assert client is not None
        try:
            out = (self.custom_run or self._default_run)(client, ctx)
        except httpx.RequestError as e:
            return ProbeResult(status=Status.ERROR, why=f"Network error: {e.__class__.__name__}: {e}", **base)

        code = out.response.status_code if out.response is not None else None
        if out.ok:
            return ProbeResult(status=Status.ENABLED, why=out.message, http_status=code, **base)
        if out.response is None:
            return ProbeResult(status=Status.ERROR, why=out.message, **base)
        f = classify_failure(out.response)
        meta = {"reason": f.reason}
        if f.project:
            meta["project"] = f.project
        return ProbeResult(status=f.status, why=f.why, http_status=code, detail=f.detail, meta=meta, **base)


# ---- reusable checks --------------------------------------------------------


def is_image(resp: httpx.Response, _data: Any) -> Union[bool, str]:
    ct = (resp.headers.get("Content-Type") or "").lower()
    if resp.status_code == 200 and (ct.startswith("image/") or resp.content[:8] == b"\x89PNG\r\n\x1a\n"):
        return "OK"
    return False


def legacy_ok(resp: httpx.Response, data: Any) -> bool:
    """maps.googleapis.com/maps/api/* JSON: errors come back as HTTP 200 + status field."""
    if resp.status_code != 200 or not isinstance(data, dict):
        return False
    if "error_message" in data or "errorMessage" in data:
        return False
    status = data.get("status")
    return not (isinstance(status, str) and status.upper() not in ("OK", "ZERO_RESULTS"))


def json_has(*keys: str) -> Check:
    """HTTP 200 and a JSON object containing at least one of `keys` (no keys = any object without `error`)."""

    def _check(resp: httpx.Response, data: Any) -> bool:
        if resp.status_code != 200 or not isinstance(data, dict) or "error" in data:
            return False
        return not keys or any(k in data for k in keys)

    return _check


def json_list_count(list_key: str, noun: str) -> Check:
    """HTTP 200, JSON object; reports how many `list_key` items came back (empty object = 0)."""

    def _check(resp: httpx.Response, data: Any) -> Union[bool, str]:
        if resp.status_code != 200 or not isinstance(data, dict) or "error" in data:
            return False
        items = data.get(list_key) or []
        if not isinstance(items, list):
            return False
        return f"{len(items)} {noun} listed."

    return _check
