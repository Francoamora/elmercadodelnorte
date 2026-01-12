from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import re
from typing import Any, Dict, List

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone
from django.db import models
from django.db.models import Q

from .models import Anuncio, Perfil, Categoria, Subcategoria, Subscription, _DAY_ALIASES


# ===== util precio =====
def _q2(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def _parse_precio(value: str) -> Decimal:
    if value is None:
        raise forms.ValidationError("Introducí un número.")

    s = str(value).strip()
    if not s:
        return Decimal("0.00")

    s = "".join(ch for ch in s if ch.isdigit() or ch in ",.")
    has_comma = "," in s
    has_dot = "." in s

    try:
        if has_comma and has_dot:
            s = s.replace(".", "").replace(",", ".")
            return _q2(Decimal(s))
        if has_comma:
            s = s.replace(",", ".")
            return _q2(Decimal(s))
        if has_dot:
            parts = s.split(".")
            if len(parts) > 2:
                last_part = parts[-1]
                if len(last_part) in (1, 2):
                    s = "".join(parts[:-1]) + "." + last_part
                elif len(last_part) == 3 and all(len(p) <= 3 for p in parts[:-1]):
                    s = "".join(parts)
                else:
                    s = "".join(parts)
                return _q2(Decimal(s))
            else:
                left, right = parts[0], (parts[1] if len(parts) == 2 else "")
                if right == "000":
                    if len(left) > 3:
                        return _q2(Decimal(left))
                    return _q2(Decimal(left + right))
                if len(right) == 3 and len(left) <= 3:
                    return _q2(Decimal(left + right))
                return _q2(Decimal(left + (("." + right) if right else "")))
        return _q2(Decimal(s))
    except InvalidOperation:
        raise forms.ValidationError("Introducí un número válido.")


# =========================
# Anuncio
# =========================
class AnuncioForm(forms.ModelForm):
    MAX_IMAGENES_GALERIA = 10
    MAX_MB = 8

    precio = forms.CharField(
        required=True,
        widget=forms.TextInput(attrs={
            "class": "form-control", "inputmode": "decimal",
            "placeholder": "Ej: 50.000.000 o 50,5", "autocomplete": "off"
        })
    )

    class Meta:
        model = Anuncio
        fields = (
            "titulo", "descripcion", "categoria", "subcategoria", "moneda", "precio",
            "condicion", "pais", "provincia", "ciudad", "portada",
        )
        widgets = {
            "titulo": forms.TextInput(attrs={"class": "form-control"}),
            "descripcion": forms.Textarea(attrs={"class": "form-control", "rows": 5}),
            "categoria": forms.Select(attrs={"class": "form-select", "id": "id_categoria"}),
            "subcategoria": forms.Select(attrs={"class": "form-select", "id": "id_subcategoria"}),
            "moneda": forms.Select(attrs={"class": "form-select"}),
            "condicion": forms.Select(attrs={"class": "form-select"}),
            "pais": forms.TextInput(attrs={"class": "form-control"}),
            "provincia": forms.TextInput(attrs={"class": "form-control"}),
            "ciudad": forms.TextInput(attrs={"class": "form-control"}),
            "portada": forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/*"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["portada"].required = False
        self.fields['subcategoria'].queryset = Subcategoria.objects.none()
        if 'categoria' in self.data:
            try:
                cat_id = int(self.data.get('categoria'))
                self.fields['subcategoria'].queryset = Subcategoria.objects.filter(categoria_id=cat_id).order_by('nombre')
            except (ValueError, TypeError):
                pass
        elif self.instance.pk and self.instance.categoria:
            self.fields['subcategoria'].queryset = self.instance.categoria.subcategorias.order_by('nombre')

    def clean_precio(self):
        return _parse_precio(self.cleaned_data.get("precio", ""))

    def clean(self):
        cleaned = super().clean()
        cat = cleaned.get("categoria")
        sub = cleaned.get("subcategoria")
        if sub and cat and sub.categoria_id != cat.id:
            self.add_error("subcategoria", "La subcategoría no pertenece a la categoría seleccionada.")
        return cleaned


# =========================
# Filtros
# =========================
class FiltroAnunciosForm(forms.Form):
    ORDEN_CHOICES = (
        ("recientes", "Más recientes"),
        ("precio_menor", "Precio: menor a mayor"),
        ("precio_mayor", "Precio: mayor a menor"),
    )
    q = forms.CharField(required=False, label="", widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Buscar…"}))
    categoria = forms.ModelChoiceField(queryset=Categoria.objects.all(), required=False, widget=forms.Select(attrs={"class": "form-select"}))
    precio_min = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Mín $"}))
    precio_max = forms.CharField(required=False, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Máx $"}))
    orden = forms.ChoiceField(choices=ORDEN_CHOICES, required=False, widget=forms.Select(attrs={"class": "form-select"}))

    def clean_precio_min(self):
        v = (self.cleaned_data.get("precio_min") or "").strip()
        return None if not v else _parse_precio(v)

    def clean_precio_max(self):
        v = (self.cleaned_data.get("precio_max") or "").strip()
        return None if not v else _parse_precio(v)


# =========================
# Premium gating helper
# =========================
def _is_premium_current(user) -> bool:
    """
    Premium vigente: plan=PREMIUM, is_active=True, starts_at<=now y (ends_at null o >= now).
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    now = timezone.now()
    return Subscription.objects.filter(
        user=user, plan="PREMIUM", is_active=True, starts_at__lte=now
    ).filter(
        Q(ends_at__isnull=True) | Q(ends_at__gte=now)
    ).exists()


# =========================
# Perfil (normalización redes + Pro)
# =========================
_SOCIALS = {
    "instagram":  lambda h: f"https://instagram.com/{h}",
    "facebook":   lambda h: f"https://facebook.com/{h}",
    "tiktok":     lambda h: f"https://tiktok.com/@{h}",
    "x_twitter":  lambda h: f"https://x.com/{h}",
    "youtube_u":  lambda h: f"https://www.youtube.com/@{h}",
    "linkedin":   lambda h: f"https://www.linkedin.com/in/{h}/",
    "telegram":   lambda h: f"https://t.me/{h}",
}

def _norm_url(value: str) -> str:
    v = (value or "").strip()
    if not v:
        return ""
    if re.match(r"^https?://", v, flags=re.I):
        return re.sub(r"^http://", "https://", v, flags=re.I)
    return ""

def _norm_handle(value: str) -> str:
    v = (value or "").strip()
    if not v:
        return ""
    if re.match(r"^https?://", v, flags=re.I):
        return ""  # si es URL, lo consume _norm_url
    v = v.lstrip("@").strip().strip("/")
    v = v.split("?")[0].split("#")[0]
    return v

def _csv_to_list(s: str) -> List[str]:
    if not s:
        return []
    parts = re.split(r"[,\n;]+", s)
    out = []
    for p in parts:
        v = (p or "").strip()
        if v:
            out.append(v)
    return out

def _key_to_idx(key: Any) -> int | None:
    """
    Convierte claves de horario a índice 0..6.
    Acepta: "0".."6", 0..6, "lun", "lunes", "miércoles", etc.
    """
    try:
        return int(key)
    except (TypeError, ValueError):
        k = str(key or "").strip().lower()
        # quitar tildes
        k = (k.replace("á", "a").replace("é", "e").replace("í", "i")
               .replace("ó", "o").replace("ú", "u"))
        # normalizar largos a cortos
        long2short = {
            "lunes": "lun", "martes": "mar", "miercoles": "mie", "miércoles": "mie",
            "jueves": "jue", "viernes": "vie", "sabado": "sab", "sábado": "sab",
            "domingo": "dom",
        }
        k = long2short.get(k, k)
        return _DAY_ALIASES.get(k)

def _parse_pagos(value: Any) -> List[str]:
    if isinstance(value, list):
        items = value
    elif isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                items = parsed
            else:
                items = _csv_to_list(value)
        except Exception:
            items = _csv_to_list(value)
    else:
        return []
    norm = []
    for x in items:
        s = (str(x) if x is not None else "").strip().lower()
        if not s:
            continue
        if s in {"mp", "mercadopago", "mercado pago", "mercado-pago"}:
            s = "Mercado Pago"
        elif s in {"efectivo", "cash"}:
            s = "Efectivo"
        elif s in {"transfer", "transferencia", "transferencia bancaria"}:
            s = "Transferencia"
        elif s in {"tarjeta", "tarjeta de credito", "tarjeta de crédito", "debito", "crédito", "credito"}:
            s = "Tarjeta"
        else:
            s = s.title()
        if s not in norm:
            norm.append(s)
    return norm[:12]

def _parse_servicios(value: Any) -> List[str]:
    if isinstance(value, list):
        items = value
    elif isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                items = parsed
            else:
                items = _csv_to_list(value)
        except Exception:
            items = _csv_to_list(value)
    else:
        return []
    out = []
    for s in items:
        v = (str(s) if s is not None else "").strip()
        if v:
            t = v[:40]
            if t not in out:
                out.append(t)
    return out[:20]

def _parse_horarios(value: Any) -> Dict[str, List[str]]:
    """
    Acepta:
      - dict con claves numéricas ("0".."6") o alias ("lun", "martes", "domingo")
        y valores como lista de "09:00-13:00" **o** pares ["09:00","13:00"].
      - JSON string con lo anterior
      - Texto humano (ej.: "lun=9-13,16-20; mar=9-13")
    Devuelve dict normalizado con claves "0".."6" y slots ["HH:MM-HH:MM"].
    """
    def hhmm(s: str):
        s = (s or "").strip()
        m = re.match(r"^(\d{1,2})(?::?(\d{1,2}))?$", s)
        if not m:
            return None
        hh = int(m.group(1)); mm = int(m.group(2) or 0)
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            return None
        return f"{hh:02d}:{mm:02d}"

    # 1) dict (acepta claves numéricas o alias)
    if isinstance(value, dict):
        out: Dict[str, List[str]] = {}
        for k, arr in value.items():
            idx = _key_to_idx(k)
            if idx is None:
                continue
            items: List[str] = []
            parts = []
            if isinstance(arr, str):
                parts = re.split(r"[,\s]+", arr.strip())
            elif isinstance(arr, list):
                parts = arr  # puede contener strings "09:00-13:00" o pares ["09:00","13:00"]
            for it in (parts or []):
                if isinstance(it, (list, tuple)) and len(it) >= 2:
                    ha, hb = hhmm(str(it[0])), hhmm(str(it[1]))
                    if ha and hb:
                        items.append(f"{ha}-{hb}")
                elif isinstance(it, str) and "-" in it:
                    a, b = it.split("-", 1)
                    ha, hb = hhmm(a), hhmm(b)
                    if ha and hb:
                        items.append(f"{ha}-{hb}")
            if items:
                out[str(idx)] = items[:6]
        return out

    # 2) string → ¿JSON o texto humano?
    s = (value or "").strip()
    if not s:
        return {}

    if s.startswith("{"):
        try:
            parsed = json.loads(s)
            if isinstance(parsed, dict):
                return _parse_horarios(parsed)
        except Exception:
            pass

    # 3) texto humano (lun=..., martes: ...)
    out: Dict[str, List[str]] = {}
    rows = re.split(r"[;\n]+", s)
    for row in rows:
        row = row.strip()
        if not row:
            continue
        m = re.match(r"^([a-zA-ZáéíóúñÁÉÍÓÚ]+)\s*[:=]\s*(.+)$", row)
        if not m:
            continue
        day_raw, rest = m.group(1).strip().lower(), m.group(2).strip()
        day_raw = (day_raw.replace("á","a").replace("é","e")
                           .replace("í","i").replace("ó","o").replace("ú","u"))
        idx = _key_to_idx(day_raw)
        if idx is None:
            continue
        slots = re.split(r"[,\s]+", rest)
        pairs = []
        for sl in slots:
            if "-" not in sl:
                continue
            a, b = sl.split("-", 1)
            ha, hb = hhmm(a), hhmm(b)
            if ha and hb:
                pairs.append(f"{ha}-{hb}")
        if pairs:
            out[str(idx)] = pairs[:6]
    return out


# --------- Anti-evasión para usuarios Free (Bio) ----------
FREE_BIO_MAX = 160
PREMIUM_BIO_MAX = 1000

_RE_EMAIL = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
_RE_URL = re.compile(r"(https?://\S+|www\.\S+|\b\w+\.(com|net|org|ar|io|app|info|biz)(/\S*)?)", re.I)
# Teléfonos: 7+ dígitos permitiendo separadores, prefijos +54, 11, etc.
_RE_PHONE = re.compile(r"(?:\+?\s?\d[\s\-\(\)\.xX]{0,3})?(?:\d[\s\-\(\)\.xX]?){6,}\d")

def _looks_like_contact(text: str) -> bool:
    if not text:
        return False
    s = text.lower()

    # Pistas semánticas cercanas a contacto
    if any(tok in s for tok in ["@gmail", "@outlook", "@yahoo", " arroba ", "mail ", "email ", "e-mail ", "tel ", "tel:", "cel ", "cel:", "whatsapp", "wpp", "wp ", "wasap", "contacto "]):
        return True

    if _RE_EMAIL.search(text):
        return True
    if _RE_URL.search(text):
        return True

    # Detección numérica robusta: si al limpiar separadores aparecen 7+ dígitos seguidos
    digits = re.sub(r"[^\d]", "", text)
    if len(digits) >= 7:
        return True

    # Formatos partidos estilo "11 1234 5678", "+54 9 11 ..." con separadores
    if _RE_PHONE.search(text):
        return True

    return False


class PerfilForm(forms.ModelForm):
    """
    - Acepta @usuario / usuario / URL y guarda URL https normalizada.
    - Server-side gating: si NO es premium, limpia contacto + redes + campos Pro.
    - Pagos/Servicios/Horario aceptan texto humano (se convierte a JSON).
    - Anti-evasión: usuarios Free no pueden poner datos de contacto en Bio y tienen límite de caracteres.
    """
    horario_json = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2, "placeholder": "lun=9-13,16-20; mar=9-13"}),
        help_text="Ej: lun=9-13,16-20; mar=9-13; sab=10-14",
    )
    pagos_json = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "efectivo, transferencia, tarjeta, Mercado Pago"}),
        help_text="Separá con coma o punto y coma.",
    )
    servicios_json = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Peritaje, Financiación, Venta 0km"}),
        help_text="Separá con coma.",
    )

    class Meta:
        model = Perfil
        fields = [
            # Identidad
            "alias", "avatar", "bio",
            # Ubicación
            "ciudad", "provincia", "pais",
            # Contacto (Premium)
            "telefono", "whatsapp", "sitio_web", "mostrar_email",
            # Redes (Premium)
            "instagram", "facebook", "tiktok", "x_twitter",
            "youtube", "linkedin", "telegram",
            # Pro
            "horario_json", "pagos_json", "servicios_json",
            "zona_text", "radio_km",
            "cta_label", "cta_preset_msg",
            "politica",
            "email_ok", "phone_ok", "doc_ok",
        ]
        widgets = {
            "alias": forms.TextInput(attrs={"class": "form-control"}),
            "avatar": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "bio": forms.Textarea(attrs={"class": "form-control", "rows": 4, "placeholder": "Contá brevemente sobre vos o tu emprendimiento."}),
            "ciudad": forms.TextInput(attrs={"class": "form-control"}),
            "provincia": forms.TextInput(attrs={"class": "form-control"}),
            "pais": forms.TextInput(attrs={"class": "form-control"}),
            "telefono": forms.TextInput(attrs={"class": "form-control"}),
            "whatsapp": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "sitio_web": forms.URLInput(attrs={"class": "form-control", "placeholder": "https://..."}),
            "mostrar_email": forms.CheckboxInput(attrs={"class": "form-check-input"}),

            "instagram":  forms.URLInput(attrs={"class": "form-control", "placeholder": "@usuario o https://instagram.com/usuario"}),
            "facebook":   forms.URLInput(attrs={"class": "form-control", "placeholder": "usuario o https://facebook.com/usuario"}),
            "tiktok":     forms.URLInput(attrs={"class": "form-control", "placeholder": "@usuario o https://tiktok.com/@usuario"}),
            "x_twitter":  forms.URLInput(attrs={"class": "form-control", "placeholder": "@usuario o https://x.com/usuario"}),
            "youtube":    forms.URLInput(attrs={"class": "form-control", "placeholder": "@usuario o https://youtube.com/@usuario"}),
            "linkedin":   forms.URLInput(attrs={"class": "form-control", "placeholder": "perfil o https://linkedin.com/in/perfil/"}),
            "telegram":   forms.URLInput(attrs={"class": "form-control", "placeholder": "usuario o https://t.me/usuario"}),

            # Renombramos conceptualmente a “Ubicación y alcance” (el nombre del campo se mantiene)
            "zona_text": forms.TextInput(attrs={"class": "form-control", "placeholder": "Ubicaciones/áreas, ej.: CABA y Zona Norte"}),
            "radio_km":  forms.NumberInput(attrs={"class": "form-control", "min": 0, "step": 1}),
            "cta_label": forms.TextInput(attrs={"class": "form-control", "placeholder": "Solicitar cotización"}),
            "cta_preset_msg": forms.TextInput(attrs={"class": "form-control", "placeholder": "Hola, vi tu perfil en Publicalo…"}),
            "politica":  forms.TextInput(attrs={"class": "form-control", "placeholder": "Cambios en 7 días, garantía 3 meses"}),

            "email_ok": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "phone_ok": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "doc_ok":   forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        self._user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        if self._user is None:
            try:
                self._user = getattr(self.instance, "user", None)
            except Exception:
                self._user = None

        # Inicializar textarea de horario desde lo que haya guardado (dict con alias/numérico o string)
        if isinstance(self.instance, Perfil):
            norm = _parse_horarios(getattr(self.instance, "horario_json", None))
            if norm:
                rev = {0: "lun", 1: "mar", 2: "mie", 3: "jue", 4: "vie", 5: "sab", 6: "dom"}
                rows: List[str] = []
                for idx in sorted(int(k) for k in norm.keys()):
                    alias = rev.get(idx, str(idx))
                    rows.append(f"{alias}=" + ",".join(norm[str(idx)]))
                self.initial.setdefault("horario_json", "; ".join(rows))
            if isinstance(self.instance.pagos_json, list) and self.instance.pagos_json:
                self.initial.setdefault("pagos_json", ", ".join(self.instance.pagos_json))
            if isinstance(self.instance.servicios_json, list) and self.instance.servicios_json:
                self.initial.setdefault("servicios_json", ", ".join(self.instance.servicios_json))

    # --- Normalizadores redes ---
    def _clean_social(self, name: str, builder_key: str = None):
        val = self.cleaned_data.get(name)
        url = _norm_url(val)
        if url:
            return url
        handle = _norm_handle(val)
        if not handle:
            return ""
        if name == "youtube":
            return _SOCIALS["youtube_u"](handle)
        if builder_key:
            return _SOCIALS[builder_key](handle)
        return val

    def clean_instagram(self):  return self._clean_social("instagram", "instagram")
    def clean_facebook(self):   return self._clean_social("facebook", "facebook")
    def clean_tiktok(self):     return self._clean_social("tiktok", "tiktok")
    def clean_x_twitter(self):  return self._clean_social("x_twitter", "x_twitter")
    def clean_linkedin(self):   return self._clean_social("linkedin", "linkedin")
    def clean_telegram(self):   return self._clean_social("telegram", "telegram")
    def clean_youtube(self):    return self._clean_social("youtube")  # usa regla youtube_u

    # --- Parse Pro ---
    def clean_pagos_json(self):
        v = self.cleaned_data.get("pagos_json")
        return _parse_pagos(v)

    def clean_servicios_json(self):
        v = self.cleaned_data.get("servicios_json")
        return _parse_servicios(v)

    def clean_horario_json(self):
        v = self.cleaned_data.get("horario_json")
        return _parse_horarios(v)

    def clean(self):
        cleaned = super().clean()
        is_premium = _is_premium_current(self._user)

        # Anti-evasión Bio para Free
        bio = (cleaned.get("bio") or "").strip()
        if not is_premium:
            if len(bio) > FREE_BIO_MAX:
                self.add_error(
                    "bio",
                    f"En el plan Básico la Bio admite hasta {FREE_BIO_MAX} caracteres. "
                    f"Acortala o pasate a Premium para escribir más."
                )
            if _looks_like_contact(bio):
                self.add_error(
                    "bio",
                    "Para publicar teléfonos, emails o enlaces, activá Premium y usá las secciones "
                    "de Contacto y Redes sociales. En el plan Básico la Bio no puede incluir datos de contacto."
                )

        # Si NO es premium → limpiar campos Premium/Pro (protección servidor)
        if not is_premium:
            cleaned["telefono"] = ""
            cleaned["whatsapp"] = False
            cleaned["sitio_web"] = ""
            for k in ("instagram", "facebook", "tiktok", "x_twitter", "youtube", "linkedin", "telegram"):
                cleaned[k] = ""
            cleaned["mostrar_email"] = False

            # Pro
            cleaned["horario_json"] = {}
            cleaned["pagos_json"] = []
            cleaned["servicios_json"] = []
            cleaned["zona_text"] = ""
            cleaned["radio_km"] = 0
            cleaned["cta_label"] = ""
            cleaned["cta_preset_msg"] = ""
            cleaned["politica"] = ""
            cleaned["email_ok"] = False
            cleaned["phone_ok"] = False
            cleaned["doc_ok"] = False

        else:
            # Pequeño límite sano para Premium (más alto)
            if len(bio) > PREMIUM_BIO_MAX:
                self.add_error("bio", f"La Bio admite hasta {PREMIUM_BIO_MAX} caracteres.")

        return cleaned

    def save(self, commit: bool = True):
        """
        Guarda el Perfil y, si el modelo usa TextField en vez de JSONField para
        pagos_json / servicios_json / horario_json, serializa a JSON string automáticamente.
        """
        instance: Perfil = super().save(commit=False)

        # Valores ya normalizados en clean()
        pagos = self.cleaned_data.get("pagos_json") or []
        servicios = self.cleaned_data.get("servicios_json") or []
        horario = self.cleaned_data.get("horario_json") or {}

        # Detectar tipo de campo en el modelo y asignar apropiadamente
        def assign(name: str, value):
            f = instance._meta.get_field(name)
            if isinstance(f, models.JSONField):
                setattr(instance, name, value)
            else:
                # TextField/CharField → serializamos
                setattr(instance, name, json.dumps(value, ensure_ascii=False))

        assign("pagos_json", pagos)
        assign("servicios_json", servicios)
        assign("horario_json", horario)

        if commit:
            instance.save()
            self.save_m2m()
        return instance


# =========================
# Registro
# =========================
class RegistroForm(UserCreationForm):
    email = forms.EmailField(required=True)
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "first_name", "last_name")

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Este correo ya está en uso.")
        return email
