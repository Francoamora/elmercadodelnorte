# App1/editor_urls.py
from django.urls import path
from . import editor_views as views

app_name = "editor"

urlpatterns = [
    # Panel
    path("", views.dashboard, name="dashboard"),

    # Categorías
    path("categorias/", views.categorias_list, name="categorias_list"),
    path("categorias/nueva/", views.categoria_create, name="categoria_create"),
    path("categorias/<int:pk>/editar/", views.categoria_edit, name="categoria_edit"),

    # Subcategorías
    path("subcategorias/", views.subcategorias_list, name="subcategorias_list"),
    path("subcategorias/nueva/", views.subcategoria_create, name="subcategoria_create"),
    path("subcategorias/<int:pk>/editar/", views.subcategoria_edit, name="subcategoria_edit"),

    # Anuncios (moderación)
    path("anuncios/", views.anuncios_list, name="anuncios_list"),
    path("anuncios/<int:pk>/toggle-activo/", views.anuncio_toggle_activo, name="anuncio_toggle_activo"),
    path("anuncios/<int:pk>/toggle-destacado/", views.anuncio_toggle_destacado, name="anuncio_toggle_destacado"),
    path("anuncios/<int:pk>/aprobar/", views.anuncio_aprobar, name="anuncio_aprobar"),
    path("anuncios/<int:pk>/rechazar/", views.anuncio_rechazar, name="anuncio_rechazar"),

    # Suscripciones
    path("suscripciones/", views.subs_list, name="subs_list"),
    path("suscripciones/nueva/", views.subs_create, name="subs_create"),
    path("suscripciones/<int:pk>/editar/", views.subs_edit, name="subs_edit"),
    path("suscripciones/<int:pk>/toggle/", views.subs_toggle_active, name="subs_toggle_active"),
]
