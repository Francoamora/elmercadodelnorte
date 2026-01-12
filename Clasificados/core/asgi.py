# core/asgi.py
import os
from django.conf import settings
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack
from channels.security.websocket import AllowedHostsOriginValidator

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")

django_asgi_app = get_asgi_application()

# Rutas de WebSocket (de la app Mensajeria)
from Mensajeria.routing import websocket_urlpatterns  # noqa: E402

application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": AllowedHostsOriginValidator(
        AuthMiddlewareStack(
            URLRouter(websocket_urlpatterns)
        )
    ),
})

# En desarrollo, servir /static/ con Daphne
if settings.DEBUG:
    try:
        from django.contrib.staticfiles.handlers import ASGIStaticFilesHandler
        application = ASGIStaticFilesHandler(application)
    except Exception:
        pass
