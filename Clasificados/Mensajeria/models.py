# Mensajeria/models.py
from __future__ import annotations
from pathlib import Path
from django.db import models
from django.db.models import Q
from django.contrib.auth.models import User


def user_id(u: User | int) -> int:
    return u if isinstance(u, int) else getattr(u, "id", 0)


class Conversacion(models.Model):
    """Conversación 1 a 1 entre comprador y vendedor, opcionalmente asociada a un anuncio."""
    anuncio = models.ForeignKey(
        "App1.Anuncio", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="conversaciones"
    )
    vendedor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="conversaciones_como_vendedor")
    comprador = models.ForeignKey(User, on_delete=models.CASCADE, related_name="conversaciones_como_comprador")
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "conversación"
        verbose_name_plural = "conversaciones"
        unique_together = (("anuncio", "vendedor", "comprador"),)
        ordering = ("-actualizado",)
        indexes = [
            models.Index(fields=["vendedor", "actualizado"]),
            models.Index(fields=["comprador", "actualizado"]),
        ]

    def __str__(self):
        base = f"{self.comprador} ↔ {self.vendedor}"
        if self.anuncio:
            base += f" — {self.anuncio.titulo}"
        return base

    def participante(self, user: User) -> bool:
        return user_id(user) in (self.vendedor_id, self.comprador_id)

    def contraparte(self, user: User) -> User | None:
        if user_id(user) == self.vendedor_id:
            return self.comprador
        if user_id(user) == self.comprador_id:
            return self.vendedor
        return None


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
PDF_EXTS = {".pdf"}


class Mensaje(models.Model):
    conversacion = models.ForeignKey(Conversacion, on_delete=models.CASCADE, related_name="mensajes")
    autor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="mensajes_autor")
    cuerpo = models.TextField(blank=True)
    # OJO: no cambiamos upload_to para no romper rutas existentes
    adjunto = models.FileField(upload_to="chat_adjuntos/%Y/%m/", null=True, blank=True)

    creado = models.DateTimeField(auto_now_add=True)

    # Flags de lectura (conversaciones de 2 participantes)
    leido_por_vendedor = models.BooleanField(default=False)
    leido_por_comprador = models.BooleanField(default=False)

    class Meta:
        verbose_name = "mensaje"
        verbose_name_plural = "mensajes"
        ordering = ("creado",)
        indexes = [
            # Lista del hilo por tiempo
            models.Index(fields=["conversacion", "creado"]),
            # Cálculo de unread/lecturas y filtros por autor
            models.Index(fields=["conversacion", "autor"]),
            models.Index(fields=["conversacion", "leido_por_vendedor"]),
            models.Index(fields=["conversacion", "leido_por_comprador"]),
        ]
        # Garantiza a nivel DB que no se guarden mensajes vacíos (sin cuerpo ni adjunto)
        constraints = [
            models.CheckConstraint(
                name="mensaje_no_vacio",
                check=~(Q(cuerpo="") & Q(adjunto__isnull=True)),
            )
        ]

    def __str__(self):
        return f"{self.autor}: {self.cuerpo[:40]}"

    def save(self, *args, **kwargs):
        # Normaliza espacios
        self.cuerpo = (self.cuerpo or "").strip()
        super().save(*args, **kwargs)

    # -------- helpers de lectura --------
    def marcar_leido_por(self, user: User):
        if user_id(user) == self.conversacion.vendedor_id and not self.leido_por_vendedor:
            self.leido_por_vendedor = True
            self.save(update_fields=["leido_por_vendedor"])
        elif user_id(user) == self.conversacion.comprador_id and not self.leido_por_comprador:
            self.leido_por_comprador = True
            self.save(update_fields=["leido_por_comprador"])

    @property
    def leido_por_otro(self) -> bool:
        """Si el autor fue vendedor -> chequea comprador, y viceversa."""
        if self.autor_id == self.conversacion.vendedor_id:
            return self.leido_por_comprador
        return self.leido_por_vendedor

    # -------- helpers de adjuntos --------
    @property
    def has_attachment(self) -> bool:
        return bool(self.adjunto)

    @property
    def attachment_name(self) -> str:
        return Path(self.adjunto.name).name if self.adjunto else ""

    @property
    def attachment_ext(self) -> str:
        return Path(self.adjunto.name).suffix.lower() if self.adjunto else ""

    @property
    def is_image(self) -> bool:
        return self.attachment_ext in IMAGE_EXTS

    @property
    def is_pdf(self) -> bool:
        return self.attachment_ext in PDF_EXTS

    @property
    def attachment_url(self) -> str:
        try:
            return self.adjunto.url if self.adjunto else ""
        except Exception:
            return ""

    @property
    def created_ts(self) -> int:
        try:
            from django.utils.timezone import localtime
            return int(localtime(self.creado).timestamp())
        except Exception:
            return 0
