# Mensajeria/forms.py
from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from .models import Mensaje
import mimetypes

MAX_MB = getattr(settings, "MENSAJERIA_MAX_ATTACH_MB", 10)
ALLOWED_EXTS = set(getattr(settings, "MENSAJERIA_ALLOWED_EXTS", {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".txt", ".doc", ".docx"
}))
ALLOWED_MIME = set(getattr(settings, "MENSAJERIA_ALLOWED_MIME", {
    "image/png", "image/jpeg", "image/webp", "image/gif",
    "application/pdf", "text/plain",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}))


def _guess_mime(file):
    # 1) content_type (navegador)
    ct = getattr(file, "content_type", None)
    if ct:
        return ct
    # 2) por extensión (fallback)
    mime, _ = mimetypes.guess_type(getattr(file, "name", ""))
    return mime or ""


class MensajeForm(forms.ModelForm):
    class Meta:
        model = Mensaje
        fields = ["cuerpo", "adjunto"]
        widgets = {
            "cuerpo": forms.Textarea(attrs={
                "id": "msgInput",
                "class": "form-control form-control-sm",
                "rows": 1,
                "placeholder": "Escribí un mensaje…",
                "style": "resize:none;",
                "aria-label": "Caja de mensaje",
            }),
            "adjunto": forms.ClearableFileInput(attrs={
                "id": "fileInput",
                "class": "d-none",
                "accept": "*/*",   # se recalcula en __init__
                "aria-label": "Adjuntar archivo",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Mejora DX: setear 'accept' según settings (MIME + extensiones)
        try:
            accept_list = sorted(set(ALLOWED_MIME) | set(ALLOWED_EXTS))
            self.fields["adjunto"].widget.attrs["accept"] = ",".join(accept_list)
        except Exception:
            pass

    def clean(self):
        cleaned = super().clean()
        cuerpo = (cleaned.get("cuerpo") or "").strip()
        f = cleaned.get("adjunto")

        # Permitimos cuerpo vacío si hay adjunto (como hoy)
        if not cuerpo and not f:
            # La vista también lo controla, pero acá damos un error claro si
            # se decide validar en formulario.
            raise ValidationError("Escribí un mensaje o adjuntá un archivo.")

        if not f:
            return cleaned

        # Tamaño
        max_bytes = int(MAX_MB) * 1024 * 1024
        if getattr(f, "size", 0) > max_bytes:
            raise ValidationError(f"El archivo supera el máximo de {MAX_MB} MB.")

        # Extensión
        name = getattr(f, "name", "")
        ext = name[name.rfind("."):].lower() if "." in name else ""
        if ext not in ALLOWED_EXTS:
            raise ValidationError("Tipo de archivo no permitido por extensión.")

        # MIME real/confiable
        mime = _guess_mime(f)
        if mime not in ALLOWED_MIME:
            raise ValidationError("Tipo de archivo no permitido por contenido (MIME).")

        return cleaned

    def clean_cuerpo(self):
        # Normalizamos espacios
        return (self.cleaned_data.get("cuerpo") or "").strip()
