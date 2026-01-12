# App1/templatetags/moneda.py
from decimal import Decimal, InvalidOperation
from django import template

register = template.Library()

_SYMBOLS = {
    "ARS": "$",
    "USD": "U$D",
}

def _format_es(num: Decimal) -> str:
    """
    Formatea 1234567.89 -> '1.234.567,89'
    """
    try:
        q = Decimal(num).quantize(Decimal("0.01"))
    except InvalidOperation:
        q = Decimal("0.00")
    s = f"{q:,.2f}"              # '1,234,567.89'
    s = s.replace(",", "X")      # '1X234X567.89'
    s = s.replace(".", ",")      # '1X234X567,89'
    s = s.replace("X", ".")      # '1.234.567,89'
    return s

@register.filter(name="moneda")
def moneda(value, codigo="ARS"):
    """
    {{ 50000000|moneda:"ARS" }} -> '$ 50.000.000'
    {{ 50500.50|moneda:"ARS" }} -> '$ 50.500,50'
    """
    symbol = _SYMBOLS.get(str(codigo or "ARS").upper(), "$")
    formatted = _format_es(value or 0)
    # Quitar los decimales si son exactamente ',00'
    if formatted.endswith(",00"):
        formatted = formatted[:-3]
    return f"{symbol} {formatted}"
