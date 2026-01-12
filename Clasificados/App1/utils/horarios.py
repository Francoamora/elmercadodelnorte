from __future__ import annotations
import json
import re
from datetime import time, datetime
from typing import Dict, List, Tuple, Iterable, Optional
from django.utils import timezone

DOW_ALIASES = {"lun":0,"mar":1,"mie":2,"mié":2,"jue":3,"vie":4,"sab":5,"sáb":5,"dom":6}
REV_DOW = {v:k for k,v in DOW_ALIASES.items()}

_RANGE_RE = re.compile(
    r"^\s*(\d{1,2})(?::(\d{2}))?\s*-\s*(\d{1,2})(?::(\d{2}))?\s*$"
)

def _mk_time(h: int, m: int|None) -> time:
    h = max(0, min(23, int(h)))
    m = 0 if m is None else max(0, min(59, int(m)))
    return time(hour=h, minute=m)

def parse_horarios_text(raw: str) -> Dict[str, List[Tuple[time, time]]]:
    """
    Recibe 'lun=9-13,16-20; mar=9-13; sab=10-14'
    Devuelve {'lun':[(t,t),...], 'mar':[...] }
    """
    out: Dict[str, List[Tuple[time, time]]] = {}
    if not raw:
        return out
    for part in raw.split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        k, ranges = [x.strip() for x in part.split("=", 1)]
        k3 = k.lower()[:3]
        if k3 not in DOW_ALIASES:
            continue
        slots: List[Tuple[time, time]] = []
        for s in filter(None, [x.strip() for x in ranges.split(",")]):
            m = _RANGE_RE.match(s)
            if not m:
                continue
            h1, m1, h2, m2 = m.groups()
            t1 = _mk_time(int(h1), int(m1) if m1 else None)
            t2 = _mk_time(int(h2), int(m2) if m2 else None)
            if (t1.hour, t1.minute) < (t2.hour, t2.minute):
                slots.append((t1, t2))
        if slots:
            out[k3] = slots[:6]
    return out

def normalize_numeric(hmap: Dict[str, List[Tuple[time, time]]]) -> Dict[str, List[str]]:
    """Convierte {'lun':[(t,t)]} -> {'0':['09:00-13:00',...]}"""
    out = {str(i): [] for i in range(7)}
    for k3, slots in (hmap or {}).items():
        idx = DOW_ALIASES.get(k3)
        if idx is None: 
            continue
        out[str(idx)] = [f"{a.strftime('%H:%M')}-{b.strftime('%H:%M')}" for (a,b) in slots][:6]
    return out

def to_text_from_numeric(nmap: Dict[str, List[str]]) -> str:
    """Convierte {'0':['09:00-13:00']} -> 'lun=09:00-13:00' para mostrar en textarea."""
    rows = []
    for i in range(7):
        arr = nmap.get(str(i)) or []
        if not arr:
            continue
        rows.append(f"{REV_DOW[i]}=" + ",".join(arr))
    return "; ".join(rows)

def is_open_now(nmap: Dict[str, List[str]], now: Optional[datetime] = None) -> bool:
    """Evalúa si está abierto ahora, usando timezone local del proyecto."""
    if not nmap:
        return False
    now = now or timezone.localtime()
    dow = str((now.weekday()) % 7)  # 0=lun
    slots = nmap.get(dow) or []
    hhmm = now.strftime("%H:%M")
    for s in slots:
        try:
            a, b = [x.strip() for x in s.split("-",1)]
            if a <= hhmm < b:
                return True
        except Exception:
            continue
    return False
