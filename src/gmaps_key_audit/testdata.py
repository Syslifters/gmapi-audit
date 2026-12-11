"""Synthetic results for `--test`: exercises every output path without network access or a real key."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .models import AuditReport, ProbeContext, ProbeResult, Status
from .pricing import pricing_for_probe
from .probes import Probe

TEST_KEY = "AIzaSyD-TEST-KEY-0000000000000000000000"
TEST_PROJECT = "123456789012"

# probe id -> (status, why, http status, reason, raw Google message)
_SCENARIO: Dict[str, Tuple[Status, str, Optional[int], str, Optional[str]]] = {
    "staticmaps": (Status.ENABLED, "OK", 200, "", None),
    "streetviewmeta": (Status.ENABLED, "OK", 200, "", None),
    "geocode": (Status.ENABLED, "OK", 200, "", None),
    "places": (Status.ENABLED, "OK", 200, "", None),
    "placesv1autocomplete": (Status.ENABLED, "OK", 200, "", None),
    "elevation": (Status.ENABLED, "OK", 200, "", None),
    "gemini": (Status.ENABLED, "52 model(s) listed.", 200, "", None),
    "geminifiles": (Status.ENABLED, "3 file(s) listed.", 200, "", None),
    "aerialview": (Status.ERROR, "Quota / rate limit exceeded. The API is likely enabled; retry later.", 429, "quota",
                   "Quota exceeded for quota metric 'Requests' and limit 'Requests per minute'."),
    "geocodev4beta": (Status.DENIED, "This endpoint does not accept API keys (OAuth required).", 401, "oauth_required",
                      "API keys are not supported by this API. Expected OAuth2 access token."),
    "directions": (Status.DENIED, "API is not enabled in the key's Google Cloud project.", 200, "api_disabled",
                   "This API project is not authorized to use this API."),
    "placestextsearch": (Status.DENIED, "API is not enabled in the key's Google Cloud project.", 200, "api_disabled",
                         "You're calling a legacy API, which is not enabled for your project."),
    "speedlimits": (Status.DENIED, "Permission denied (403).", 403, "forbidden",
                    "The caller does not have permission"),
}

_DEFAULT = (
    Status.DENIED,
    "API restrictions on the key exclude this API.",
    403,
    "api_restricted",
    f"Requests to this API are blocked. (consumer: projects/{TEST_PROJECT})",
)


def fake_report(probes: List[Probe], ctx: ProbeContext) -> AuditReport:
    results = []
    for p in probes:
        if p.manual:
            results.append(p.run(None, ctx))
            continue
        status, why, code, reason, detail = _SCENARIO.get(p.id, _DEFAULT)
        meta = {}
        if reason:
            meta["reason"] = reason
        if detail and TEST_PROJECT in detail:
            meta["project"] = TEST_PROJECT
        results.append(
            ProbeResult(
                probe_id=p.id,
                label=p.label,
                category=p.category,
                status=status,
                why=why,
                endpoint=p.endpoint,
                poc=p.poc(ctx),
                http_status=code,
                detail=detail,
                pricing=pricing_for_probe(p.id),
                high_risk=p.high_risk,
                impact=p.impact,
                meta=meta,
            )
        )
    return AuditReport(ctx.api_key, ctx.referer, ctx.origin, results, duration_s=1.37, test_mode=True)
