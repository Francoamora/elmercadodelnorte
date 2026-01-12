# App1/templatetags/utils_extras.py
from __future__ import annotations
from django import template

register = template.Library()

@register.filter
def get_item(obj, key):
    """
    Acceso seguro desde templates:
      - dict: d['k'] / d.get('k')
      - lista/tupla: por índice numérico
    """
    try:
        if isinstance(obj, dict):
            return obj.get(key)
        # soporte índice numérico en listas/tuplas
        try:
            i = int(key)
            return obj[i]
        except Exception:
            return None
    except Exception:
        return None


# Etiquetas de días para fallback de horarios (lun..dom / mon..sun / 0..6)
_WEEKDAY_LABELS = {
    "lun": "Lunes", "mar": "Martes", "mie": "Miércoles", "mié": "Miércoles",
    "jue": "Jueves", "vie": "Viernes", "sab": "Sábado", "sáb": "Sábado", "dom": "Domingo",
    "mon": "Lunes", "tue": "Martes", "wed": "Miércoles", "thu": "Jueves",
    "fri": "Viernes", "sat": "Sábado", "sun": "Domingo",
    "0": "Lunes", "1": "Martes", "2": "Miércoles", "3": "Jueves",
    "4": "Viernes", "5": "Sábado", "6": "Domingo", "7": "Domingo",
}

@register.filter
def weekday_label(code):
    """
    Devuelve el nombre del día (Lunes..Domingo) a partir de:
      - 'lun'..'dom', 'mon'..'sun'
      - 0..6 o '0'..'6'
    """
    k = str(code).strip().lower()
    return _WEEKDAY_LABELS.get(k, k.title())

