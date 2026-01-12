# App1/views.py
from __future__ import annotations

import os
import re
import ast
import json
from datetime import time, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Optional, List, Dict, Iterable, Any, Tuple

from urllib.parse import urlencode, quote_plus
from django import forms
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import transaction
from django.db import models as dj_models
from django.db.models import Q, Count, Avg
from django.http import HttpResponse, JsonResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods
from django.utils import timezone
from django.apps import apps

from .forms import AnuncioForm, FiltroAnunciosForm, PerfilForm, RegistroForm
from .models import (
    Anuncio,
    Categoria,
    Comentario,
    Cotizacion,
    Favorito,
    ImagenAnuncio,
    Perfil,
    Subcategoria,
    SearchAlert,
)
from .utils import get_latest_cotizaciones

# ⭐ Reputación (modelo)
from Reputacion.models import Review

# ⭐ PREMIUM service centralizado
from .services.subscriptions import user_has_active_premium

# Helpers externos (ya copiados)
from .utils.socials import normalize_url_or_handle

# ===== Pillow para validar imágenes =====
try:
    from PIL import Image, UnidentifiedImageError
    _PIL_OK = True
except Exception:
    Image = None
    UnidentifiedImageError = Exception
    _PIL_OK = False

_ALLOWED_IMAGE_MIME = {"image/jpeg", "image/png", "image/webp", "image/gif"}
_ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


# =========================
# Helpers
# =========================
def _fav_ids_for(user) -> set[int]:
    if not getattr(user, "is_authenticated", False):
        return set()
    return set(Favorito.objects.filter(user=user).values_list("anuncio_id", flat=True))


def _q_or_none(s: Optional[str]) -> Optional[str]:
    if s is None:
        return None
    s = str(s).strip()
    return s or None


def _safe_div(n: Optional[Decimal], d: Optional[Decimal]) -> Optional[Decimal]:
    if not n or not d or d == 0:
        return None
    try:
        return (Decimal(n) / Decimal(d)).quantize(Decimal("0.01"))
    except Exception:
        return None


def _safe_mul(n: Optional[Decimal], m: Optional[Decimal]) -> Optional[Decimal]:
    if not n or not m:
        return None
    try:
        return (Decimal(n) * Decimal(m)).quantize(Decimal("0.01"))
    except Exception:
        return None


def _file_size_ok(django_file, max_mb: int) -> bool:
    if not django_file or not getattr(django_file, "size", None):
        return True
    return django_file.size <= max_mb * 1024 * 1024


def _is_image_file(django_file, *, max_megapixels: int = 36, lenient: bool = True) -> bool:
    if not django_file:
        return False

    ctype = str(getattr(django_file, "content_type", "") or "")
    name = str(getattr(django_file, "name", "") or "")
    ext = os.path.splitext(name)[1].lower()
    base_check = (ctype in _ALLOWED_IMAGE_MIME) or (ext in _ALLOWED_EXTS)
    if not _PIL_OK:
        return base_check if (base_check or lenient) else False

    pos = None
    try:
        if hasattr(django_file, "tell"):
            try:
                pos = django_file.tell()
            except Exception:
                pos = None

        django_file.seek(0)
        with Image.open(django_file) as img:
            img.verify()

        django_file.seek(0)
        with Image.open(django_file) as img:
            img.load()
            w, h = img.size or (0, 0)
            if max_megapixels and (w * h) > (max_megapixels * 1_000_000):
                return False

        return True

    except (UnidentifiedImageError, OSError, ValueError):
        return base_check if lenient else False
    finally:
        if pos is not None:
            try:
                django_file.seek(pos)
            except Exception:
                pass


def _ratings_context_for(vendedor):
    """
    Devuelve dict con promedio, cantidad y 3 últimas valoraciones.
    Soporta modelos con campo 'puntuacion' o 'puntaje' (fallback).
    """
    score_field = "puntaje" if hasattr(Review, "puntaje") else "puntuacion"

    agg = Review.objects.filter(vendedor=vendedor).aggregate(
        promedio=Avg(score_field),
        cantidad=Count("id"),
    )
    ultimas = (
        Review.objects.filter(vendedor=vendedor)
        .select_related("comprador", "anuncio")
        .order_by("-creado")[:3]
    )

    prom = agg["promedio"]
    return {
        "vendedor_promedio": round(float(prom), 2) if prom else None,
        "vendedor_cantidad": agg["cantidad"] or 0,
        "ultimas_valoraciones": ultimas,
    }


def _gather_galeria_files(request) -> List:
    files: List = []
    files.extend(request.FILES.getlist("galeria"))
    files.extend(request.FILES.getlist("galeria[]"))
    for key in request.FILES.keys():
        if key.startswith("galeria"):
            for f in request.FILES.getlist(key):
                if f not in files:
                    files.append(f)
    return files


def _wa_link(phone_raw: str, msg: str) -> str:
    """Construye un link wa.me con mensaje prellenado."""
    phone = "".join(ch for ch in (phone_raw or "") if ch.isdigit() or ch == "+").lstrip("+")
    return f"https://wa.me/{phone}?text={quote_plus(msg or '')}"


def _get_first_attr(obj, names: Iterable[str], default=None):
    for n in names:
        if hasattr(obj, n):
            val = getattr(obj, n)
            if val is not None and val != "":
                return val
    return default


def _split_csv_like(value: Optional[Any]) -> List[str]:
    """
    Acepta str ('a,b; c') o list/tuple(['a','b']) y devuelve lista limpia sin duplicados.
    """
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        parts = [str(x) for x in value]
    else:
        parts = re.split(r"[,\n;•]+", str(value))
    clean = [p.strip() for p in parts if p and str(p).strip()]
    seen = set()
    out: List[str] = []
    for s in clean:
        low = s.lower()
        if low not in seen:
            seen.add(low)
            out.append(s)
    return out


def _coerce_list(value: Any) -> List[str]:
    """Convierte texto JSON / CSV o list a lista de strings normalizada."""
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        return _split_csv_like(list(value))
    s = str(value).strip()
    if s.startswith("[") and s.endswith("]"):
        try:
            data = json.loads(s)
            return _split_csv_like(data if isinstance(data, list) else [])
        except Exception:
            pass
    # intento de dict/lista python -> json
    if (s.startswith("[") and "'" in s) or (s.startswith("{") and "'" in s):
        try:
            data = ast.literal_eval(s)
            if isinstance(data, list):
                return _split_csv_like(data)
        except Exception:
            pass
    return _split_csv_like(s)


# =========================
# Horarios (helpers fuertes)
# =========================
_DOW_KEYS = ["lun", "mar", "mie", "jue", "vie", "sab", "dom"]
# ➕ NUEVO: etiquetas ordenadas Lun→Dom para el template (usadas en vendedor.html)
_WEEK_LABELS: List[Tuple[str, str]] = [
    ("lun", "Lunes"),
    ("mar", "Martes"),
    ("mie", "Miércoles"),
    ("jue", "Jueves"),
    ("vie", "Viernes"),
    ("sab", "Sábado"),
    ("dom", "Domingo"),
]

def _today_key(dt) -> str:
    # Monday=0 ... Sunday=6  -> lun..dom
    idx = timezone.localtime(dt).weekday()
    return _DOW_KEYS[idx]

def _to_time_obj(v: Any) -> Optional[time]:
    if v is None or v == "":
        return None
    if isinstance(v, time):
        return v
    s = str(v).strip()
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?$", s)
    if not m:
        return None
    h = int(m.group(1))
    mnt = int(m.group(2) or "0")
    h = max(0, min(23, h))
    mnt = max(0, min(59, mnt))
    return time(h, mnt)

def _serialize_horarios(table: Dict[str, List[tuple[time, time]]]) -> str:
    """Dict interno -> JSON normalizado para el form/JS."""
    out = {k: [[a.strftime("%H:%M"), b.strftime("%H:%M")] for (a, b) in (table.get(k) or [])] for k in _DOW_KEYS}
    return json.dumps(out, ensure_ascii=False)

def _parse_horarios(raw: Optional[Any]) -> Dict[str, List[tuple[time, time]]]:
    """
    Devuelve dict {'lun': [(start, end), ...], ...}
    Acepta:
      - dict JSON (ya parseado) o string JSON
      - texto 'lun=9-13,16-20; mar=9-13; sab=10-14' (con rangos 'lun-vie')
      - '24h', '24hs', '24horas'
      - listas [['09:00','13:00']] o ['09:00-13:00']
      - tolerante a tildes y separadores (coma, punto y coma, saltos)
    Soporta rangos que cruzan medianoche (20:00-02:00): se guardan tal cual;
    la evaluación de "abierto ahora" se encarga de interpretarlos.
    """
    result: Dict[str, List[tuple[time, time]]] = {k: [] for k in _DOW_KEYS}
    if not raw:
        return result

    # dict ya parseado
    if isinstance(raw, dict):
        for k, arr in (raw or {}).items():
            k2 = str(k).strip().lower()[:3]
            if k2 not in result:
                continue
            if not isinstance(arr, list):
                continue
            parsed: List[tuple[time, time]] = []
            for rng in arr:
                if isinstance(rng, (list, tuple)) and len(rng) >= 2:
                    t1 = _to_time_obj(rng[0]); t2 = _to_time_obj(rng[1])
                else:
                    m = re.match(r"^\s*(\d{1,2})(?::(\d{2}))?\s*-\s*(\d{1,2})(?::(\d{2}))?\s*$", str(rng))
                    if not m:
                        continue
                    t1 = time(int(m.group(1)), int(m.group(2) or "0"))
                    t2 = time(int(m.group(3)), int(m.group(4) or "0"))
                if t1 and t2:
                    parsed.append((t1, t2))
            result[k2] = parsed
        return result

    s = str(raw).strip()

    # JSON str
    if s.startswith("{") and s.endswith("}"):
        try:
            data = json.loads(s)
            return _parse_horarios(data)
        except Exception:
            pass

    # 24h
    if s.lower().replace(" ", "") in ("24h", "24hs", "24horas"):
        for k in result:
            result[k] = [(time(0, 0), time(23, 59))]
        return result

    # Texto tipo 'lun=9-13,16-20; mar=9-13; sab=cerrado; lun-vie=8-18'
    chunks = re.split(r"[;\n]+", s)
    for ch in chunks:
        ch = ch.strip()
        if not ch or "=" not in ch:
            continue
        left, right = ch.split("=", 1)
        left = left.strip().lower()
        left = (
            left.replace("á", "a").replace("é", "e").replace("í", "i")
                .replace("ó", "o").replace("ú", "u")
        )
        right = right.strip().lower()

        # Expandir 'lun-vie' y combinaciones separadas por coma
        days: List[str] = []
        for part in left.split(","):
            part = part.strip()
            if "-" in part:
                a, b = part.split("-", 1)
                a = a.strip()[:3]; b = b.strip()[:3]
                if a in _DOW_KEYS and b in _DOW_KEYS:
                    ai, bi = _DOW_KEYS.index(a), _DOW_KEYS.index(b)
                    if ai <= bi:
                        days.extend(_DOW_KEYS[ai:bi+1])
                    else:
                        days.extend(_DOW_KEYS[ai:] + _DOW_KEYS[:bi+1])
            else:
                k = part[:3]
                if k in _DOW_KEYS:
                    days.append(k)

        if right in ("cerrado", "c", "x", "-", "0"):
            for d in days:
                result[d] = []
            continue

        parts = re.split(r"[,\u2022]+", right)  # coma o viñeta •
        parsed: List[tuple[time, time]] = []
        for rng in parts:
            m = re.match(r"^\s*(\d{1,2})(?::(\d{2}))?\s*-\s*(\d{1,2})(?::(\d{2}))?\s*$", rng)
            if not m:
                continue
            h1, m1 = int(m.group(1)), int(m.group(2) or "0")
            h2, m2 = int(m.group(3)), int(m.group(4) or "0")
            parsed.append((time(h1, m1), time(h2, m2)))

        for d in days:
            result[d] = parsed
    return result

# --- Nueva lógica PRO: timeline + estado abierto/cerrado + JSON-LD ---

def _local_now():
    return timezone.localtime(timezone.now())

def _combine(dt_date: datetime, t: time, tz) -> datetime:
    return datetime(dt_date.year, dt_date.month, dt_date.day, t.hour, t.minute, tzinfo=tz)

def _build_segments(table: Dict[str, List[Tuple[time, time]]], base_dt: datetime) -> List[Tuple[datetime, datetime]]:
    """
    Construye segmentos [inicio, fin] para una ventana desde ayer hasta +7 días.
    Maneja overnight (a>b) haciendo fin en el día siguiente.
    """
    tz = base_dt.tzinfo
    segments: List[Tuple[datetime, datetime]] = []
    # comenzamos ayer para captar “colas” nocturnas que siguen hoy
    start_day = base_dt.date() - timedelta(days=1)
    for offset in range(0, 9):  # ayer..+7
        day = start_day + timedelta(days=offset)
        day_dt = datetime(day.year, day.month, day.day, tzinfo=tz)
        dow = _DOW_KEYS[timezone.localtime(day_dt).weekday()]
        ranges = table.get(dow, []) or []
        for a, b in ranges:
            a_dt = _combine(day_dt, a, tz)
            if a <= b:
                b_dt = _combine(day_dt, b, tz)
            else:
                # overnight: fin al día siguiente
                b_dt = _combine(day_dt + timedelta(days=1), b, tz)
            segments.append((a_dt, b_dt))
    segments.sort(key=lambda x: x[0])
    return segments

def _format_hhmm(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    return timezone.localtime(dt).strftime("%H:%M")

def _day_label(d: datetime, base: datetime) -> str:
    d0 = base.date()
    d1 = d.date()
    if d1 == d0:
        return "hoy"
    if d1 == d0 + timedelta(days=1):
        return "mañana"
    # nombre de día (lunes..domingo)
    names = ["lunes","martes","miércoles","jueves","viernes","sábado","domingo"]
    return names[d.weekday()]

def build_opening_status(horarios_raw: Any) -> Dict[str, Any]:
    """
    Resultado para el template:
    {
      is_open: bool,
      has_schedule: bool,
      label: "Abierto"|"Cerrado"|"Sin horarios",
      detail: "Cierra a HH:MM" | "Abre mañana HH:MM" | "...",
      closes_at_iso: "...",     # si está abierto
      closes_at_hhmm: "18:00",  # idem
      next_open_iso: "...",     # si está cerrado
      next_open_hhmm: "09:00",
      today_ranges: [["09:00","13:00"],["16:00","20:00"]],
      week_ranges: {"lun":[...],...},
      schema: [...],            # openingHoursSpecification
    }
    """
    now = _local_now()
    tz = now.tzinfo
    table = _parse_horarios(horarios_raw)  # {'lun':[(t,t)],...}
    has_schedule = any(len(v or []) for v in table.values())
    if not has_schedule:
        return {
            "is_open": False, "has_schedule": False, "label": "Sin horarios",
            "detail": "Sin horarios publicados",
            "closes_at_iso": None, "closes_at_hhmm": None,
            "next_open_iso": None, "next_open_hhmm": None,
            "today_ranges": [], "week_ranges": {k: [] for k in _DOW_KEYS},
            "schema": []
        }

    # 1) Segmentos
    segments = _build_segments(table, now)

    # 2) Estado actual
    curr_seg = None
    for a_dt, b_dt in segments:
        if a_dt <= now <= b_dt:
            curr_seg = (a_dt, b_dt)
            break

    is_open = curr_seg is not None
    closes_iso = closes_hhmm = None
    next_iso = next_hhmm = None
    detail = ""

    if is_open:
        _, b = curr_seg
        closes_iso = b.isoformat()
        closes_hhmm = _format_hhmm(b)
        detail = f"Cierra a las {closes_hhmm}"
    else:
        # buscar próxima apertura
        nxt = None
        for a_dt, _ in segments:
            if a_dt > now:
                nxt = a_dt
                break
        if nxt:
            next_iso = nxt.isoformat()
            next_hhmm = _format_hhmm(nxt)
            when = _day_label(nxt, now)
            if when == "hoy":
                detail = f"Abre a las {next_hhmm}"
            else:
                detail = f"Abre {when} {next_hhmm}"
        else:
            detail = "Cerrado (sin próxima apertura)"

    # 3) Hoy/semana como strings para UI
    today_key = _today_key(now)
    def _pack(ranges: List[tuple[time, time]]) -> List[List[str]]:
        return [[a.strftime("%H:%M"), b.strftime("%H:%M")] for a, b in (ranges or [])]
    week_ranges = {k: _pack(table.get(k, [])) for k in _DOW_KEYS}
    today_ranges = week_ranges.get(today_key, [])

    # 4) JSON-LD openingHoursSpecification (maneja overnight)
    def _schema_for() -> List[Dict[str, str]]:
        name_map = {
            "lun":"Monday","mar":"Tuesday","mie":"Wednesday","jue":"Thursday",
            "vie":"Friday","sab":"Saturday","dom":"Sunday"
        }
        out = []
        for k in _DOW_KEYS:
            for a, b in (table.get(k, []) or []):
                if a <= b:
                    out.append({"@type":"OpeningHoursSpecification","dayOfWeek":name_map[k],
                                "opens":a.strftime("%H:%M"),"closes":b.strftime("%H:%M")})
                else:
                    out.append({"@type":"OpeningHoursSpecification","dayOfWeek":name_map[k],
                                "opens":a.strftime("%H:%M"),"closes":"23:59"})
                    next_idx = (_DOW_KEYS.index(k)+1) % 7
                    next_k = _DOW_KEYS[next_idx]
                    out.append({"@type":"OpeningHoursSpecification","dayOfWeek":name_map[next_k],
                                "opens":"00:00","closes":b.strftime("%H:%M")})
        return out

    schema_specs = _schema_for()

    return {
        "is_open": is_open,
        "has_schedule": True,
        "label": "Abierto" if is_open else "Cerrado",
        "detail": detail,
        "closes_at_iso": closes_iso,
        "closes_at_hhmm": closes_hhmm,
        "next_open_iso": next_iso,
        "next_open_hhmm": next_hhmm,
        "today_ranges": today_ranges,
        "week_ranges": week_ranges,
        "schema": schema_specs,
    }

def _is_open_now(horarios_raw: Optional[Any]) -> bool:
    """
    True si está abierto ahora. Soporta rangos que cruzan medianoche.
    """
    try:
        status = build_opening_status(horarios_raw)
        return bool(status.get("is_open"))
    except Exception:
        return False


def _user_is_premium(user: User) -> bool:
    """
    Wrapper robusto: intenta llamar al service con user o con user_id.
    Si falla, cae a un check directo en el modelo Subscription (si existe).
    """
    try:
        # Caso 1: firma user
        return bool(user_has_active_premium(user))
    except TypeError:
        # Caso 2: firma user_id
        try:
            return bool(user_has_active_premium(getattr(user, "id", None)))
        except Exception:
            pass
    except Exception:
        pass

    # Fallback por modelo (si está instalado)
    try:
        Subscription = apps.get_model("App1", "Subscription")
        if not Subscription:
            return False
        now = timezone.now()
        return Subscription.objects.filter(
            user=user, plan="PREMIUM", is_active=True,
            starts_at__lte=now
        ).filter(
            Q(ends_at__isnull=True) | Q(ends_at__gte=now)
        ).exists()
    except Exception:
        return False


# =========================
# Home + listados
# =========================
def home(request):
    categorias = Categoria.objects.all().order_by("nombre")

    qs = (
        Anuncio.objects.filter(activo=True)
        .select_related("categoria", "subcategoria", "vendedor")
        .order_by("-creado")
    )

    form = FiltroAnunciosForm(request.GET or None)
    if form.is_valid():
        q = form.cleaned_data.get("q")
        categoria = form.cleaned_data.get("categoria")
        precio_min = form.cleaned_data.get("precio_min")
        precio_max = form.cleaned_data.get("precio_max")
        orden = form.cleaned_data.get("orden") or "recientes"

        if q:
            qs = qs.filter(Q(titulo__icontains=q) | Q(descripcion__icontains=q))
        if categoria:
            qs = qs.filter(categoria=categoria)
        if precio_min is not None:
            qs = qs.filter(precio__gte=precio_min)
        if precio_max is not None:
            qs = qs.filter(precio__lte=precio_max)

        if orden == "precio_menor":
            qs = qs.order_by("precio", "-creado")
        elif orden == "precio_mayor":
            qs = qs.order_by("-precio", "-creado")
        else:
            qs = qs.order_by("-creado")

    destacados_qs = (
        Anuncio.objects.filter(es_destacado=True, activo=True)
        .select_related("vendedor", "categoria", "subcategoria")
        .prefetch_related("imagenes")
        .order_by("-creado")
    )
    destacados = list(destacados_qs[:6])

    fav_ids = _fav_ids_for(request.user)

    paginator = Paginator(qs, 12)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    for obj in page_obj.object_list:
        obj.is_fav = obj.id in fav_ids
    for d in destacados:
        d.is_fav = d.id in fav_ids

    return render(
        request,
        "home.html",
        {
            "categorias": categorias,
            "anuncios": page_obj,
            "form_filtros": form,
            "featured_products": destacados,
        },
    )


def categorias_index(request):
    categorias = (
        Categoria.objects.annotate(
            total=Count("anuncios", filter=Q(anuncios__activo=True))
        )
        .prefetch_related("subcategorias")
        .order_by("nombre")
    )
    for c in categorias:
        c.bi_icon = "bi-grid-3x3-gap"
    return render(request, "categorias.html", {"categorias": categorias})


def anuncios_por_categoria(request, cat_id: int):
    categoria = get_object_or_404(Categoria, pk=cat_id)
    sub_id = _q_or_none(request.GET.get("sub"))

    qs = (
        Anuncio.objects.filter(activo=True, categoria=categoria)
        .select_related("categoria", "subcategoria", "vendedor")
        .order_by("-creado")
    )
    if sub_id and str(sub_id).isdigit():
        qs = qs.filter(subcategoria_id=int(sub_id))

    fav_ids = _fav_ids_for(request.user)
    for obj in qs:
        obj.is_fav = obj.id in fav_ids

    subcategorias = categoria.subcategorias.all().order_by("nombre")

    return render(
        request,
        "categoria.html",
        {
            "categoria": categoria,
            "anuncios": qs,
            "subcategorias": subcategorias,
            "active_sub": int(sub_id) if sub_id and str(sub_id).isdigit() else None,
        },
    )


def destacados(request):
    order = (request.GET.get("order") or "").strip().lower()

    productos_destacados = (
        Anuncio.objects.filter(es_destacado=True, activo=True)
        .select_related("vendedor", "categoria", "subcategoria")
        .prefetch_related("imagenes")
    )

    if order == "vistas":
        productos_destacados = productos_destacados.order_by("-vistas", "-creado")
    else:
        productos_destacados = productos_destacados.order_by("-creado")

    paginator = Paginator(productos_destacados, 12)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    fav_ids = _fav_ids_for(request.user)
    for obj in page_obj.object_list:
        obj.is_fav = obj.id in fav_ids

    context = {
        "productos_destacados": page_obj,
        "title": "Productos Destacados",
    }
    return render(request, "destacados.html", context)


@require_GET
def ajax_subcategorias(request):
    cat_id = request.GET.get("cat_id")
    results = []
    if cat_id and str(cat_id).isdigit():
        qs = Subcategoria.objects.filter(categoria_id=int(cat_id)).order_by("nombre")
        results = list(qs.values("id", "nombre"))
    return JsonResponse({"results": results})


# =========================
# Detalle
# =========================
def detalle_anuncio(request, slug: str):
    anuncio = get_object_or_404(
        Anuncio.objects.select_related("categoria", "subcategoria", "vendedor"),
        slug=slug,
        activo=True,
    )
    if slug != anuncio.slug:
        return redirect(anuncio.get_absolute_url(), permanent=True)

    anuncio.is_fav = (
        request.user.is_authenticated
        and Favorito.objects.filter(user=request.user, anuncio=anuncio).exists()
    )

    cot = get_latest_cotizaciones(Cotizacion)
    usd_oficial = cot.get("oficial")
    usd_blue = cot.get("blue")

    conv_usd_oficial = conv_usd_blue = None
    conv_ars_oficial = conv_ars_blue = None
    if anuncio.moneda == "ARS":
        conv_usd_oficial = _safe_div(anuncio.precio, usd_oficial)
        conv_usd_blue = _safe_div(anuncio.precio, usd_blue)
    elif anuncio.moneda == "USD":
        conv_ars_oficial = _safe_mul(anuncio.precio, usd_oficial)
        conv_ars_blue = _safe_mul(anuncio.precio, usd_blue)

    comentarios = (
        Comentario.objects.filter(anuncio=anuncio, activo=True)
        .select_related("autor")
        .order_by("-creado")
    )

    context = {
        "anuncio": anuncio,
        "usd_oficial": usd_oficial,
        "usd_blue": usd_blue,
        "cotiz_fecha": cot.get("fecha"),
        "conv_usd_oficial": conv_usd_oficial,
        "conv_usd_blue": conv_usd_blue,
        "conv_ars_oficial": conv_ars_oficial,
        "conv_ars_blue": conv_ars_blue,
        "comentarios": comentarios,
    }

    if anuncio.vendedor:
        context.update(_ratings_context_for(anuncio.vendedor))

    return render(request, "detalle.html", context)


def detalle_por_id(request, pk: int):
    anuncio = get_object_or_404(Anuncio, pk=pk, activo=True)
    return redirect(anuncio.get_absolute_url(), permanent=True)


# =========================
# Publicar / Editar
# =========================
@login_required
def publicar_anuncio(request):
    if request.method == "POST":
        form = AnuncioForm(request.POST, request.FILES)
        galeria = _gather_galeria_files(request)

        if form.is_valid():
            MAX_FILES = 10
            MAX_MB = 8

            if len(galeria) > MAX_FILES:
                messages.error(request, f"Para la galería, podés subir hasta {MAX_FILES} imágenes.")
                return render(request, "anuncio_form.html", {"form": form, "edit_mode": False})

            galeria_warnings = []

            try:
                with transaction.atomic():
                    anuncio = form.save(commit=False)
                    anuncio.vendedor = request.user
                    anuncio.activo = True

                    if request.user.is_staff:
                        anuncio.es_destacado = bool(request.POST.get("es_destacado"))

                    anuncio.save()
                    anuncio.refresh_from_db()

                    for f in galeria:
                        if not _file_size_ok(f, MAX_MB):
                            galeria_warnings.append(f"'{f.name}' supera {MAX_MB} MB y no se guardó.")
                            continue

                        if not _is_image_file(f):
                            galeria_warnings.append(f"'{f.name}' no es una imagen válida y no se guardó.")
                            continue

                        try:
                            ImagenAnuncio.objects.create(anuncio=anuncio, imagen=f)
                        except ValidationError as ve:
                            galeria_warnings.append(f"'{f.name}' error de validación: {ve}. No se guardó.")
                        except Exception as e:
                            galeria_warnings.append(f"'{f.name}' error inesperado: {e}. No se guardó.")

                if galeria_warnings:
                    for warning_msg in galeria_warnings:
                        messages.warning(request, warning_msg)
                    messages.success(request, "Anuncio publicado (algunas imágenes de galería no se cargaron correctamente).")
                else:
                    messages.success(request, "Anuncio publicado correctamente.")

                return redirect("App1:detalle", slug=anuncio.slug)

            except ValidationError as ve:
                error_message = f"Error al procesar el anuncio o su portada: {ve}"
                if hasattr(ve, 'message_dict'):
                    if 'portada' in ve.message_dict:
                        error_message = f"Error con la portada: {ve.message_dict['portada'][0]}"
                    else:
                        error_message = str(ve.message_dict)
                messages.error(request, error_message)
                return render(request, "anuncio_form.html", {"form": form, "edit_mode": False})

            except Exception as e:
                messages.error(request, f"Ocurrió un error inesperado al guardar el anuncio: {e}")
                return render(request, "anuncio_form.html", {"form": form, "edit_mode": False})

        else:
            messages.error(request, "Por favor, corrige los errores en el formulario.")
            return render(request, "anuncio_form.html", {"form": form, "edit_mode": False})

    form = AnuncioForm()
    return render(request, "anuncio_form.html", {"form": form, "edit_mode": False})


@login_required
def editar_anuncio(request, slug: str):
    anuncio = get_object_or_404(Anuncio, slug=slug)
    if anuncio.vendedor != request.user and not request.user.is_staff:
        raise PermissionDenied("No podés editar este anuncio.")

    if request.method == "POST":
        form = AnuncioForm(request.POST, request.FILES, instance=anuncio)
        galeria = _gather_galeria_files(request)

        if form.is_valid():
            MAX_MB = 8
            bad_files = []

            try:
                with transaction.atomic():
                    anuncio = form.save(commit=False)

                    if request.user.is_staff:
                        anuncio.es_destacado = bool(request.POST.get("es_destacado"))

                    anuncio.save()
                    anuncio.refresh_from_db()

                    for f in galeria:
                        if not _file_size_ok(f, MAX_MB):
                            bad_files.append(f"'{f.name}' supera {MAX_MB} MB y no se guardó.")
                            continue

                        if not _is_image_file(f):
                            bad_files.append(f"'{f.name}' no es una imagen válida y no se guardó.")
                            continue

                        try:
                            ImagenAnuncio.objects.create(anuncio=anuncio, imagen=f)
                        except ValidationError as ve:
                            bad_files.append(f"'{f.name}' error de validación: {ve}. No se guardó.")
                        except Exception as e:
                            bad_files.append(f"'{f.name}' error inesperado: {e}. No se guardó.")

                if bad_files:
                    for msg in bad_files:
                        messages.warning(request, msg)
                    messages.success(request, "Cambios guardados (algunas imágenes de galería no se cargaron correctamente).")
                else:
                    messages.success(request, "Cambios guardados.")

                return redirect("App1:detalle", slug=anuncio.slug)

            except ValidationError as ve:
                error_message = f"Error al procesar el anuncio o su portada: {ve}"
                if hasattr(ve, 'message_dict'):
                    if 'portada' in ve.message_dict:
                        error_message = f"Error con la portada: {ve.message_dict['portada'][0]}"
                    else:
                        error_message = str(ve.message_dict)
                messages.error(request, error_message)
                return render(request, "anuncio_form.html", {"form": form, "edit_mode": True, "anuncio": anuncio})

            except Exception as e:
                messages.error(request, f"Ocurrió un error inesperado al guardar: {e}")
                return render(request, "anuncio_form.html", {"form": form, "edit_mode": True, "anuncio": anuncio})

        else:
            messages.error(request, "Por favor, corrige los errores en el formulario.")
            return render(
                request,
                "anuncio_form.html",
                {"form": form, "edit_mode": True, "anuncio": anuncio},
            )

    form = AnuncioForm(instance=anuncio)
    return render(
        request, "anuncio_form.html", {"form": form, "edit_mode": True, "anuncio": anuncio}
    )


# =========================
# Auth / Perfil / Vendedor
# =========================
def signup(request):
    if request.method == "POST":
        form = RegistroForm(request.POST)
        if form.is_valid():
            user = form.save()
            auth_login(request, user)
            messages.success(request, "Cuenta creada. ¡Bienvenido!")
            return redirect("App1:home")
    else:
        form = RegistroForm()
    return render(request, "registration/signup.html", {"form": form})


def vendedor_anuncios(request, username: str):
    """
    Vista del perfil público de un vendedor (dinámica por username).
    """
    vendedor = get_object_or_404(User, username=username)
    perfil: Optional[Perfil] = getattr(vendedor, "perfil", None)

    qs = (
        Anuncio.objects.filter(activo=True, vendedor=vendedor)
        .select_related("categoria", "subcategoria", "vendedor")
        .order_by("-creado")
    )
    paginator = Paginator(qs, 12)
    page = request.GET.get("page")
    page_obj = paginator.get_page(page)

    fav_ids = _fav_ids_for(request.user)
    for obj in page_obj.object_list:
        obj.is_fav = obj.id in fav_ids

    stats = {
        "total_publicaciones": qs.count(),
        "primera_publicacion": qs.last().creado if qs.exists() else None,
        "ultima_publicacion": qs.first().creado if qs.exists() else None,
    }

    score_field = "puntaje" if hasattr(Review, "puntaje") else "puntuacion"
    agg = Review.objects.filter(vendedor=vendedor).aggregate(
        promedio=Avg(score_field),
        cantidad=Count("id"),
    )
    vendedor_promedio = agg["promedio"] or 0
    vendedor_cantidad = agg["cantidad"] or 0

    ultimas_valoraciones = (
        Review.objects.filter(vendedor=vendedor)
        .select_related("comprador", "anuncio")
        .order_by("-creado")[:10]
    )

    ads_vendedor = (
        Anuncio.objects.filter(activo=True, vendedor=vendedor)
        .only("id", "titulo", "slug")
        .order_by("-creado")
    )

    ya_reviso_ids = set()
    if request.user.is_authenticated:
        ya_reviso_ids = set(
            Review.objects.filter(comprador=request.user, vendedor=vendedor)
            .values_list("anuncio_id", flat=True)
        )

    preselect_ad = None
    ad_param = request.GET.get("ad")
    if ad_param and ad_param.isdigit():
        preselect_ad = int(ad_param)

    # ✅ Premium / permisos con wrapper robusto
    vendedor_es_premium = _user_is_premium(vendedor)
    viewer_is_owner = request.user.is_authenticated and request.user == vendedor
    viewer_is_staff = request.user.is_authenticated and request.user.is_staff
    contact_visible = vendedor_es_premium or viewer_is_owner or viewer_is_staff

    # ✅ Datos de Perfil Pro (tolerante con nombres)
    horarios_raw = _get_first_attr(perfil, ["horario_json", "horarios"], "") if perfil else ""
    pagos_raw = _get_first_attr(perfil, ["pagos_json", "medios_pago", "medios_de_pago"], "") if perfil else ""
    servicios_raw = _get_first_attr(perfil, ["servicios_json", "servicios", "servicios_especialidades"], "") if perfil else ""
    zona_text = _get_first_attr(perfil, ["zona_text", "zona_cobertura"], "") if perfil else ""
    radio_km = _get_first_attr(perfil, ["radio_km", "radio"], 0) if perfil else 0
    politica = _get_first_attr(perfil, ["politica", "politica_cambios"], "") if perfil else ""

    # 👇 Estado de aperturas (pro)
    horario_status = build_opening_status(horarios_raw)
    open_now = horario_status["is_open"]

    pagos_list = _coerce_list(pagos_raw)
    servicios_list = _coerce_list(servicios_raw)

    cobertura_display = ""
    if zona_text or radio_km:
        cobertura_display = zona_text
        if radio_km and str(radio_km).strip() not in ("0", "", "None"):
            try:
                km = int(radio_km)
                if km > 0:
                    cobertura_display = (cobertura_display + (" • " if cobertura_display else "")) + f"radio {km} km"
            except Exception:
                pass

    # Redes + sameAs (normalizadas) + dict para el template
    redes_raw = {
        "website": _get_first_attr(perfil, ["sitio_web", "website"], "") if perfil else "",
        "instagram": _get_first_attr(perfil, ["instagram"], "") if perfil else "",
        "facebook": _get_first_attr(perfil, ["facebook"], "") if perfil else "",
        "tiktok": _get_first_attr(perfil, ["tiktok"], "") if perfil else "",
        "x_twitter": _get_first_attr(perfil, ["x_twitter", "twitter"], "") if perfil else "",
        "youtube": _get_first_attr(perfil, ["youtube"], "") if perfil else "",
        "linkedin": _get_first_attr(perfil, ["linkedin"], "") if perfil else "",
        "telegram": _get_first_attr(perfil, ["telegram"], "") if perfil else "",
    }

    social_links: Dict[str, str] = {}

    # Normalizar website -> 'web' (como espera el template)
    web_val = (redes_raw.get("website") or "").strip()
    if web_val:
        if not re.match(r"^https?://", web_val, flags=re.I):
            web_val = "https://" + web_val
        web_val = re.sub(r"^http://", "https://", web_val, flags=re.I)
        social_links["web"] = web_val

    # Normalizar redes
    for key in ("instagram", "facebook", "tiktok", "x_twitter", "youtube", "linkedin", "telegram"):
        raw = (redes_raw.get(key) or "").strip()
        if not raw:
            continue
        url = normalize_url_or_handle(key, raw)
        if url:
            social_links[key] = url

    # sameAs para JSON-LD (sin repetir el sitio web principal)
    same_as: List[str] = [u for k, u in social_links.items() if k != "web"]

    # Verificaciones (nombres tolerantes)
    verifs: Dict[str, bool] = {
        "email": bool(_get_first_attr(perfil, ["email_ok", "email_verificado", "mostrar_email"], False)) if perfil else False,
        "phone": bool(_get_first_attr(perfil, ["phone_ok", "telefono_verificado"], False)) if perfil else False,
        "doc": bool(_get_first_attr(perfil, ["doc_ok", "documentacion_verificada"], False)) if perfil else False,
    }

    # CTA WhatsApp
    cta_label = _get_first_attr(perfil, ["cta_label"], "") if perfil else ""
    cta_msg = _get_first_attr(perfil, ["cta_preset_msg"], "") if perfil else ""
    telefono = _get_first_attr(perfil, ["telefono"], "") if perfil else ""
    cta_href = ""
    if telefono and contact_visible:
        preset = cta_msg or f"Hola, vi tu perfil en Publicalo: {request.build_absolute_uri()}"
        cta_href = _wa_link(telefono, preset)

    # Perfil score sencillo
    def _bool(v) -> bool:
        return bool(v and str(v).strip())

    completeness_flags = [
        _bool(_get_first_attr(perfil, ["alias"], "")),
        bool(perfil and getattr(perfil, "avatar", None)),
        len(str(_get_first_attr(perfil, ["bio"], ""))) >= 10,
        _bool(_get_first_attr(perfil, ["ciudad"], "")),
        _bool(_get_first_attr(perfil, ["provincia"], "")),
        _bool(_get_first_attr(perfil, ["pais"], "")),
        _bool(telefono),
        _bool(redes_raw.get("website")),
        len(pagos_list) > 0,
        len(servicios_list) > 0,
        _bool(zona_text) or int(radio_km or 0) > 0,
        _bool(horarios_raw),
        any(_bool(v) for k, v in redes_raw.items() if k != "website"),
    ]
    perfil_score = round(100 * sum(1 for f in completeness_flags if f) / max(1, len(completeness_flags)))

    # Compat: atributos en perfil para templates que lean desde ahí
    if perfil:
        try:
            setattr(perfil, "abierto_ahora", open_now)
            setattr(perfil, "cobertura_display", cobertura_display)
            setattr(perfil, "same_as", same_as)
            setattr(perfil, "profile_score", perfil_score)
            setattr(perfil, "social_links", social_links)   # 👈 keys exactas que usa el template
            # estas dos garantizan que el template pueda iterar (aunque en DB vinieran como string)
            setattr(perfil, "pagos_json", pagos_list)
            setattr(perfil, "servicios_json", servicios_list)
        except Exception:
            pass

    # ✅ Display name único para la UI (prioriza alias)
    full_name = f"{vendedor.first_name} {vendedor.last_name}".strip()
    alias = str(getattr(perfil, "alias", "") or "").strip() if perfil else ""
    display_name = (alias or full_name or vendedor.username).strip()

    context = {
        "vendedor": vendedor,
        "perfil": perfil,
        "anuncios": page_obj,
        "stats": stats,

        # Valoraciones
        "vendedor_promedio": round(vendedor_promedio, 2) if vendedor_promedio else None,
        "vendedor_cantidad": vendedor_cantidad,
        "ultimas_valoraciones": ultimas_valoraciones,
        "ads_vendedor": ads_vendedor,
        "ya_reviso_ids": ya_reviso_ids,
        "preselect_ad": preselect_ad,
        "can_review": request.user.is_authenticated and request.user != vendedor,

        # Premium / permisos
        "vendedor_es_premium": vendedor_es_premium,
        "viewer_is_owner": viewer_is_owner,
        "viewer_is_staff": viewer_is_staff,
        "contact_visible": contact_visible,

        # Perfil Pro
        "perfil_open_now": open_now,
        "perfil_pagos": pagos_list,
        "perfil_servicios": servicios_list,
        "perfil_cobertura": cobertura_display,
        "perfil_same_as": same_as,
        "perfil_score": perfil_score,
        "perfil_verifs": verifs,
        "perfil_politica": politica,
        "perfil_cta_label": cta_label,
        "perfil_cta_href": cta_href,

        # Nuevo: estado de horarios + JSON-LD listo
        "horario_status": horario_status,
        "opening_hours_schema_json": json.dumps(horario_status["schema"], ensure_ascii=False),

        # 👇 NUEVO: etiquetas para “Ver horarios de la semana” (Lun→Dom)
        "week_labels": _WEEK_LABELS,

        # Compatibilidad con textos existentes (fallback)
        "open_state_text": f"Abierto ahora: {'Abierto' if open_now else 'Cerrado'}",

        # ✅ Display name para usar en el template
        "display_name": display_name,
    }
    return render(request, "vendedor.html", context)


# Alias por compatibilidad (si tus urls antiguas usan views.vendedor)
def vendedor(request, username: str):
    """Wrapper compat para asegurar que el nombre de vista 'vendedor' siga funcionando."""
    return vendedor_anuncios(request, username)


# =========================
# ⭐ Valoraciones — Páginas HTML
# =========================

class ReviewCreateForm(forms.Form):
    """Formulario HTML simple, independiente del modelo."""
    puntuacion = forms.IntegerField(
        min_value=1, max_value=5,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 5})
    )
    titulo = forms.CharField(
        max_length=120, required=False,
        widget=forms.TextInput(attrs={"class": "form-control"})
    )
    comentario = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4})
    )

def _score_field_name() -> str:
    return "puntaje" if hasattr(Review, "puntaje") else "puntuacion"

def valoraciones_lista(request, username: str):
    """Página HTML de lista de valoraciones de un vendedor."""
    vendedor = get_object_or_404(User, username=username)
    score_field = _score_field_name()

    qs = (Review.objects
          .filter(vendedor=vendedor)
          .select_related("comprador", "anuncio")
          .order_by("-creado"))

    agg = qs.aggregate(promedio=Avg(score_field), cantidad=Count("id"))
    promedio = agg["promedio"] or 0
    total = agg["cantidad"] or 0

    paginator = Paginator(qs, 10)
    page = request.GET.get("page")
    reviews = paginator.get_page(page)

    return render(request, "valoraciones/lista.html", {
        "vendedor": vendedor,
        "reviews": reviews,
        "promedio": promedio,
        "total": total,
    })

@login_required
def valoracion_form(request, username: str):
    """
    Página HTML para crear valoración.
    Requiere ?ad=<id> para vincular a un anuncio específico (usado por la plantilla).
    """
    vendedor = get_object_or_404(User, username=username)
    if vendedor == request.user:
        messages.error(request, "No podés valorarte a vos mismo.")
        return redirect("App1:vendedor", username=vendedor.username)

    ad_param = request.GET.get("ad") or request.GET.get("anuncio")
    if not ad_param or not str(ad_param).isdigit():
        messages.error(request, "Falta seleccionar el anuncio a valorar.")
        return redirect("App1:vendedor", username=vendedor.username)

    anuncio = get_object_or_404(Anuncio, pk=int(ad_param))

    # Evitar duplicados por comprador/vendedor/anuncio
    already = Review.objects.filter(comprador=request.user, vendedor=vendedor, anuncio=anuncio).exists()
    if already:
        messages.warning(request, "Ya dejaste una valoración para este anuncio.")
        return redirect("App1:detalle", slug=anuncio.slug)

    if request.method == "POST":
        form = ReviewCreateForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            score_field = _score_field_name()

            review = Review(
                vendedor=vendedor,
                comprador=request.user,
                anuncio=anuncio,
                titulo=data.get("titulo", ""),
                comentario=data.get("comentario", ""),
            )
            setattr(review, score_field, int(data.get("puntuacion") or 0))
            try:
                review.save()
                messages.success(request, "¡Gracias! Tu valoración fue registrada.")
                return redirect("App1:vendedor_valoraciones", username=vendedor.username)
            except Exception as e:
                messages.error(request, f"No pudimos guardar la valoración: {e}")
    else:
        form = ReviewCreateForm()

    return render(request, "valoraciones/form.html", {
        "form": form,
        "editando": False,
        "vendedor": vendedor,
        "anuncio": anuncio,
    })


@login_required
def editar_perfil(request):
    perfil, _ = Perfil.objects.get_or_create(user=request.user)

    # ✅ Una sola verdad para Premium (obj user)
    is_premium = _user_is_premium(request.user)

    if request.method == "POST":
        form = PerfilForm(request.POST, request.FILES, instance=perfil)
        if form.is_valid():
            obj: Perfil = form.save(commit=False)

            if is_premium:
                # Horarios (tolerante; guarda en JSON canónico)
                raw_hor = request.POST.get("horario_json") or request.POST.get("horarios")
                if raw_hor is not None:
                    parsed = _parse_horarios(raw_hor)
                    canonical = {k: [[a.strftime("%H:%M"), b.strftime("%H:%M")] for (a, b) in v] for k, v in parsed.items() }
                    try:
                        fld = obj._meta.get_field("horario_json")
                        if isinstance(fld, dj_models.JSONField):
                            obj.horario_json = canonical
                        else:
                            obj.horario_json = json.dumps(canonical, ensure_ascii=False, separators=(",", ":"))
                    except Exception:
                        for alt in ("horarios", "horarios_json"):
                            try:
                                fld = obj._meta.get_field(alt)
                                if isinstance(fld, dj_models.JSONField):
                                    setattr(obj, alt, canonical)
                                else:
                                    setattr(obj, alt, json.dumps(canonical, ensure_ascii=False, separators=(",", ":")))
                                break
                            except Exception:
                                continue

                # Pagos / Servicios
                def _save_list_field(field_name: str, raw_value: Any):
                    if raw_value is None:
                        return
                    lst = _coerce_list(raw_value)
                    try:
                        fld = obj._meta.get_field(field_name)
                        if isinstance(fld, dj_models.JSONField):
                            setattr(obj, field_name, lst)
                        else:
                            setattr(obj, field_name, json.dumps(lst, ensure_ascii=False, separators=(",", ":")))
                    except Exception:
                        aliases = {
                            "pagos_json": ["medios_pago", "medios_de_pago"],
                            "servicios_json": ["servicios", "servicios_especialidades"],
                        }
                        for alt in aliases.get(field_name, []):
                            try:
                                fld = obj._meta.get_field(alt)
                                if isinstance(fld, dj_models.JSONField):
                                    setattr(obj, alt, lst)
                                else:
                                    setattr(obj, alt, json.dumps(lst, ensure_ascii=False, separators=(",", ":")))
                                break
                            except Exception:
                                continue

                _save_list_field("pagos_json", request.POST.get("pagos_json"))
                _save_list_field("servicios_json", request.POST.get("servicios_json"))

            else:
                # Defensa adicional
                preserve = (
                    "telefono", "whatsapp", "sitio_web", "mostrar_email",
                    "horario_json", "pagos_json", "servicios_json",
                    "zona_text", "radio_km", "cta_label", "cta_preset_msg",
                    "politica", "email_ok", "phone_ok", "doc_ok",
                    "instagram", "facebook", "tiktok", "x_twitter", "youtube", "linkedin", "telegram",
                )
                for fname in preserve:
                    if hasattr(perfil, fname):
                        setattr(obj, fname, getattr(perfil, fname))

                if hasattr(obj, "mostrar_email"):
                    obj.mostrar_email = False
                if hasattr(obj, "whatsapp"):
                    obj.whatsapp = False

            obj.save()
            messages.success(request, "Perfil actualizado.")
            return redirect("App1:vendedor", username=request.user.username)
    else:
        form = PerfilForm(instance=perfil)

    # UX: deshabilitar inputs para no premium (señal visual)
    if not is_premium:
        lock_fields = (
            "telefono", "whatsapp", "sitio_web", "mostrar_email",
            # Pro
            "horario_json", "horarios", "pagos_json", "medios_pago", "medios_de_pago",
            "servicios_json", "servicios", "servicios_especialidades",
            "zona_text", "zona_cobertura", "radio_km", "cta_label", "cta_preset_msg",
            "politica", "email_ok", "telefono_verificado", "phone_ok", "doc_ok", "documentacion_verificada",
            # Redes
            "instagram", "facebook", "tiktok", "x_twitter", "twitter", "youtube", "linkedin", "telegram",
        )
        for name in lock_fields:
            if name in form.fields:
                form.fields[name].widget.attrs["disabled"] = True
                form.fields[name].widget.attrs["data-locked"] = "premium"
                form.fields[name].widget.attrs["title"] = "Disponible con Premium"

    return render(request, "perfil_form.html", {"form": form, "is_premium": is_premium, "perfil": perfil})


@login_required
def mis_anuncios(request):
    qs = (
        Anuncio.objects.filter(vendedor=request.user)
        .select_related("categoria", "subcategoria")
        .order_by("-creado")
    )
    paginator = Paginator(qs, 12)
    page = request.GET.get("page")
    page_obj = paginator.get_page(page)
    return render(request, "mis_anuncios.html", {"anuncios": page_obj})


@login_required
def toggle_favorito(request, anuncio_id: int):
    anuncio = get_object_or_404(Anuncio, pk=anuncio_id)

    next_url = (
        request.POST.get("next")
        or request.GET.get("next")
        or request.META.get("HTTP_REFERER")
        or "/"
    )

    fav_qs = Favorito.objects.filter(user=request.user, anuncio=anuncio)
    if fav_qs.exists():
        fav_qs.delete()
        was_added = False
    else:
        Favorito.objects.create(user=request.user, anuncio=anuncio)
        was_added = True

    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        # devolvemos también count para el badge global
        count = Favorito.objects.filter(user=request.user).count()
        return JsonResponse({"ok": True, "added": was_added, "count": count})

    messages.success(
        request, "Guardado en tus favoritos." if was_added else "Quitado de tus favoritos."
    )
    return redirect(next_url)


@login_required
def lista_favoritos(request):
    qs = (
        Anuncio.objects.filter(favoritos__user=request.user)
        .select_related("categoria", "subcategoria", "vendedor")
        .prefetch_related("imagenes")
        .order_by("-favoritos__creado")
        .distinct()
    )
    paginator = Paginator(qs, 12)
    page = request.GET.get("page")
    page_obj = paginator.get_page(page)
    for obj in page_obj.object_list:
        obj.is_fav = True
    return render(
        request, "favoritos.html", {"page_obj": page_obj, "anuncios": page_obj.object_list}
    )


@login_required
def comentar_anuncio(request, slug: str):
    anuncio = get_object_or_404(Anuncio, slug=slug, activo=True)
    if request.method == "POST":
        contenido = (request.POST.get("contenido") or "").strip()
        if not contenido:
            messages.error(request, "El comentario no puede estar vacío.")
            return redirect(anuncio.get_absolute_url())
        Comentario.objects.create(
            anuncio=anuncio, autor=request.user, contenido=contenido
        )
        messages.success(request, "Comentario publicado.")
    return redirect(anuncio.get_absolute_url())


@login_required
def contactar_vendedor(request, slug: str):
    anuncio = get_object_or_404(Anuncio, slug=slug, activo=True)
    next_url = request.POST.get("next") or anuncio.get_absolute_url()

    msg = (request.POST.get("mensaje") or "").strip()
    email_from = (request.POST.get("email") or "").strip()

    if not msg:
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"ok": False, "message": "El mensaje no puede estar vacío."}, status=400)
        messages.error(request, "El mensaje no puede estar vacío.")
        return redirect(next_url)

    vendedor_email = anuncio.vendedor.email or ""
    if not vendedor_email:
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse(
                {"ok": False, "message": "El vendedor no tiene un email de contacto configurado."},
                status=400,
            )
        messages.error(request, "El vendedor no tiene un email de contacto configurado.")
        return redirect(next_url)

    subject = f"Consulta por tu anuncio: {anuncio.titulo}"
    body = f"""Hola {anuncio.vendedor.username},

Recibiste una consulta desde Publicalo por tu anuncio:
{anuncio.titulo}
{request.build_absolute_uri(anuncio.get_absolute_url())}

De: {email_from or 'no especificado'}

Mensaje:
{msg}

— Publicalo
"""
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=None,
            recipient_list=[vendedor_email],
            fail_silently=False,
            reply_to=[email_from] if email_from else None,
        )
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"ok": True, "message": "Tu mensaje fue enviado al vendedor."})
        messages.success(request, "Tu mensaje fue enviado al vendedor.")
    except Exception as e:
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"ok": False, "message": f"No pudimos enviar el mensaje: {e}"}, status=500)
        messages.error(request, f"No pudimos enviar el mensaje: {e}")

    return redirect(next_url)


def robots_txt(request):
    sitemap_url = request.build_absolute_uri(reverse("sitemap"))
    content = f"""User-agent: *
Allow: /

Sitemap: {sitemap_url}
"""
    return HttpResponse(content, content_type="text/plain")


@require_http_methods(["GET", "POST"])
def transferencia_calculadora(request):
    ARANCEL_PCT = Decimal("0.015")
    SELLOS_PCT  = Decimal("0.012")
    INFORME_DOMINIO = Decimal("5000.00")
    VERIF_POLICIAL  = Decimal("20000.00")
    COSTO_CEDULA    = Decimal("5000.00")
    GESTORIA_DEF    = Decimal("0.00")

    ctx = {
        "defaults": {
            "arancel_pct": ARANCEL_PCT,
            "sellos_pct": SELLOS_PCT,
            "informe": INFORME_DOMINIO,
            "verif": VERIF_POLICIAL,
            "cedula": COSTO_CEDULA,
            "gestoria": GESTORIA_DEF,
            "cedulas_n": 1,
        },
        "res": None,
    }

    if request.method == "POST":
        def D(name, default="0"):
            val = (request.POST.get(name, str(default)) or "").strip()
            val = val.replace(".", "").replace(",", ".")
            try:
                return Decimal(val)
            except (InvalidOperation, ValueError):
                return Decimal(default)

        precio = D("precio", "0")
        arancel_pct = D("arancel_pct", str(ARANCEL_PCT))
        sellos_pct  = D("sellos_pct",  str(SELLOS_PCT))
        informe     = D("informe",     str(INFORME_DOMINIO))
        verif       = D("verif",       str(VERIF_POLICIAL))
        cedula      = D("cedula",      str(COSTO_CEDULA))
        gestoria    = D("gestoria",    str(GESTORIA_DEF))
        try:
            cedulas_n = int(request.POST.get("cedulas_n", "1") or "1")
        except ValueError:
            cedulas_n = 1

        cedulas_total = (cedula * cedulas_n).quantize(Decimal("0.01"))
        arancel = (precio * arancel_pct).quantize(Decimal("0.01"))
        sellos  = (precio * sellos_pct).quantize(Decimal("0.01"))

        total = (precio + arancel + sellos + informe + verif + cedulas_total + gestoria).quantize(Decimal("0.01"))

        ctx["res"] = {
            "precio": precio,
            "arancel": arancel,
            "sellos": sellos,
            "informe": informe,
            "verif": verif,
            "cedula_unit": cedula,
            "cedulas_n": cedulas_n,
            "cedulas_total": cedulas_total,
            "gestoria": gestoria,
            "total": total,
            "arancel_pct": arancel_pct,
            "sellos_pct": sellos_pct,
        }
        ctx["defaults"].update({
            "arancel_pct": arancel_pct,
            "sellos_pct": sellos_pct,
            "informe": informe,
            "verif": verif,
            "cedula": cedula,
            "gestoria": gestoria,
            "cedulas_n": cedulas_n,
        })

    return render(request, "herramientas_transferencia.html", ctx)


@login_required
def alertas_list(request):
    categorias = Categoria.objects.all().order_by("nombre")
    alertas = SearchAlert.objects.filter(user=request.user).select_related("categoria")
    return render(request, "alertas_list.html", {"alertas": alertas, "categorias": categorias})


@login_required
@require_http_methods(["POST"])
def alerta_crear(request):
    def D(s):
        s = (s or "").strip()
        if not s:
            return None
        s = s.replace(".", "").replace(",", ".")
        try:
            return Decimal(s)
        except Exception:
            return None

    q = (request.POST.get("q") or "").strip()
    categoria_id = request.POST.get("categoria")
    categoria = None
    if categoria_id and str(categoria_id).isdigit():
        categoria = Categoria.objects.filter(pk=int(categoria_id)).first()

    precio_min = D(request.POST.get("precio_min"))
    precio_max = D(request.POST.get("precio_max"))
    provincia = (request.POST.get("provincia") or "").strip()
    frecuencia = (request.POST.get("frecuencia") or "daily").strip().lower()
    if frecuencia not in ("daily", "weekly"):
        frecuencia = "daily"

    SearchAlert.objects.create(
        user=request.user,
        q=q,
        categoria=categoria,
        precio_min=precio_min,
        precio_max=precio_max,
        provincia=provincia,
        frecuencia=frecuencia,
        is_active=True,
    )
    messages.success(request, "Alerta creada.")
    return redirect("App1:alertas_list")


@login_required
def alerta_probar(request, pk: int):
    alerta = get_object_or_404(SearchAlert, pk=pk, user=request.user)
    params = {}
    if alerta.q:
        params["q"] = alerta.q
    if alerta.categoria:
        params["categoria"] = alerta.categoria.id
    if alerta.precio_min is not None:
        params["precio_min"] = str(alerta.precio_min)
    if alerta.precio_max is not None:
        params["precio_max"] = str(alerta.precio_max)

    url = reverse("App1:home")
    if params:
        url = f"{url}?{urlencode(params)}"
    return redirect(url)


@login_required
@require_http_methods(["POST"])
def alerta_toggle(request, pk: int):
    alerta = get_object_or_404(SearchAlert, pk=pk, user=request.user)
    alerta.is_active = not alerta.is_active
    alerta.save(update_fields=["is_active", "actualizado"])
    messages.success(request, "Alerta activada." if alerta.is_active else "Alerta desactivada.")
    return redirect("App1:alertas_list")


@login_required
@require_http_methods(["POST"])
def alerta_eliminar(request, pk: int):
    alerta = get_object_or_404(SearchAlert, pk=pk, user=request.user)
    alerta.delete()
    messages.success(request, "Alerta eliminada.")
    return redirect("App1:alertas_list")
