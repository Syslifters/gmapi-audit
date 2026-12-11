from __future__ import annotations

from typing import List

from .base import Probe
from .catalog import CATEGORIES, PROBES


def all_probes() -> List[Probe]:
    return list(PROBES)


def probe_ids() -> List[str]:
    return [p.id for p in PROBES]


def categories() -> List[str]:
    return list(CATEGORIES)
