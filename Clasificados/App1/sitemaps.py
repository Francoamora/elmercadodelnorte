# App1/sitemaps.py
from __future__ import annotations

from django.contrib.sitemaps import Sitemap
from django.db.models import Max, Q
from django.urls import reverse

from .models import Anuncio, Categoria


class AnuncioSitemap(Sitemap):
    changefreq = "daily"
    priority = 0.8

    def items(self):
        # Solo anuncios públicos
        return (
            Anuncio.objects.filter(activo=True)
            .only("slug", "creado", "actualizado")
            .order_by("-creado")
        )

    def lastmod(self, obj: Anuncio):
        # Usamos actualizado si existe; si no, creado
        return getattr(obj, "actualizado", None) or getattr(obj, "creado", None)

    def location(self, obj: Anuncio):
        return obj.get_absolute_url()


class CategoriaSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.5

    def items(self):
        # Todas las categorías (aunque no tengan anuncios)
        return Categoria.objects.all().only("id")

    def lastmod(self, obj: Categoria):
        # Último anuncio activo dentro de la categoría (si existe)
        agg = (
            Anuncio.objects.filter(activo=True, categoria=obj)
            .aggregate(m=Max("actualizado"))
        )
        return agg.get("m")

    def location(self, obj: Categoria):
        return reverse("App1:anuncios_por_categoria", args=[obj.id])
