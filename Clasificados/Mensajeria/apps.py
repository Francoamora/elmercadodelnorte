# Mensajeria/apps.py
from django.apps import AppConfig

class MensajeriaConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'Mensajeria'
    verbose_name = "Mensajería interna"

    def ready(self):
        # Registrar señales (antivirus)
        try:
            from . import signals  # noqa: F401
        except Exception:
            # No romper arranque si falta dependencia de AV
            pass
