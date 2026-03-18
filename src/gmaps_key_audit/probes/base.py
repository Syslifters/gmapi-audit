from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import httpx

from ..models import ProbeContext, ProbeResult


@dataclass(frozen=True)
class Probe:
    probe_id: str
    label: str
    run: Callable[[httpx.Client, ProbeContext], ProbeResult]

