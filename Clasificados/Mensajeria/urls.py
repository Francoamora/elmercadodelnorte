# Mensajeria/urls.py
from django.urls import path
from . import views

app_name = "mensajeria"

urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("hilo/<int:conv_id>/", views.thread, name="thread"),
    # crear/abrir conversación desde un anuncio
    path("nuevo/<int:anuncio_id>/", views.start_from_ad, name="start"),
]

