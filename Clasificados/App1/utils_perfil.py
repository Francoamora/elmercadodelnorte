# App1/utils_perfil.py
from __future__ import annotations
from datetime import time
from django.utils import timezone
import json
import re

DAYS = {
    "lun": 0, "mar": 1, "mie": 2, "mié": 2, "jue": 3, "vie": 4, "sab": 5, "sáb": 5, "dom": 6,
    "lunes":0, "martes":1, "miercoles":2, "miércoles":2, "jueves":3, "viernes":4, "sabado":5, "sábado":5, "domingo":6,
}

def _to_time(hh: str) -> time:
    # Acepta "9", "09", "9:30", "21.5" -> 21:30, etc.
    hh = str(hh).strip().lower().replace("h", ":").replace(".", ":")
    if ":" in hh:
        h, m = hh.split(":", 1)
        return time(int(h), int(m or 0))
    return time(int(hh), 0)

def parse_horarios(texto: str) -> dict:
    """
    'lun=9-13,16-20; mar=9-13; sab=10-14'
    -> {"lun":[["09:00","13:00"],["16:00","20:00"]], "mar":[["09:00","13:00"]], "sab":[["10:00","14:00"]]}
    """
    if not texto:
        return {}
    # Si ya viene JSON válido, lo devolvemos normalizado
    s = texto.strip()
    try:
        raw = json.loads(s)
        return normalize_horarios(raw)
    except Exception:
        pass

    result = {}
    # separa por ; o saltos
    for bloc in re.split(r"[;\n]+", s):
        bloc = bloc.strip()
        if not bloc or "=" not in bloc:
            continue
        dia, rangos = bloc.split("=", 1)
        dia = dia.strip().lower()
        # normalizamos abreviaturas
        if dia not in DAYS:
            # acepta 'lun-vie'
            if "-" in dia:
                d1, d2 = dia.split("-", 1)
                d1, d2 = d1.strip(), d2.strip()
                keys = []
                if d1 in DAYS and d2 in DAYS:
                    a, b = DAYS[d1], DAYS[d2]
                    keys = [(k) for k, v in DAYS.items() if v >= a and v <= b and len(k) == 3]
                else:
                    keys = []
            else:
                keys = []
        else:
            keys = [dia[:3]]

        franjas = []
        for r in rangos.split(","):
            r = r.strip()
            if not r:
                continue
            if "-" not in r:
                continue
            ini, fin = r.split("-", 1)
            t1, t2 = _to_time(ini), _to_time(fin)
            franjas.append([t1.strftime("%H:%M"), t2.strftime("%H:%M")])
        for k in keys:
            if franjas:
                result.setdefault(k[:3], []).extend(franjas)

    return result

def normalize_horarios(value) -> dict:
    """
    Soporta dict ya JSONField (lista de strings, tuplas, etc.) y lo deja en
    {"lun":[["09:00","13:00"], ...], "mar":[...]} con strings HH:MM.
    """
    if not value:
        return {}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except Exception:
            return parse_horarios(value)
    out = {}
    for k, franjas in dict(value).items():
        k = k.lower()[:3]
        norm = []
        for fr in franjas or []:
            if not fr or len(fr) < 2:
                continue
            a, b = fr[0], fr[1]
            if isinstance(a, (list, tuple)) and a:
                a = a[0]
            if isinstance(b, (list, tuple)) and b:
                b = b[0]
            try:
                t1 = _to_time(a)
                t2 = _to_time(b)
                norm.append([t1.strftime("%H:%M"), t2.strftime("%H:%M")])
            except Exception:
                continue
        if norm:
            out[k] = norm
    return out

def is_open_now(horarios, now=None, tz=None) -> bool | None:
    """
    Devuelve True si abierto, False si cerrado, None si no hay datos.
    """
    norm = normalize_horarios(horarios)
    if not norm:
        return None
    if tz is None:
        now = timezone.localtime() if now is None else timezone.localtime(now)
    else:
        now = timezone.localtime(now, tz)
    wd = now.weekday()  # 0..6
    # mapear wd a key 'lun'..'dom'
    key = next((k for k, v in DAYS.items() if v == wd and len(k) == 3), None)
    if not key or key not in norm:
        return False
    hhmm = now.strftime("%H:%M")
    for a, b in norm[key]:
        if a <= hhmm <= b:
            return True
    return False
