from django.apps import AppConfig


class App1Config(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "App1"

    def ready(self) -> None:
        # Carga señales del app al iniciar
        from . import signals  # noqa: F401

