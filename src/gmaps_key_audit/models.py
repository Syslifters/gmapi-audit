from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional


class ProbeStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    SKIP = "SKIP"


@dataclass(frozen=True)
class ProbeContext:
    api_key: str
    referer: Optional[str] = None
    origin: Optional[str] = None
    timeout_s: float = 20.0


@dataclass(frozen=True)
class Poc:
    title: str
    command_or_url: str


@dataclass(frozen=True)
class ProbeResult:
    probe_id: str
    label: str
    status: ProbeStatus
    why: str
    poc: Optional[Poc] = None
    http_status: Optional[int] = None
    endpoint: Optional[str] = None
    meta: Optional[Dict[str, str]] = None

