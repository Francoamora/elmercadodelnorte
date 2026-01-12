# App1/templatetags/ui_fmt.py
from decimal import Decimal, InvalidOperation
from django import template

register = template.Library()

def _intcomma_dot(n: int) -> str:
    # 1234567 -> "1.234.567"
    s = f"{n:,}"
    return s.replace(",", ".")

@register.filter
def money(obj):
    """
    Formatea precio + moneda sin depender de l10n.
    Puede recibir un Anuncio o un Decimal directamente.
    ARS: $ 50.000.000
    USD: US$ 50.000.000
    """
    # Permitir anuncio o monto directo
    amount = getattr(obj, "precio", obj)
    code = getattr(obj, "moneda", "ARS") or "ARS"

    if amount is None:
        return ""

    try:
        q = Decimal(str(amount))
    except (InvalidOperation, ValueError):
        return str(amount)

    neg = q < 0
    q = abs(q)

    pesos = int(q)
    # centavos si existen (no mostramos ,00)
    cents = int((q - Decimal(pesos)).quantize(Decimal("0.01")) * 100)

    body = _intcomma_dot(pesos) + (f",{cents:02d}" if cents else "")
    prefix = "US$" if str(code).upper() == "USD" else "$"
    txt = f"{prefix} {body}"
    return f"- {txt}" if neg else txt

@register.filter
def tojson_number(value, fmt=".1f"):
    """
    Devuelve un número formateado con punto como separador decimal,
    ideal para JSON-LD. No depende de l10n.
    """
    try:
        num = float(value)
    except (TypeError, ValueError):
        return "null"
    return format(num, fmt)
