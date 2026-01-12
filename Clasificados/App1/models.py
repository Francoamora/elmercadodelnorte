from __future__ import annotations

import uuid
import re
from datetime import datetime, time
from typing import Dict, List, Tuple, Optional, Any

from django.db import models
from django.contrib.auth.models import User
from django.utils.text import slugify
from django.utils import timezone
from django.urls import reverse
from django.conf import settings


# ============================================================
# Compatibilidad con migraciones viejas (shims de upload_to)
# ============================================================
def avatar_upload_path(instance, filename):
    return f"avatars/{filename}"

def categoria_upload_path(instance, filename):
    return f"categorias/{filename}"

def anuncio_portada_upload_path(instance, filename):
    return f"anuncios/portadas/{filename}"

def imagen_upload_path(instance, filename):
    return f"anuncios/galeria/{filename}"


# =========================
# Catálogo
# =========================
class Categoria(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    imagen = models.ImageField(upload_to="categorias/", blank=True, null=True)

    class Meta:
        ordering = ["nombre"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nombre)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.nombre


class Subcategoria(models.Model):
    categoria = models.ForeignKey(
        Categoria, related_name="subcategorias", on_delete=models.CASCADE
    )
    nombre = models.CharField(max_length=100)
    slug = models.SlugField(max_length=140, blank=True)

    class Meta:
        ordering = ["nombre"]
        unique_together = [("categoria", "nombre")]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nombre)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.categoria} / {self.nombre}"


# =========================
# Publicaciones
# =========================
class Anuncio(models.Model):
    MONEDA_CHOICES = [("ARS", "$"), ("USD", "U$D")]
    CONDICION_CHOICES = [("nuevo", "Nuevo"), ("usado", "Usado")]
    ESTADO_PUBLICACION = [
        ("publicado", "Publicado"),
        ("borrador", "Borrador"),
        ("pausado", "Pausado"),
        ("vendido", "Vendido"),
    ]
    ESTADO_CHOICES = (
        ("aprobado", "Aprobado"),
        ("pendiente", "Pendiente"),
        ("rechazado", "Rechazado"),
    )

    vendedor = models.ForeignKey(User, on_delete=models.CASCADE)
    titulo = models.CharField(max_length=200)
    slug = models.SlugField(max_length=255, unique=True, blank=True)
    descripcion = models.TextField(blank=True, null=True)

    categoria = models.ForeignKey(
        Categoria, related_name="anuncios", on_delete=models.SET_NULL, null=True, blank=True
    )
    subcategoria = models.ForeignKey(
        Subcategoria, on_delete=models.SET_NULL, null=True, blank=True
    )

    precio = models.DecimalField(max_digits=12, decimal_places=2)
    moneda = models.CharField(max_length=3, choices=MONEDA_CHOICES, default="ARS")
    condicion = models.CharField(max_length=10, choices=CONDICION_CHOICES)

    portada = models.ImageField(upload_to="anuncios/portadas/", blank=True, null=True)

    pais = models.CharField(max_length=100, blank=True)
    provincia = models.CharField(max_length=100, blank=True)
    ciudad = models.CharField(max_length=100, blank=True)

    activo = models.BooleanField(default=True)
    es_destacado = models.BooleanField(default=False)
    estado_publicacion = models.CharField(
        max_length=12, choices=ESTADO_PUBLICACION, default="publicado"
    )

    vistas = models.PositiveIntegerField(default=0)

    # Moderación
    estado = models.CharField(max_length=10, choices=ESTADO_CHOICES, default="aprobado", db_index=True)
    motivo_rechazo = models.TextField(blank=True)
    moderado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="anuncios_moderados"
    )
    moderado_en = models.DateTimeField(null=True, blank=True)

    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-creado"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.titulo) or "anuncio"
            random_id = str(uuid.uuid4())[:4]
            self.slug = f"{base_slug}-{random_id}"
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("App1:detalle", kwargs={"slug": self.slug})

    def __str__(self) -> str:
        return self.titulo

    @property
    def ubicacion_display(self) -> str:
        parts = [p for p in [self.ciudad, self.provincia, self.pais] if p]
        return ", ".join(parts)

    @property
    def primary_image_url(self) -> Optional[str]:
        if self.portada:
            try:
                return self.portada.url
            except Exception:
                pass
        return None

    # Compat: si tu template usa a.portada_thumb.url y aún no generás thumbs,
    # devolvemos la portada original como “thumb”.
    @property
    def portada_thumb(self):
        return self.portada

    # Moderación helpers
    def aprobar(self, user=None):
        self.estado = "aprobado"
        self.motivo_rechazo = ""
        self.moderado_por = user
        self.moderado_en = timezone.now()
        self.save(update_fields=["estado", "motivo_rechazo", "moderado_por", "moderado_en", "actualizado"])

    def rechazar(self, user=None, motivo: str = ""):
        self.estado = "rechazado"
        self.motivo_rechazo = motivo or ""
        self.moderado_por = user
        self.moderado_en = timezone.now()
        self.save(update_fields=["estado", "motivo_rechazo", "moderado_por", "moderado_en", "actualizado"])


class ImagenAnuncio(models.Model):
    anuncio = models.ForeignKey(Anuncio, related_name="imagenes", on_delete=models.CASCADE)
    imagen = models.ImageField(upload_to="anuncios/galeria/")

    def __str__(self) -> str:
        return f"Imagen de {self.anuncio_id}"


# =========================
# Comentarios y Favoritos
# =========================
class Comentario(models.Model):
    anuncio = models.ForeignKey(Anuncio, related_name="comentarios", on_delete=models.CASCADE)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    contenido = models.TextField()
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado"]

    def __str__(self):
        return f"Comentario de {self.autor} en {self.anuncio}"


class Favorito(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    anuncio = models.ForeignKey(Anuncio, related_name="favoritos", on_delete=models.CASCADE)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = (("user", "anuncio"),)
        ordering = ["-creado"]

    def __str__(self):
        return f"{self.user} ♥ {self.anuncio}"


# =========================
# Perfil (incluye “Pro”)
# =========================
_DAY_ALIASES = {
    # español
    "lun": 0, "lunes": 0,
    "mar": 1, "martes": 1,
    "mie": 2, "mié": 2, "miercoles": 2, "miércoles": 2,
    "jue": 3, "jueves": 3,
    "vie": 4, "viernes": 4,
    "sab": 5, "sáb": 5, "sabado": 5, "sábado": 5,
    "dom": 6, "domingo": 6,
    # inglés
    "mon": 0, "monday": 0,
    "tue": 1, "tuesday": 1,
    "wed": 2, "wednesday": 2,
    "thu": 3, "thursday": 3,
    "fri": 4, "friday": 4,
    "sat": 5, "saturday": 5,
    "sun": 6, "sunday": 6,
}
# 🔁 clave textual en el mismo orden que usamos en views.py
_DOW_KEYS = ["lun", "mar", "mie", "jue", "vie", "sab", "dom"]

def _hhmm(s: str) -> Optional[str]:
    s = (s or "").strip()
    if not s:
        return None
    m = re.match(r"^(\d{1,2})(?::?(\d{1,2}))?$", s)
    if not m:
        return None
    hh = int(m.group(1))
    mm = int(m.group(2) or 0)
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    return f"{hh:02d}:{mm:02d}"

def _now_local(tz=None):
    return timezone.localtime(timezone.now(), tz) if tz else timezone.localtime()

class Perfil(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="perfil")

    # Identidad
    alias = models.CharField("Alias / Nombre a mostrar", max_length=80, blank=True)
    avatar = models.ImageField(upload_to="avatars/%Y/%m/", blank=True, null=True)
    bio = models.TextField("Bio", blank=True)

    # Ubicación
    ciudad = models.CharField(max_length=80, blank=True)
    provincia = models.CharField(max_length=80, blank=True)
    pais = models.CharField(max_length=80, blank=True)

    # Contacto (Premium)
    telefono = models.CharField(max_length=32, blank=True)
    whatsapp = models.BooleanField(default=False, help_text="Usar teléfono para WhatsApp")
    sitio_web = models.URLField(blank=True)
    mostrar_email = models.BooleanField(default=False)

    # Redes sociales (Premium)
    instagram = models.URLField("Instagram", blank=True)
    facebook  = models.URLField("Facebook", blank=True)
    tiktok    = models.URLField("TikTok", blank=True)
    x_twitter = models.URLField("X / Twitter", blank=True)
    youtube   = models.URLField("YouTube", blank=True)
    linkedin  = models.URLField("LinkedIn", blank=True)
    telegram  = models.URLField("Telegram", blank=True)

    # ===== PERFIL PRO =====
    # Puede almacenar:
    #  - claves numéricas "0".."6" (0=lun) con valores ["09:00-13:00","16:00-20:00"]
    #  - claves textuales "lun".."dom" con valores ["09:00-13:00"] o [["09:00","13:00"]]
    horario_json   = models.JSONField(default=dict, blank=True)
    pagos_json     = models.JSONField(default=list, blank=True)
    servicios_json = models.JSONField(default=list, blank=True)
    zona_text = models.CharField(max_length=120, blank=True)  # ej. "CABA y GBA norte"
    radio_km  = models.PositiveIntegerField(default=0)
    cta_label      = models.CharField(max_length=40, blank=True)   # ej. "Solicitar cotización"
    cta_preset_msg = models.CharField(max_length=240, blank=True)  # mensaje prearmado
    politica = models.CharField(max_length=240, blank=True)        # cambios/garantía
    email_ok = models.BooleanField(default=False)
    phone_ok = models.BooleanField(default=False)
    doc_ok   = models.BooleanField(default=False)

    # Fechas
    creado = models.DateTimeField(default=timezone.now, editable=False)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["user"]),
        ]

    def __str__(self):
        return f"Perfil @{self.user.username}"

    # ===== Helpers de Perfil Pro =====
    def _raw_for_day(self, weekday: int) -> List[Any]:
        """
        Devuelve la lista cruda de rangos para 'weekday':
        Busca en horario_json tanto por clave numérica ("0"..) como textual ("lun"..).
        """
        if not isinstance(self.horario_json, dict):
            return []
        txt_key = _DOW_KEYS[weekday]
        return (
            self.horario_json.get(str(weekday))
            or self.horario_json.get(weekday)          # por si quedó guardado como int
            or self.horario_json.get(txt_key)
            or self.horario_json.get(txt_key.upper())
            or self.horario_json.get(txt_key.capitalize())
            or []
        )

    def _day_ranges_for(self, weekday: int) -> List[Tuple[str, str]]:
        """
        Devuelve rangos [("09:00","13:00"), ...] para weekday (0=lun ... 6=dom).

        Acepta items como:
          - "09:00-13:00"
          - ["09:00","13:00"]
          - {"opens":"09:00","closes":"13:00"}  (tolerado)
        """
        raw = self._raw_for_day(weekday)
        out: List[Tuple[str, str]] = []

        for item in raw:
            a = b = None
            if isinstance(item, str) and "-" in item:
                p1, p2 = item.split("-", 1)
                a, b = _hhmm(p1), _hhmm(p2)
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                a, b = _hhmm(str(item[0])), _hhmm(str(item[1]))
            elif isinstance(item, dict):
                a = _hhmm(item.get("opens") or item.get("open") or item.get("desde") or item.get("a"))
                b = _hhmm(item.get("closes") or item.get("close") or item.get("hasta") or item.get("b"))
            if a and b:
                out.append((a, b))

        return out

    def abierto_ahora(self, now: Optional[datetime] = None, tz=None) -> bool:
        """
        True si está abierto según horario_json, incluyendo rangos que cruzan medianoche (ej: 22:00–02:00).
        Revisa hoy y, si corresponde, rangos del día anterior que se extienden a la madrugada del día actual.
        """
        if not self.horario_json:
            return False

        curr = _now_local(tz) if now is None else (timezone.localtime(now, tz) if timezone.is_aware(now) else now)
        tnow = curr.time()
        wd = curr.weekday()

        # 1) Revisar hoy
        for ha, hb in self._day_ranges_for(wd):
            h1 = time(int(ha[:2]), int(ha[3:]))
            h2 = time(int(hb[:2]), int(hb[3:]))
            if h2 <= h1:
                # Cruza medianoche: abierto si ahora >= h1 o ahora <= h2
                if tnow >= h1 or tnow <= h2:
                    return True
            else:
                if h1 <= tnow <= h2:
                    return True

        # 2) Revisar si el día anterior se extendía a hoy
        prev = (wd - 1) % 7
        for ha, hb in self._day_ranges_for(prev):
            h1 = time(int(ha[:2]), int(ha[3:]))
            h2 = time(int(hb[:2]), int(hb[3:]))
            if h2 <= h1 and tnow <= h2:
                return True

        return False

    # --- Extras canónicos útiles para templates/SEO (no obligatorios) ---
    def week_ranges_canonical(self) -> Dict[str, List[List[str]]]:
        """
        Devuelve {'lun':[['09:00','13:00'], ...], ...} a partir de horario_json
        sin importar cómo se haya guardado (numérico o textual, string o lista).
        """
        out: Dict[str, List[List[str]]] = {k: [] for k in _DOW_KEYS}
        for i, k in enumerate(_DOW_KEYS):
            arr = []
            for a, b in self._day_ranges_for(i):
                arr.append([a, b])
            out[k] = arr
        return out

    def opening_hours_schema(self) -> List[Dict[str, str]]:
        """
        Genera OpeningHoursSpecification listo para JSON-LD.
        Maneja rangos que cruzan medianoche dividiéndolos en dos días.
        """
        name_map = {
            "lun": "Monday", "mar": "Tuesday", "mie": "Wednesday",
            "jue": "Thursday", "vie": "Friday", "sab": "Saturday", "dom": "Sunday",
        }
        out: List[Dict[str, str]] = []
        table = self.week_ranges_canonical()
        for k in _DOW_KEYS:
            for a, b in table.get(k, []):
                if a <= b:
                    out.append({"@type": "OpeningHoursSpecification", "dayOfWeek": name_map[k], "opens": a, "closes": b})
                else:
                    # en práctica no debería ocurrir aquí porque normalizamos "hh:mm"
                    out.append({"@type": "OpeningHoursSpecification", "dayOfWeek": name_map[k], "opens": a, "closes": "23:59"})
                    next_idx = (_DOW_KEYS.index(k) + 1) % 7
                    next_k = _DOW_KEYS[next_idx]
                    out.append({"@type": "OpeningHoursSpecification", "dayOfWeek": name_map[next_k], "opens": "00:00", "closes": b})
        return out

    def pagos_badges(self) -> List[str]:
        """Normaliza y devuelve medios de pago."""
        if not isinstance(self.pagos_json, list):
            return []
        norm = []
        for x in self.pagos_json:
            if not x:
                continue
            s = str(x).strip().lower()
            if s in {"mp", "mercadopago", "mercado pago", "mercado-pago"}:
                s = "Mercado Pago"
            elif s in {"efectivo", "cash"}:
                s = "Efectivo"
            elif s in {"transferencia", "transfer", "transferencia bancaria"}:
                s = "Transferencia"
            elif s in {"tarjeta", "tarjeta de credito", "tarjeta de crédito", "debito", "crédito", "credito"}:
                s = "Tarjeta"
            else:
                s = s.title()
            if s not in norm:
                norm.append(s)
        return norm

    def servicios_list(self) -> List[str]:
        if not isinstance(self.servicios_json, list):
            return []
        out = []
        for s in self.servicios_json:
            v = (str(s) if s is not None else "").strip()
            if v:
                t = v[:40]
                if t not in out:
                    out.append(t)
        return out

    def cobertura_display(self) -> str:
        """
        Devuelve sólo el texto de alcance (sin prefijo “Zona:”).
        La etiqueta visible se maneja en los templates como “Ubicación y alcance”.
        """
        base = (self.zona_text or "").strip()
        if self.radio_km:
            if base:
                return f"{base} · {self.radio_km} km"
            return f"Radio {self.radio_km} km"
        return base

    def social_links(self) -> Dict[str, str]:
        out = {}
        for k in ("instagram", "facebook", "tiktok", "x_twitter", "youtube", "linkedin", "telegram"):
            val = getattr(self, k, "") or ""
            if val:
                out[k] = val
        if self.sitio_web:
            out["web"] = self.sitio_web
        return out

    def same_as(self) -> List[str]:
        """Lista de URLs para schema.org sameAs."""
        return list(self.social_links().values())

    def profile_score(self) -> int:
        """
        Score simple 0..100 para barra de completitud.
        Suma por: alias/bio/avatar/ubicación/telefono/red/horario/pagos/servicios/política.
        """
        pts = 0
        def has(v): return bool(v and (str(v).strip() if isinstance(v, str) else v))
        if has(self.alias): pts += 10
        if self.avatar: pts += 10
        if has(self.bio): pts += 10
        if has(self.ciudad) or has(self.provincia) or has(self.pais): pts += 10
        if has(self.telefono): pts += 10
        if self.social_links(): pts += 10
        if isinstance(self.horario_json, dict) and any(self.horario_json.values()): pts += 10
        if self.pagos_badges(): pts += 10
        if self.servicios_list(): pts += 10
        if has(self.politica): pts += 10
        return min(100, pts)


# =========================
# Cotizaciones
# =========================
class Cotizacion(models.Model):
    TIPO_CHOICES = [("oficial", "Oficial"), ("blue", "Blue")]
    tipo = models.CharField(max_length=10, choices=TIPO_CHOICES)
    valor = models.DecimalField(max_digits=12, decimal_places=2)
    fecha = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-fecha"]

    def __str__(self) -> str:
        return f"{self.tipo} {self.valor} ({self.fecha:%Y-%m-%d %H:%M})"


# =========================
# Alertas de búsqueda
# =========================
class SearchAlert(models.Model):
    FREQ_CHOICES = (
        ("daily", "Diaria"),
        ("weekly", "Semanal"),
    )

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="alertas")
    q = models.CharField("Texto", max_length=200, blank=True)
    categoria = models.ForeignKey('App1.Categoria', null=True, blank=True, on_delete=models.SET_NULL)
    precio_min = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    precio_max = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    provincia = models.CharField(max_length=80, blank=True)
    frecuencia = models.CharField(max_length=10, choices=FREQ_CHOICES, default="daily")
    is_active = models.BooleanField(default=True)
    last_sent = models.DateTimeField(null=True, blank=True)
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-creado",)

    def __str__(self):
        base = self.q or "Sin texto"
        cat = f" / {self.categoria.nombre}" if self.categoria else ""
        return f"[{self.user.username}] {base}{cat}"


# =========================
# Suscripciones / Membresías
# =========================
class Subscription(models.Model):
    PLAN_CHOICES = (
        ("BASIC", "Básico"),
        ("PREMIUM", "Premium"),
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="subscriptions",
        db_index=True,
    )
    plan = models.CharField(max_length=10, choices=PLAN_CHOICES, default="BASIC", db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)

    # Ventana de vigencia
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True)  # null = sin vencimiento

    notes = models.TextField(blank=True)

    # Auditoría
    activated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="subscriptions_activated",
    )
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created",)
        indexes = [
            models.Index(fields=["user", "plan", "is_active", "starts_at", "ends_at"]),
        ]

    def __str__(self) -> str:
        u = getattr(self.user, "username", "user")
        return f"{u} · {self.plan} · {'activa' if self.is_active else 'inactiva'}"

    @property
    def is_current(self) -> bool:
        now = timezone.now()
        if not self.is_active:
            return False
        if self.starts_at and self.starts_at > now:
            return False
        if self.ends_at and self.ends_at < now:
            return False
        return True
