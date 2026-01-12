# App1/editor_views.py
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Q, Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

# Modelos y formularios
from .forms_editor import CategoriaForm, SubcategoriaForm, SubscriptionForm
from .models import Anuncio, Categoria, Subcategoria, Subscription


# ========= Permisos =========
def _is_editor(user):
    """Staff o pertenece al grupo 'Editores'."""
    try:
        return user.is_authenticated and (
            user.is_staff or user.groups.filter(name="Editores").exists()
        )
    except Exception:
        return False


editor_required = user_passes_test(_is_editor, login_url="login")


# ========= Helpers de métricas =========
def _start_of_week(date_obj):
    """Lunes como inicio de semana (ISO). Recibe date y devuelve date."""
    return date_obj - timedelta(days=date_obj.weekday())


def _series_last_weeks(n_weeks: int):
    """
    Devuelve dos listas (orden cronológico, viejo -> reciente):
      weekly_users: [{'sem': date, 'n': int}, ...]
      weekly_subs:  [{'sem': date, 'n': int}, ...]
    Filtra por rango semanal usando __date para evitar líos de TZ en templates.
    """
    today = timezone.localdate()
    start_this_week = _start_of_week(today)

    weekly_users = []
    weekly_subs = []

    for i in range(n_weeks - 1, -1, -1):
        week_start = start_this_week - timedelta(weeks=i)
        week_end = week_start + timedelta(days=7)

        users_n = User.objects.filter(
            date_joined__date__gte=week_start,
            date_joined__date__lt=week_end,
        ).count()
        weekly_users.append({"sem": week_start, "n": users_n})

        subs_n = Subscription.objects.filter(
            created__date__gte=week_start,
            created__date__lt=week_end,
        ).count()
        weekly_subs.append({"sem": week_start, "n": subs_n})

    return weekly_users, weekly_subs


def _safe_decimal_from_setting(name: str, default="0"):
    """Lee un setting y lo convierte a Decimal de forma segura."""
    raw = getattr(settings, name, default)
    try:
        return Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(default)


def _calc_churn_30d(now):
    """
    Churn 30d (%) = cancelaciones últimos 30 días / activos hace 30 días * 100.
    Si el denominador es 0, devolvemos None para que el template muestre '—'.
    """
    cutoff = now - timedelta(days=30)

    cancels_last_30d = Subscription.objects.filter(
        plan="PREMIUM",
        ends_at__isnull=False,
        ends_at__gte=cutoff,
        ends_at__lte=now,
    ).count()

    active_30d_ago = Subscription.objects.filter(
        plan="PREMIUM",
        starts_at__lte=cutoff,
    ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=cutoff)).count()

    if active_30d_ago <= 0:
        return None
    return (cancels_last_30d / active_30d_ago) * 100.0


# ========= Dashboard =========
@editor_required
def dashboard(request):
    # KPIs catálogo
    total_categorias = Categoria.objects.count()
    total_subcategorias = Subcategoria.objects.count()
    total_anuncios = Anuncio.objects.count()
    activos = Anuncio.objects.filter(activo=True).count()
    destacados = Anuncio.objects.filter(es_destacado=True).count()

    # KPIs suscripciones
    now = timezone.now()
    subs_total = Subscription.objects.count()
    subs_premium_activas = (
        Subscription.objects.filter(plan="PREMIUM", is_active=True)
        .filter(starts_at__lte=now)
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gte=now))
        .count()
    )

    # MRR (precio fijo por settings; si luego migrás a Planes, se reemplaza)
    unit_price = _safe_decimal_from_setting("SUB_PREMIUM_PRICE", "0")
    mrr = unit_price * subs_premium_activas if unit_price else Decimal("0")

    # Churn 30 días
    churn_rate_30d = _calc_churn_30d(now)

    # Series semanales (8 semanas)
    weekly_users, weekly_subs = _series_last_weeks(8)

    ctx = {
        "total_categorias": total_categorias,
        "total_subcategorias": total_subcategorias,
        "total_anuncios": total_anuncios,
        "activos": activos,
        "destacados": destacados,
        "subs_total": subs_total,
        "subs_premium_activas": subs_premium_activas,
        "mrr": mrr,
        "churn_rate_30d": churn_rate_30d,
        "weekly_users": weekly_users,
        "weekly_subs": weekly_subs,
    }
    return render(request, "editor/dashboard.html", ctx)


# ========= Categorías =========
@editor_required
def categorias_list(request):
    q = (request.GET.get("q") or "").strip()
    qs = Categoria.objects.all().annotate(subs=Count("subcategorias"))
    if q:
        qs = qs.filter(Q(nombre__icontains=q) | Q(slug__icontains=q))
    paginator = Paginator(qs.order_by("nombre"), 20)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(request, "editor/categoria_list.html", {"page_obj": page_obj, "q": q})


@editor_required
def categoria_create(request):
    if request.method == "POST":
        form = CategoriaForm(request.POST, request.FILES)
        if form.is_valid():
            obj = form.save()
            messages.success(request, f"Categoría “{obj.nombre}” creada.")
            return redirect("editor:categorias_list")
        messages.error(request, "Revisá los errores del formulario.")
    else:
        form = CategoriaForm()
    return render(request, "editor/categoria_form.html", {"form": form, "is_edit": False})


@editor_required
def categoria_edit(request, pk: int):
    obj = get_object_or_404(Categoria, pk=pk)
    if request.method == "POST":
        form = CategoriaForm(request.POST, request.FILES, instance=obj)
        if form.is_valid():
            obj = form.save()
            messages.success(request, f"Categoría “{obj.nombre}” actualizada.")
            return redirect("editor:categorias_list")
        messages.error(request, "Revisá los errores del formulario.")
    else:
        form = CategoriaForm(instance=obj)
    return render(request, "editor/categoria_form.html", {"form": form, "is_edit": True, "obj": obj})


# ========= Subcategorías =========
@editor_required
def subcategorias_list(request):
    q = (request.GET.get("q") or "").strip()
    cat = (request.GET.get("cat") or "").strip()

    qs = Subcategoria.objects.select_related("categoria").all()
    if q:
        qs = qs.filter(
            Q(nombre__icontains=q)
            | Q(slug__icontains=q)
            | Q(categoria__nombre__icontains=q)
        )
    if cat:
        qs = qs.filter(categoria_id=cat)

    categorias = Categoria.objects.only("id", "nombre").order_by("nombre")
    paginator = Paginator(qs.order_by("categoria__nombre", "nombre"), 24)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "editor/subcategorias_list.html",
        {"page_obj": page_obj, "categorias": categorias, "cat": cat, "q": q},
    )


@editor_required
def subcategoria_create(request):
    if request.method == "POST":
        form = SubcategoriaForm(request.POST)
        if form.is_valid():
            obj = form.save()
            messages.success(request, f"Subcategoría “{obj.nombre}” creada.")
            return redirect("editor:subcategorias_list")
        messages.error(request, "Revisá los errores del formulario.")
    else:
        form = SubcategoriaForm()
    return render(request, "editor/subcategorias_form.html", {"form": form, "is_edit": False})


@editor_required
def subcategoria_edit(request, pk: int):
    obj = get_object_or_404(Subcategoria, pk=pk)
    if request.method == "POST":
        form = SubcategoriaForm(request.POST, instance=obj)
        if form.is_valid():
            obj = form.save()
            messages.success(request, f"Subcategoría “{obj.nombre}” actualizada.")
            return redirect("editor:subcategorias_list")
        messages.error(request, "Revisá los errores del formulario.")
    else:
        form = SubcategoriaForm(instance=obj)
    return render(request, "editor/subcategorias_form.html", {"form": form, "is_edit": True})


# ========= Anuncios (Moderación) =========
@editor_required
def anuncios_list(request):
    q = (request.GET.get("q") or "").strip()
    cat = (request.GET.get("categoria") or "").strip()
    activo = request.GET.get("activo")
    destacado = request.GET.get("destacado")
    vendedor = (request.GET.get("vendedor") or "").strip()

    qs = (
        Anuncio.objects.select_related("categoria", "subcategoria", "vendedor")
        .all()
        .order_by("-creado")
    )

    if q:
        qs = qs.filter(
            Q(titulo__icontains=q)
            | Q(descripcion__icontains=q)
            | Q(slug__icontains=q)
        )
    if cat:
        qs = qs.filter(categoria_id=cat)
    if activo == "1":
        qs = qs.filter(activo=True)
    elif activo == "0":
        qs = qs.filter(activo=False)
    if destacado == "1":
        qs = qs.filter(es_destacado=True)
    elif destacado == "0":
        qs = qs.filter(es_destacado=False)
    if vendedor:
        qs = qs.filter(vendedor__username__icontains=vendedor)

    paginator = Paginator(qs, 24)
    page_obj = paginator.get_page(request.GET.get("page"))

    categorias = Categoria.objects.only("id", "nombre").order_by("nombre")
    ctx = {
        "page_obj": page_obj,
        "categorias": categorias,
        "q": q,
        "cat": cat,
        "activo": activo,
        "destacado": destacado,
        "vendedor": vendedor,
    }
    return render(request, "editor/anuncios_list.html", ctx)


def _redirect_next(request, fallback_name: str):
    nxt = request.POST.get("next") or request.GET.get("next")
    return redirect(nxt or fallback_name)


@editor_required
@require_POST
def anuncio_toggle_activo(request, pk: int):
    obj = get_object_or_404(Anuncio, pk=pk)
    obj.activo = not bool(obj.activo)
    obj.save(update_fields=["activo"])
    messages.success(request, f"Anuncio “{obj.titulo}” {'activado' if obj.activo else 'desactivado'}.")
    return _redirect_next(request, "editor:anuncios_list")


@editor_required
@require_POST
def anuncio_toggle_destacado(request, pk: int):
    obj = get_object_or_404(Anuncio, pk=pk)
    obj.es_destacado = not bool(obj.es_destacado)
    obj.save(update_fields=["es_destacado"])
    messages.success(
        request,
        f"Anuncio “{obj.titulo}” marcado como {'destacado' if obj.es_destacado else 'no destacado'}.",
    )
    return _redirect_next(request, "editor:anuncios_list")


@editor_required
@require_POST
def anuncio_aprobar(request, pk: int):
    """Setea estado de moderación = aprobado."""
    obj = get_object_or_404(Anuncio, pk=pk)
    obj.estado = "aprobado"
    obj.moderado_por = request.user
    obj.moderado_en = timezone.now()
    obj.motivo_rechazo = ""
    obj.save(update_fields=["estado", "moderado_por", "moderado_en", "motivo_rechazo"])
    messages.success(request, f"Anuncio “{obj.titulo}” aprobado.")
    return _redirect_next(request, "editor:anuncios_list")


@editor_required
@require_POST
def anuncio_rechazar(request, pk: int):
    obj = get_object_or_404(Anuncio, pk=pk)
    motivo = (request.POST.get("motivo") or "").strip()
    if not motivo:
        messages.error(request, "Debés indicar un motivo de rechazo.")
        return _redirect_next(request, "editor:anuncios_list")
    obj.estado = "rechazado"
    obj.moderado_por = request.user
    obj.moderado_en = timezone.now()
    obj.motivo_rechazo = motivo[:500]
    obj.save(update_fields=["estado", "moderado_por", "moderado_en", "motivo_rechazo"])
    messages.warning(request, f"Anuncio “{obj.titulo}” rechazado.")
    return _redirect_next(request, "editor:anuncios_list")


# ========= Suscripciones =========
@editor_required
def subs_list(request):
    q = (request.GET.get("q") or "").strip()
    plan = (request.GET.get("plan") or "").strip().upper()
    estado = (request.GET.get("estado") or "").strip()  # "activa" | "inactiva" | ""

    qs = (
        Subscription.objects.select_related("user", "activated_by")
        .all()
        .order_by("-created")
    )
    if q:
        qs = qs.filter(Q(user__username__icontains=q) | Q(notes__icontains=q))
    if plan in ("BASIC", "PREMIUM"):
        qs = qs.filter(plan=plan)
    if estado == "activa":
        qs = qs.filter(is_active=True)
    elif estado == "inactiva":
        qs = qs.filter(is_active=False)

    paginator = Paginator(qs, 30)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "editor/subs_list.html",
        {"page_obj": page_obj, "q": q, "plan": plan, "estado": estado},
    )


@editor_required
def subs_create(request):
    if request.method == "POST":
        form = SubscriptionForm(request.POST)
        if form.is_valid():
            sub = form.save(commit=False)
            sub.activated_by = request.user
            sub.save()
            messages.success(request, f"Suscripción {sub.plan} creada para @{sub.user.username}.")
            return redirect("editor:subs_list")
        messages.error(request, "Revisá los errores del formulario.")
    else:
        form = SubscriptionForm()
    return render(request, "editor/subs_form.html", {"form": form, "is_edit": False})


@editor_required
def subs_edit(request, pk: int):
    obj = get_object_or_404(Subscription, pk=pk)
    if request.method == "POST":
        form = SubscriptionForm(request.POST, instance=obj)
        if form.is_valid():
            sub = form.save(commit=False)
            if "is_active" in form.changed_data:
                sub.activated_by = request.user
            sub.save()
            messages.success(request, "Suscripción actualizada.")
            return redirect("editor:subs_list")
        messages.error(request, "Revisá los errores del formulario.")
    else:
        form = SubscriptionForm(instance=obj)
    return render(request, "editor/subs_form.html", {"form": form, "is_edit": True, "obj": obj})


@editor_required
@require_POST
def subs_toggle_active(request, pk: int):
    obj = get_object_or_404(Subscription, pk=pk)
    obj.is_active = not obj.is_active
    obj.activated_by = request.user
    # Guardado defensivo por si el modelo no tiene 'updated'
    update_fields = ["is_active", "activated_by"]
    if hasattr(obj, "updated"):
        update_fields.append("updated")
    obj.save(update_fields=update_fields)
    messages.success(request, f"Suscripción {'activada' if obj.is_active else 'desactivada'}.")
    nxt = request.POST.get("next") or request.GET.get("next") or "editor:subs_list"
    return redirect(nxt)
