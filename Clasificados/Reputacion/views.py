# Reputacion/views.py
from __future__ import annotations

from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_http_methods
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.db.models import Avg, Count

from App1.models import Anuncio
from .models import Review


# ---------- helpers ----------
def _score_field_name() -> str | None:
    candidates = ("puntuacion", "puntaje", "score", "rating", "estrellas")
    for name in candidates:
        if hasattr(Review, name):
            return name
    return None

def _set_score(instance: Review, value: int) -> str | None:
    fname = _score_field_name()
    if fname:
        setattr(instance, fname, value)
    return fname

def _get_score_value(instance: Review) -> int | None:
    fname = _score_field_name()
    return getattr(instance, fname, None) if fname else None

def _to_score(val) -> int:
    try:
        n = int(val)
        return max(1, min(5, n))
    except Exception:
        return 0


# ---------- views ----------
@require_http_methods(["POST"])
@login_required
def crear_review(request, username: str):
    next_url = request.POST.get("next") or (reverse("App1:vendedor", args=[username]) + "#valoraciones")

    vendedor = get_object_or_404(User, username=username)
    if vendedor == request.user:
        messages.error(request, "No podés valorarte a vos mismo.")
        return redirect(next_url)

    anuncio_id_raw = request.POST.get("anuncio")
    try:
        anuncio_id = int(anuncio_id_raw)
    except (TypeError, ValueError):
        anuncio_id = None

    if not anuncio_id:
        messages.error(request, "Falta elegir el anuncio a valorar.")
        return redirect(next_url)

    anuncio = get_object_or_404(Anuncio, pk=anuncio_id, vendedor=vendedor, activo=True)

    puntaje = _to_score(request.POST.get("puntuacion"))
    if puntaje == 0:
        messages.error(request, "Elegí una puntuación de 1 a 5 estrellas.")
        return redirect(next_url)

    comentario = (request.POST.get("comentario") or "").strip()

    if Review.objects.filter(vendedor=vendedor, comprador=request.user, anuncio_id=anuncio.id).exists():
        messages.warning(request, "Ya dejaste una reseña para ese anuncio.")
        return redirect(next_url)

    review = Review(vendedor=vendedor, comprador=request.user, anuncio=anuncio, comentario=comentario)
    used_field = _set_score(review, puntaje)
    if not used_field:
        messages.error(
            request,
            "No se encontró un campo de puntaje en el modelo de reseñas. Soportados: puntuacion, puntaje, score, rating, estrellas.",
        )
        return redirect(next_url)

    review.save()

    try:
        print(f"[REPUTACION] Review creada id={review.id} vendedor={vendedor.username} comprador={request.user.username} anuncio_id={anuncio.id} {used_field}={puntaje}")
    except Exception:
        pass

    messages.success(request, "¡Gracias por tu reseña!")
    return redirect(next_url)


@require_GET
def vendedor_reviews(request, username: str):
    vendedor = get_object_or_404(User, username=username)

    try:
        limit = int(request.GET.get("limit", "10"))
        if limit <= 0:
            limit = 10
    except ValueError:
        limit = 10

    score_field = _score_field_name()
    if not score_field:
        return JsonResponse({"ok": False, "error": "No hay campo de puntaje soportado en Review."}, status=500)

    qs = (
        Review.objects.filter(vendedor=vendedor)
        .select_related("comprador", "anuncio")
        .order_by("-creado")[:limit]
    )

    items = []
    for r in qs:
        score = _get_score_value(r)
        items.append({
            "id": r.id,
            "puntaje": score,
            "comentario": r.comentario or "",
            "comprador": r.comprador.username if r.comprador_id else None,
            "anuncio_id": r.anuncio_id,
            "anuncio_titulo": getattr(getattr(r, "anuncio", None), "titulo", None),
            "creado": r.creado.isoformat() if hasattr(r, "creado") else None,
        })

    agg = Review.objects.filter(vendedor=vendedor).aggregate(
        promedio=Avg(score_field),
        cantidad=Count("id"),
    )
    promedio = agg["promedio"] or 0
    cantidad = agg["cantidad"] or 0

    return JsonResponse({
        "ok": True,
        "vendedor": vendedor.username,
        "promedio": round(float(promedio), 2) if promedio else 0,
        "cantidad": cantidad,
        "results": items,
    })
