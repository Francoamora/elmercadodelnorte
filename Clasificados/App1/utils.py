# App1/utils.py
from __future__ import annotations
from decimal import Decimal
from typing import Dict, Optional
from django.utils import timezone

from .models import Cotizacion, Anuncio


def get_latest_cotizaciones(CotizacionModel=Cotizacion) -> Dict[str, Optional[Decimal]]:
    """
    Devuelve un dict con las últimas cotizaciones disponibles:
    {
      'oficial': Decimal(...) or None,
      'blue': Decimal(...) or None,
      'fecha': datetime or None
    }
    """
    data: Dict[str, Optional[Decimal]] = {"oficial": None, "blue": None, "fecha": None}
    qs = CotizacionModel.objects.order_by("-fecha")
    for tipo in ("oficial", "blue"):
        obj = qs.filter(tipo=tipo).first()
        if obj:
            data[tipo] = obj.valor
            if not data["fecha"] or obj.fecha > data["fecha"]:
                data["fecha"] = obj.fecha
    return data


def destacados_queryset(AnuncioModel=Anuncio):
    """
    QS de destacados (activos), listo para slice en la vista.
    """
    return (
        AnuncioModel.objects.filter(activo=True, es_destacado=True)
        .select_related("categoria", "subcategoria", "vendedor")
        .prefetch_related("imagenes")
        .order_by("-creado")
    )
