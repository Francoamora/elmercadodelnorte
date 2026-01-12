# App1/templatetags/thumbnails.py
from __future__ import annotations

import os
import io
import hashlib
from pathlib import Path
from typing import Tuple, Optional

from django import template
from django.conf import settings
from django.templatetags.static import static

# ✅ Import seguro de Pillow: si no está, no rompe los templates
try:
    from PIL import Image, ImageOps  # type: ignore
    _PIL_OK = True
except Exception:
    Image = None  # type: ignore
    ImageOps = None  # type: ignore
    _PIL_OK = False

register = template.Library()

# ===== Config local del generador (sin tocar settings) =====
# Directorio de caché de thumbnails dentro de MEDIA_ROOT
THUMBS_DIRNAME = "cache/thumbs"
# Presets por nombre -> width en px (altura proporcional)
PRESETS = {
    "xxs": 160,
    "xs": 240,
    "sm": 360,
    "md": 640,
    "lg": 960,
    "xl": 1280,
    "2xl": 1600,
}
# Tamaños por defecto para srcset
DEFAULT_SRCSET = (200, 400, 800, 1200)
# Calidad de salida
WEBP_QUALITY = 82
JPEG_QUALITY = 82

PLACEHOLDER = static("img/og-default.jpg")


def _media_root() -> Path:
    return Path(getattr(settings, "MEDIA_ROOT", "media")).resolve()


def _media_url() -> str:
    return getattr(settings, "MEDIA_URL", "/media/")


def _ensure_dirs(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def _hash_key(rel_path: str) -> str:
    return hashlib.md5(rel_path.encode("utf-8"), usedforsecurity=False).hexdigest()


def _to_int(value: str) -> Optional[int]:
    try:
        return int(str(value).strip())
    except Exception:
        return None


def _resolve_width(arg: str | int | None) -> int:
    """
    Admite:
      - número (p.ej 400)
      - nombre de preset (p.ej "md")
      - cadenas "400w" / "400"
      - vacío => 800 por defecto
    """
    if arg is None or arg == "":
        return 800
    if isinstance(arg, int):
        return max(1, arg)
    s = str(arg).lower().strip()
    if s.endswith("w"):  # "400w"
        n = _to_int(s[:-1])
        if n:
            return max(1, n)
    if s in PRESETS:
        return PRESETS[s]
    n = _to_int(s)
    return max(1, n or 800)


def _source_file_parts(image_field) -> Tuple[Optional[str], Optional[str]]:
    """
    Devuelve (abs_path, rel_url) del archivo fuente o (None, None) si no existe.
    Soporta FieldFile y strings URL relativas a MEDIA_URL.
    """
    # FieldFile (ImageField / FileField)
    try:
        if hasattr(image_field, "path") and hasattr(image_field, "url"):
            abs_path = image_field.path  # type: ignore[attr-defined]
            rel_url = image_field.url    # type: ignore[attr-defined]
            if abs_path and os.path.exists(abs_path):
                return abs_path, rel_url
            return None, None
    except Exception:
        pass

    # String con URL
    try:
        s = str(image_field or "").strip()
        if not s:
            return None, None
        # Absolutas: no procesamos (CDN/externas)
        if s.startswith(("http://", "https://", "//")):
            return None, s
        # Relativa a MEDIA_URL
        media_url = _media_url()
        if s.startswith(media_url):
            rel_path = s[len(media_url):].lstrip("/")
            rel_url = s  # ya viene con MEDIA_URL
        else:
            rel_path = s.lstrip("/")
            rel_url = f"{media_url.rstrip('/')}/{rel_path}"
        abs_path = str(_media_root() / rel_path)
        if os.path.exists(abs_path):
            return abs_path, rel_url
        return None, None
    except Exception:
        return None, None


# ===== Ramas que requieren Pillow (todo protegido por _PIL_OK) =====
def _is_animated_gif(path: str) -> bool:
    if not _PIL_OK:
        return False
    try:
        with Image.open(path) as im:  # type: ignore
            return getattr(im, "is_animated", False)
    except Exception:
        return False


def _safe_image_open(path: str):
    if not _PIL_OK:
        return None
    try:
        im = Image.open(path)  # type: ignore
        im = ImageOps.exif_transpose(im)  # type: ignore
        return im
    except Exception:
        return None


def _resize_to_width(im, target_w: int):
    if not _PIL_OK:
        return None
    w, h = im.size
    if w <= target_w:
        return im.copy()
    scale = target_w / float(w)
    new_size = (target_w, max(1, int(round(h * scale))))
    return im.resize(new_size, Image.LANCZOS)  # type: ignore


def _variant_paths(src_rel_url: str, width: int, fmt: str) -> Tuple[Path, str]:
    """
    Dado el path relativo/URL pública del origen y un width, genera:
      - ruta absoluta del archivo variante en MEDIA_ROOT/cache/thumbs/
      - url pública (MEDIA_URL/cache/thumbs/...)
    """
    h = _hash_key(src_rel_url)
    base_name = f"{h}-{width}w.{fmt}"
    out_rel = f"{THUMBS_DIRNAME}/{base_name}"
    abs_out = _media_root() / out_rel
    url_out = f"{_media_url().rstrip('/')}/{out_rel}"
    return abs_out, url_out


def _save_image_variant(im, out_path: Path, fmt: str) -> None:
    if not _PIL_OK:
        return
    _ensure_dirs(out_path)
    im_io = io.BytesIO()
    if fmt.lower() == "webp":
        params = dict(format="WEBP", quality=WEBP_QUALITY, method=5, lossless=False)
    elif fmt.lower() in ("jpg", "jpeg"):
        params = dict(format="JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
    else:
        params = dict(format="PNG", optimize=True)

    save_im = im
    if fmt.lower() in ("jpg", "jpeg") and im.mode in ("RGBA", "P"):
        from PIL import Image as _Image  # type: ignore
        canvas = _Image.new("RGB", im.size, (255, 255, 255))
        canvas.paste(im, mask=im.split()[-1] if im.mode == "RGBA" else None)
        save_im = canvas
    elif fmt.lower() in ("jpg", "jpeg") and im.mode not in ("RGB",):
        save_im = im.convert("RGB")

    save_im.save(im_io, **params)
    with open(out_path, "wb") as f:
        f.write(im_io.getvalue())


def _generate_variant(src_abs: str, src_rel_url: str, width: int, fmt: str) -> str:
    """
    Genera (si hace falta) y devuelve la URL de la variante.
    Retorna "" si falla el guardado (para permitir fallback de formato).
    Si Pillow no está disponible, devuelve el original (no rompe).
    """
    if not _PIL_OK:
        return src_rel_url

    out_path, out_url = _variant_paths(src_rel_url, width, fmt)
    src_mtime = os.path.getmtime(src_abs) if os.path.exists(src_abs) else 0.0
    needs_build = (not out_path.exists()) or (out_path.stat().st_mtime < src_mtime)

    if not needs_build:
        return out_url

    if _is_animated_gif(src_abs):
        # No tocamos GIF animados: devolvemos el original
        return src_rel_url

    im = _safe_image_open(src_abs)
    if not im:
        # No se pudo abrir: devolvemos placeholder
        return PLACEHOLDER

    im_resized = _resize_to_width(im, width)
    if im_resized is None:
        return src_rel_url
    try:
        _save_image_variant(im_resized, out_path, fmt)
        return out_url
    except Exception:
        # Falló el guardado (posible falta de soporte del formato): dejar que el caller haga fallback
        return ""


def _variant_url(image_field, width: int, prefer_fmt: str = "webp") -> str:
    """
    Devuelve URL de variante (webp si se puede, si no JPG).
    Si la fuente no existe, devuelve placeholder estático.
    Si Pillow no está disponible, devuelve el original (o URL externa).
    """
    src_abs, src_rel = _source_file_parts(image_field)
    if src_rel and not src_abs:
        # URL externa: no procesamos
        return src_rel
    if not src_abs or not src_rel:
        return PLACEHOLDER

    if not _PIL_OK:
        return src_rel

    # Intento con formato preferido
    url = _generate_variant(src_abs, src_rel, width, "webp" if prefer_fmt.lower() == "webp" else prefer_fmt)
    if url:
        return url
    # Fallback a JPEG si falló el formato preferido
    url = _generate_variant(src_abs, src_rel, width, "jpg")
    if url:
        return url
    # Último recurso: original
    return src_rel


# ====== Filtros / tags públicos ======

@register.filter(name="thumb")
def thumb(image_field, arg: str = "") -> str:
    """
    Genera UNA variante dimensionada por ancho.
    Uso:
      {{ obj.portada|thumb:"md" }}
      {{ obj.portada|thumb:"400" }}
      {{ obj.portada|thumb:"400w" }}
    Devuelve URL (WebP si es posible, fallback a JPG; sin Pillow, original).
    """
    w = _resolve_width(arg)
    return _variant_url(image_field, w, "webp")


@register.simple_tag
def srcset(image_field, sizes: str = "", fmt: str = "webp") -> str:
    """
    Devuelve un string srcset listo para usar:
      <img src="..." srcset="{% srcset obj.portada '200,400,800,1200' %}" sizes="...">
    También admite presets por nombre separados por comas: "sm,md,lg"
    """
    if not sizes:
        widths = DEFAULT_SRCSET
    else:
        widths = []
        for token in str(sizes).split(","):
            token = token.strip().lower()
            if not token:
                continue
            if token in PRESETS:
                widths.append(PRESETS[token])
            else:
                n = _resolve_width(token)
                widths.append(n)
        widths = sorted(set(int(w) for w in widths))

    parts: list[str] = []
    for w in widths:
        url = _variant_url(image_field, int(w), fmt)
        parts.append(f"{url} {int(w)}w")
    return ", ".join(parts)


@register.simple_tag
def sizes_attr(default: str = "(max-width: 576px) 100vw, (max-width: 992px) 50vw, 25vw") -> str:
    """
    Atajo para el atributo sizes por defecto que usamos en cards.
    """
    return default


# ============================================================
#  Helpers que ya existían en este archivo (no romper nada)
# ============================================================

@register.filter(name="add_class")
def add_class(bound_field, css_classes: str):
    """
    Agrega clases CSS a un campo de formulario sin mutar el widget original.
    Uso: {{ form.campo|add_class:"form-control is-invalid" }}
    """
    try:
        current = bound_field.field.widget.attrs.get("class", "")
        new = (current + " " + css_classes).strip() if current else css_classes
        return bound_field.as_widget(attrs={**bound_field.field.widget.attrs, "class": new})
    except Exception:
        # Si no es un BoundField, lo devolvemos tal cual
        return bound_field
