# App1/views_editor.py
from __future__ import annotations

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, JsonResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms_editor import CategoriaForm, SubcategoriaForm
from .models import Categoria, Subcategoria, Anuncio


# =========================
# Dashboard
# =========================
@staff_member_required
def editor_dashboard(request: HttpRequest) -> HttpResponse:
    total_categorias = Categoria.objects.count()
    total_subcategorias = Subcategoria.objects.count()
    total_anuncios = Anuncio.objects.count()
    activos = Anuncio.objects.filter(activo=True).count()
    destacados = Anuncio.objects.filter(es_destacado=True).count()

    return render(
        request,
        "editor/dashboard.html",
        {
            "total_categorias": total_categorias,
            "total_subcategorias": total_subcategorias,
            "total_anuncios": total_anuncios,
            "activos": activos,
            "destacados": destacados,
        },
    )


# =========================
# Categorías
# =========================
@staff_member_required
def editor_categorias_list(request: HttpRequest) -> HttpResponse:
    q = (request.GET.get("q") or "").strip()
    qs = Categoria.objects.all().order_by("nombre")
    if q:
        qs = qs.filter(Q(nombre__icontains=q))
    paginator = Paginator(qs, 20)
    page = request.GET.get("page")
    page_obj = paginator.get_page(page)
    return render(request, "editor/categorias_list.html", {"page_obj": page_obj, "q": q})


@staff_member_required
def editor_categoria_create(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = CategoriaForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Categoría creada.")
            return redirect("editor:categorias_list")
    else:
        form = CategoriaForm()
    return render(request, "editor/categoria_form.html", {"form": form, "is_new": True})


@staff_member_required
def editor_categoria_edit(request: HttpRequest, pk: int) -> HttpResponse:
    obj = get_object_or_404(Categoria, pk=pk)
    if request.method == "POST":
        form = CategoriaForm(request.POST, request.FILES, instance=obj)
        if form.is_valid():
            form.save()
            messages.success(request, "Categoría actualizada.")
            return redirect("editor:categorias_list")
    else:
        form = CategoriaForm(instance=obj)
    return render(request, "editor/categoria_form.html", {"form": form, "is_new": False, "obj": obj})


# =========================
# Subcategorías
# =========================
@staff_member_required
def editor_subcategorias_list(request: HttpRequest) -> HttpResponse:
    q = (request.GET.get("q") or "").strip()
    cat_id = (request.GET.get("categoria") or "").strip()

    qs = Subcategoria.objects.select_related("categoria").order_by("categoria__nombre", "nombre")
    if q:
        qs = qs.filter(Q(nombre__icontains=q) | Q(categoria__nombre__icontains=q))
    if cat_id.isdigit():
        qs = qs.filter(categoria_id=int(cat_id))

    categorias = Categoria.objects.all().order_by("nombre")
    paginator = Paginator(qs, 30)
    page = request.GET.get("page")
    page_obj = paginator.get_page(page)

    return render(
        request,
        "editor/subcategorias_list.html",
        {"page_obj": page_obj, "q": q, "categorias": categorias, "cat_id": cat_id},
    )


@staff_member_required
def editor_subcategoria_create(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = SubcategoriaForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Subcategoría creada.")
            return redirect("editor:subcategorias_list")
    else:
        form = SubcategoriaForm()
    return render(request, "editor/subcategoria_form.html", {"form": form, "is_new": True})


@staff_member_required
def editor_subcategoria_edit(request: HttpRequest, pk: int) -> HttpResponse:
    obj = get_object_or_404(Subcategoria, pk=pk)
    if request.method == "POST":
        form = SubcategoriaForm(request.POST, instance=obj)
        if form.is_valid():
            form.save()
            messages.success(request, "Subcategoría actualizada.")
            return redirect("editor:subcategorias_list")
    else:
        form = SubcategoriaForm(instance=obj)
    return render(request, "editor/subcategoria_form.html", {"form": form, "is_new": False, "obj": obj})


# =========================
# ✅ Anuncios (moderación)
# =========================
@staff_member_required
def editor_anuncios_list(request: HttpRequest) -> HttpResponse:
    """
    Listado con filtros y acciones rápidas (toggle activo/destacado).
    No cambiamos la lógica pública ni los modelos.
    """
    q = (request.GET.get("q") or "").strip()
    cat = (request.GET.get("categoria") or "").strip()
    activo = (request.GET.get("activo") or "").strip()
    destacado = (request.GET.get("destacado") or "").strip()
    vendedor = (request.GET.get("vendedor") or "").strip()

    qs = (
        Anuncio.objects.select_related("categoria", "subcategoria", "vendedor")
        .order_by("-creado")
    )

    if q:
        qs = qs.filter(Q(titulo__icontains=q) | Q(descripcion__icontains=q) | Q(slug__icontains=q))
    if cat.isdigit():
        qs = qs.filter(categoria_id=int(cat))
    if activo in ("1", "0"):
        qs = qs.filter(activo=(activo == "1"))
    if destacado in ("1", "0"):
        qs = qs.filter(es_destacado=(destacado == "1"))
    if vendedor:
        qs = qs.filter(vendedor__username__icontains=vendedor)

    categorias = Categoria.objects.all().order_by("nombre")

    paginator = Paginator(qs, 20)
    page = request.GET.get("page")
    page_obj = paginator.get_page(page)

    return render(
        request,
        "editor/anuncios_list.html",
        {
            "page_obj": page_obj,
            "categorias": categorias,
            "q": q,
            "cat": cat,
            "activo": activo,
            "destacado": destacado,
            "vendedor": vendedor,
        },
    )


@staff_member_required
def editor_anuncio_toggle_activo(request: HttpRequest, pk: int) -> HttpResponse:
    if request.method != "POST":
        return HttpResponseForbidden("Método no permitido.")
    obj = get_object_or_404(Anuncio, pk=pk)
    obj.activo = not obj.activo
    obj.save(update_fields=["activo"])
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "activo": obj.activo})
    messages.success(request, ("Anuncio activado." if obj.activo else "Anuncio desactivado."))
    return redirect(request.POST.get("next") or reverse("editor:anuncios_list"))


@staff_member_required
def editor_anuncio_toggle_destacado(request: HttpRequest, pk: int) -> HttpResponse:
    if request.method != "POST":
        return HttpResponseForbidden("Método no permitido.")
    obj = get_object_or_404(Anuncio, pk=pk)
    # Si tu modelo no tiene es_destacado, esto fallaría.
    # Tus migraciones muestran que sí existe; lo usamos.
    obj.es_destacado = not obj.es_destacado
    obj.save(update_fields=["es_destacado"])
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "es_destacado": obj.es_destacado})
    messages.success(request, ("Marcado como destacado." if obj.es_destacado else "Quitado de destacados."))
    return redirect(request.POST.get("next") or reverse("editor:anuncios_list"))
