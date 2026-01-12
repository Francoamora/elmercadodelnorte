# core/routing.py
from django.urls import path, include

websocket_urlpatterns = [
    path("ws/", include("Mensajeria.routing")),  # delega a la app
]
