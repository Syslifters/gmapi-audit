from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Dict, List, Optional


class Status(str, Enum):
    ENABLED = "ENABLED"  # the key can use this API -> finding
    DENIED = "DENIED"  # API disabled / restricted for this key -> expected, secure
    ERROR = "ERROR"  # invalid key, quota, network, unexpected response
    MANUAL = "MANUAL"  # cannot be decided server-side; PoC must be checked by hand


@dataclass(frozen=True)
class ProbeContext:
    api_key: str
    referer: Optional[str] = None
    origin: Optional[str] = None
    timeout_s: float = 20.0


@dataclass(frozen=True)
class Poc:
    kind: str  # "url" | "curl" | "shell" | "html"
    value: str  # single line, for JSON / machine use
    pretty: Optional[str] = None  # multi-line, human-readable variant

    @property
    def display(self) -> str:
        return self.pretty or self.value


@dataclass(frozen=True)
class PricingInfo:
    sku: str
    price_usd: Optional[float]  # price in the "Cap - 100,000" tier (None = free / n/a)
    per: str  # billing unit, e.g. "1k requests"
    free_cap: str
    notes: str = ""
    source: Optional[str] = None  # overrides the default Maps pricing URL
    label: Optional[str] = None  # display override when there is no simple per-unit price

    @property
    def price_display(self) -> str:
        if self.label:
            return self.label
        if self.price_usd is None:
            return "free"
        return f"${self.price_usd:,.2f} / {self.per}"


@dataclass(frozen=True)
class ProbeResult:
    probe_id: str
    label: str
    category: str
    status: Status
    why: str
    endpoint: str
    poc: Optional[Poc] = None
    http_status: Optional[int] = None
    detail: Optional[str] = None  # raw message returned by Google
    pricing: Optional[PricingInfo] = None
    high_risk: bool = False
    impact: str = ""
    meta: Dict[str, str] = field(default_factory=dict)


@dataclass
class AuditReport:
    api_key: str
    referer: Optional[str]
    origin: Optional[str]
    results: List[ProbeResult]
    duration_s: float = 0.0
    test_mode: bool = False

    def by_status(self, status: Status) -> List[ProbeResult]:
        return [r for r in self.results if r.status == status]

    @property
    def enabled(self) -> List[ProbeResult]:
        return self.by_status(Status.ENABLED)

    @property
    def high_risk(self) -> List[ProbeResult]:
        return [r for r in self.enabled if r.high_risk]

    @property
    def projects(self) -> List[str]:
        """GCP project numbers leaked in error messages."""
        seen: List[str] = []
        for r in self.results:
            p = r.meta.get("project")
            if p and p not in seen:
                seen.append(p)
        return seen

    @property
    def key_invalid(self) -> bool:
        decided = [r for r in self.results if r.status != Status.MANUAL]
        return bool(decided) and all(r.meta.get("reason") == "invalid_key" for r in decided)

    @property
    def referrer_blocked(self) -> bool:
        return any(r.meta.get("reason") == "referrer_blocked" for r in self.results)

    @property
    def verdict(self) -> str:
        if self.key_invalid:
            return "INVALID KEY"
        enabled = self.enabled
        if enabled:
            return f"KEY VALID · {len(enabled)} API(s) usable"
        if self.results and all(r.status in (Status.ERROR, Status.MANUAL) for r in self.results):
            return "INCONCLUSIVE · every probe errored"
        if self.referrer_blocked:
            return "KEY RESTRICTED · HTTP referrer (retry with --referer/--origin)"
        return "KEY VALID · no tested API usable"

    @property
    def exit_code(self) -> int:
        """0 = nothing usable, 1 = at least one API usable (finding), 2 = invalid key / inconclusive."""
        if self.key_invalid:
            return 2
        if self.enabled:
            return 1
        if self.results and all(r.status in (Status.ERROR, Status.MANUAL) for r in self.results):
            return 2
        return 0

    def redacted(self) -> "AuditReport":
        key = self.api_key
        mask = mask_key(key)

        def r(s: Optional[str]) -> Optional[str]:
            return s.replace(key, mask) if (s and key) else s

        results = [
            replace(res, poc=Poc(res.poc.kind, r(res.poc.value), r(res.poc.pretty)) if res.poc else None, why=r(res.why), detail=r(res.detail))
            for res in self.results
        ]
        return AuditReport(mask, self.referer, self.origin, results, self.duration_s, self.test_mode)


def mask_key(key: str) -> str:
    if len(key) <= 12:
        return "…" * min(len(key), 3)
    return f"{key[:6]}…{key[-4:]}"
