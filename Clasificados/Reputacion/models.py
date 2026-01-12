from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator

# Ojo: referenciamos el modelo de Anuncio sin importar App1.models completo
# usando app_label y model_name para evitar dependencias circulares.
class Review(models.Model):
    ESTADOS = (
        ('publicado', 'Publicado'),
        ('pendiente', 'Pendiente'),
        ('oculto', 'Oculto'),
    )

    vendedor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reviews_recibidas'
    )
    comprador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reviews_realizadas'
    )
    anuncio = models.ForeignKey(
        'App1.Anuncio',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='reviews'
    )

    puntuacion = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    titulo = models.CharField(max_length=120, blank=True)
    comentario = models.TextField(blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default='publicado')

    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'rep_review'
        ordering = ['-creado']
        constraints = [
            models.UniqueConstraint(
                fields=['comprador', 'anuncio'],
                name='uniq_review_comprador_anuncio'
            )
        ]
        indexes = [
            models.Index(fields=['vendedor', 'estado', 'creado'], name='idx_rev_vend_estado_creado'),
        ]

    def __str__(self):
        who = self.comprador.username if self.comprador_id else 'anon'
        vend = self.vendedor.username if self.vendedor_id else 'sin_vendedor'
        return f'Review {self.puntuacion}★ de {who} a {vend}'
