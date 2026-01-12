# App1/utils/open_state.py
from __future__ import annotations
from datetime import time, timedelta
from typing import Dict, List, Tuple
from django.utils import timezone

def _in_range(now_t: time, start: time, end: time) -> bool:
    # rango normal
    if start <= end:
        return start <= now_t < end
    # rango que cruza medianoche (ej.: 22:00-02:00)
    return now_t >= start or now_t < end

def _parse_slot(slot: str) -> Tuple[time, time] | None:
    try:
        a, b = slot.split("-", 1)
        ah, am = map(int, a.split(":"))
        bh, bm = map(int, b.split(":"))
        return time(ah, am), time(bh, bm)
    except Exception:
        return None

def is_open_now(schedule: Dict[str, List[str]]) -> bool:
    """
    schedule: {"0": ["09:00-13:00", "16:00-20:00"], ..., "6": [...]}
    """
    now = timezone.localtime(timezone.now())
    wd = str(now.weekday())
    t = now.time()

    # Hoy
    for slot in schedule.get(wd, []):
        pb = _parse_slot(slot)
        if not pb: 
            continue
        if _in_range(t, *pb):
            return True

    # Intervalos del día anterior que cruzan medianoche
    prev = str((now.weekday() - 1) % 7)
    for slot in schedule.get(prev, []):
        pb = _parse_slot(slot)
        if not pb:
            continue
        start, end = pb
        if start > end and _in_range(t, start, end):
            return True

    return False

def build_open_state_text(schedule: Dict[str, List[str]]) -> str:
    return f"Abierto ahora: {'Abierto' if is_open_now(schedule) else 'Cerrado'}"
