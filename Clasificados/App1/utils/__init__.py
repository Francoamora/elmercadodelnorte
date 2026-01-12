# App1/utils/__init__.py
from __future__ import annotations
from decimal import Decimal
from typing import Dict, Optional

from django.db.models import Q
from django.utils import timezone

from App1.models import Cotizacion, Anuncio


def get_latest_cotizaciones(CotizacionModel=Cotizacion) -> Dict[str, Optional[Decimal]]:
    """
    Devuelve las últimas cotizaciones disponibles.
    Estructura:
      {
        'oficial': Decimal|None,
        'blue'   : Decimal|None,
        'fecha'  : datetime|None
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
    QS de destacados activos. Si más adelante querés reintroducir
    vencimiento por fecha, se podría agregar aquí sin romper vistas.
    """
    return (
        AnuncioModel.objects.filter(activo=True, es_destacado=True)
        .select_related("categoria", "subcategoria", "vendedor")
        .order_by("-creado")
    )
