# Mensajeria/routing.py
from django.urls import path
from .consumers import MensajesConsumer

# NOTA: no nos incluimos a nosotros mismos; definimos las rutas concretas de la app.
websocket_urlpatterns = [
    path("ws/mensajes/<int:conv_id>/", MensajesConsumer.as_asgi(), name="ws_mensajes"),
]
