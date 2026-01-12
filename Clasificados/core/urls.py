# core/urls.py
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.sitemaps.views import index as sitemap_index, sitemap as sitemap_section

from App1 import views as app_views
from App1.sitemaps import AnuncioSitemap, CategoriaSitemap

sitemaps = {
    "anuncios": AnuncioSitemap,
    "categorias": CategoriaSitemap,
}

urlpatterns = [
    path("admin/", admin.site.urls),

    # App principal (namespace App1)
    path("", include(("App1.urls", "App1"), namespace="App1")),

    # Panel Editor (interno)
    path("editor/", include(("App1.editor_urls", "editor"), namespace="editor")),

    # Mensajería interna
    path("mensajes/", include(("Mensajeria.urls", "mensajeria"), namespace="mensajeria")),

    # Auth
    path("accounts/", include("django.contrib.auth.urls")),
    path("accounts/signup/", app_views.signup, name="signup"),

    # SEO: índice + secciones (con sitemap_url_name explícito)
    path(
        "sitemap.xml",
        sitemap_index,
        {"sitemaps": sitemaps, "sitemap_url_name": "sitemap-section"},
        name="sitemap",
    ),
    path(
        "sitemap-<section>.xml",
        sitemap_section,
        {"sitemaps": sitemaps},
        name="sitemap-section",
    ),

    # robots.txt
    path("robots.txt", app_views.robots_txt, name="robots_txt"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
