# App1/urls.py
from django.urls import path
from . import views
from .views_compare import comparar

# ⭐ Reputación
from Reputacion import views as rep_views

app_name = "App1"

urlpatterns = [
    # Home + listados
    path("", views.home, name="home"),
    path("categorias/", views.categorias_index, name="categorias"),
    path("c/<int:cat_id>/", views.anuncios_por_categoria, name="anuncios_por_categoria"),

    # Destacados
    path("destacados/", views.destacados, name="destacados"),

    # Detalle
    path("a/<slug:slug>/", views.detalle_anuncio, name="detalle"),
    path("a/id/<int:pk>/", views.detalle_por_id, name="detalle_por_id"),

    # Publicar / Editar
    path("publicar/", views.publicar_anuncio, name="publicar"),
    path("a/<slug:slug>/editar/", views.editar_anuncio, name="editar_anuncio"),

    # AJAX
    path("ajax/subcategorias/", views.ajax_subcategorias, name="ajax_subcategorias"),

    # Perfil / Vendedor
    path("u/<str:username>/", views.vendedor_anuncios, name="vendedor"),
    path("perfil/editar/", views.editar_perfil, name="editar_perfil"),
    path("mis-anuncios/", views.mis_anuncios, name="mis_anuncios"),

    # ⭐ Valoraciones — HTML (páginas)
    path("u/<str:username>/valoraciones/", views.valoraciones_lista, name="vendedor_valoraciones"),
    path("u/<str:username>/valorar/", views.valoracion_form, name="vendedor_valorar"),

    # ⭐ Valoraciones — API JSON (rutas separadas para no chocar con HTML)
    path("api/users/<str:username>/valoraciones/", rep_views.vendedor_reviews, name="api_vendedor_valoraciones"),
    path("api/users/<str:username>/valorar/", rep_views.crear_review, name="api_vendedor_valorar"),

    # Favoritos
    path("favoritos/", views.lista_favoritos, name="favoritos"),
    path("fav/toggle/<int:anuncio_id>/", views.toggle_favorito, name="toggle_favorito"),

    # Comentarios / Contacto
    path("a/<slug:slug>/comentar/", views.comentar_anuncio, name="comentar"),
    path("a/<slug:slug>/contactar/", views.contactar_vendedor, name="contactar_vendedor"),

    # Comparador v1
    path("comparar/", comparar, name="comparar"),

    # Herramientas
    path("herramientas/transferencia/", views.transferencia_calculadora, name="transferencia_calc"),

    # Alertas de búsqueda
    path("alertas/", views.alertas_list, name="alertas_list"),
    path("alertas/crear/", views.alerta_crear, name="alerta_crear"),
    path("alertas/probar/<int:pk>/", views.alerta_probar, name="alerta_probar"),
    path("alertas/toggle/<int:pk>/", views.alerta_toggle, name="alerta_toggle"),
    path("alertas/eliminar/<int:pk>/", views.alerta_eliminar, name="alerta_eliminar"),

    # robots.txt
    path("robots.txt", views.robots_txt, name="robots_txt"),
]
