import io
import os
from typing import Tuple
from PIL import Image, ImageOps
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

VARIANTS = {
    "card":   {"size": (720, 405),  "mode": "cover", "format": "JPEG", "quality": 82},
    "square": {"size": (360, 360),  "mode": "cover", "format": "JPEG", "quality": 82},
    "large":  {"size": (1280, 1280), "mode": "fit",  "format": "JPEG", "quality": 85},
}

def _thumb_dir_for(original_path: str) -> str:
    base_dir, _ = os.path.split(original_path)
    return os.path.join(base_dir, "thumbs")

def build_thumb_path(original_path: str, variant: str) -> str:
    base_dir, filename = os.path.split(original_path)
    name, _ext = os.path.splitext(filename)
    thumb_dir = _thumb_dir_for(original_path)
    outname = f"{name}__{variant}.jpg"
    return os.path.join(thumb_dir, outname).replace("\\", "/")

def _ensure_storage_dir(path: str) -> None:
    directory = os.path.dirname(path)
    if directory and not default_storage.exists(directory):
        tmp = os.path.join(directory, ".keep")
        default_storage.save(tmp, ContentFile(b""))
        default_storage.delete(tmp)

def _open_image_from_storage(path: str) -> Image.Image:
    with default_storage.open(path, "rb") as f:
        img = Image.open(f)
        img.load()
        return img

def _save_pil_to_storage(img: Image.Image, out_path: str, fmt: str, quality: int) -> None:
    buf = io.BytesIO()
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    img.save(buf, format=fmt, quality=quality, optimize=True)
    buf.seek(0)
    _ensure_storage_dir(out_path)
    default_storage.save(out_path, ContentFile(buf.read()))

def _resize(img: Image.Image, size: Tuple[int, int], mode: str) -> Image.Image:
    if mode == "cover":
        return ImageOps.fit(img, size, method=Image.LANCZOS, centering=(0.5, 0.5))
    else:
        img = img.copy()
        img.thumbnail(size, resample=Image.LANCZOS)
        return img

def generate_variant(original_path: str, variant: str) -> str:
    if not original_path:
        return ""
    if variant not in VARIANTS:
        raise ValueError(f"Variant '{variant}' no definida")
    spec = VARIANTS[variant]
    out_path = build_thumb_path(original_path, variant)
    if default_storage.exists(out_path):
        return out_path
    img = _open_image_from_storage(original_path)
    resized = _resize(img, spec["size"], spec["mode"])
    _save_pil_to_storage(resized, out_path, spec["format"], spec["quality"])
    return out_path

def ensure_variants(original_path: str, variants=("card", "square")) -> None:
    if not original_path:
        return
    for v in variants:
        try:
            generate_variant(original_path, v)
        except Exception:
            continue
