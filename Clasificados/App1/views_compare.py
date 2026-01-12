# App1/views_compare.py
from __future__ import annotations

from typing import List, Tuple

from django.shortcuts import render
from django.db.models import Q

from .models import Anuncio


def comparar(request):
    """
    /comparar/?ids=1,2,3,4
    - Hasta 4 IDs
    - Solo anuncios activos
    - Mantiene el orden recibido
    """
    ids_param = (request.GET.get("ids") or "").strip()
    ids: List[int] = []
    for part in ids_param.split(","):
        p = part.strip()
        if p.isdigit():
            i = int(p)
            if i not in ids:
                ids.append(i)
        if len(ids) >= 4:
            break

    if not ids:
        return render(
            request,
            "comparar.html",
            {
                "items": [],
                "fields": [],
                "diffs": {},
                "max_compare": 4,
            },
        )

    qs = (
        Anuncio.objects.filter(id__in=ids, activo=True)
        .select_related("categoria", "subcategoria", "vendedor")
    )
    by_id = {a.id: a for a in qs}
    items = [by_id[i] for i in ids if i in by_id]

    # Campos a mostrar (clave del objeto, etiqueta)
    fields: List[Tuple[str, str]] = [
        ("precio", "Precio"),
        ("moneda", "Moneda"),
        ("condicion", "Condición"),
        ("categoria", "Categoría"),
        ("subcategoria", "Subcategoría"),
        ("pais", "País"),
        ("provincia", "Provincia"),
        ("ciudad", "Ciudad"),
        ("vendedor", "Vendedor"),
    ]

    def _val(obj, key: str):
        if key == "categoria":
            return obj.categoria.nombre if obj.categoria else ""
        if key == "subcategoria":
            return obj.subcategoria.nombre if obj.subcategoria else ""
        if key == "vendedor":
            return obj.vendedor.username if obj.vendedor else ""
        return getattr(obj, key, "")

    # Señalar diferencias por fila
    diffs = {}
    for key, _label in fields:
        vs = [str(_val(a, key)) for a in items]
        diffs[key] = len(set(vs)) > 1

    return render(
        request,
        "comparar.html",
        {
            "items": items,
            "fields": fields,
            "diffs": diffs,
            "max_compare": 4,
        },
    )
