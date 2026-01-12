# App1/thumbnails.py
"""
Utilidades de imágenes (Pillow) para generar miniaturas y variantes.
NO se importa desde models.py (evita import cycles). Lo usa signals.py.
"""

from __future__ import annotations
import io
import os
from typing import Dict, Tuple
from PIL import Image, ImageOps
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import InMemoryUploadedFile


def _basename_with_suffix(original_name: str, sufijo: str, ext: str = "jpg") -> str:
    base, _ext = os.path.splitext(os.path.basename(original_name))
    return f"{base}__{sufijo}.{ext}"


def _ensure_rgb(img: Image.Image) -> Image.Image:
    if img.mode not in ("RGB", "L"):
        return img.convert("RGB")
    return img


def _save_pil_to_inmemory(img: Image.Image, out_name: str, fmt: str = "JPEG", quality: int = 85) -> InMemoryUploadedFile:
    buf = io.BytesIO()
    img = _ensure_rgb(img)
    img.save(buf, format=fmt, quality=quality, optimize=True)
    buf.seek(0)
    content = ContentFile(buf.read())
    uploaded = InMemoryUploadedFile(
        file=content,
        field_name=None,
        name=out_name,
        content_type="image/jpeg",
        size=content.size,
        charset=None,
    )
    return uploaded


def generar_thumbnail(file_field, ancho: int = 300, alto: int = 300) -> InMemoryUploadedFile | None:
    """
    Genera un thumb (cover, recorte centrado) de tamaño fijo ancho x alto.
    Devuelve un InMemoryUploadedFile listo para asignar a un ImageField.
    """
    if not file_field:
        return None
    try:
        file_field.open("rb")
        img = Image.open(file_field)
        img.load()
        thumb = ImageOps.fit(img, (ancho, alto), method=Image.LANCZOS, centering=(0.5, 0.5))
        out_name = _basename_with_suffix(file_field.name, f"thumb_{ancho}x{alto}")
        return _save_pil_to_inmemory(thumb, out_name)
    except Exception:
        return None
    finally:
        try:
            file_field.close()
        except Exception:
            pass


def crear_variantes(file_field, variantes: Dict[str, Tuple[int, int]]) -> Dict[str, InMemoryUploadedFile | None]:
    """
    Crea variantes 'fit' (conserva proporción dentro del bounding box).
    variantes = {"small": (300,300), "medium": (800,800)}
    Devuelve: {"small": file|None, "medium": file|None}
    """
    result: Dict[str, InMemoryUploadedFile | None] = {k: None for k in variantes.keys()}
    if not file_field:
        return result
    try:
        file_field.open("rb")
        base = Image.open(file_field)
        base.load()
        for nombre, (w, h) in variantes.items():
            im = base.copy()
            im.thumbnail((w, h), resample=Image.LANCZOS)
            out_name = _basename_with_suffix(file_field.name, f"{nombre}_{w}x{h}")
            result[nombre] = _save_pil_to_inmemory(im, out_name)
        return result
    except Exception:
        return result
    finally:
        try:
            file_field.close()
        except Exception:
            pass
