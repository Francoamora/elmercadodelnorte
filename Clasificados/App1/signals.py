# App1/signals.py
from __future__ import annotations

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models.signals import post_save, post_migrate
from django.db.utils import OperationalError, ProgrammingError
from django.dispatch import receiver

User = get_user_model()


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
def _perfil_defaults_for(user) -> dict:
    """
    Defaults seguros para Perfil en función de los campos disponibles.
    Evita reventar si el modelo cambia entre entornos/versiones.
    """
    Perfil = apps.get_model("App1", "Perfil")
    field_names = {f.name for f in Perfil._meta.get_fields()}

    defaults = {}
    if "alias" in field_names:
        defaults["alias"] = getattr(user, "username", "") or ""

    # Campos opcionales
    for opt_field, value in [
        ("mostrar_email", False),
        ("whatsapp", False),
        ("pais", ""),
        ("provincia", ""),
        ("ciudad", ""),
        ("bio", ""),
        ("sitio_web", ""),
        ("telefono", ""),
        # redes
        ("instagram", ""),
        ("facebook", ""),
        ("tiktok", ""),
        ("x_twitter", ""),
        ("youtube", ""),
        ("linkedin", ""),
        ("telegram", ""),
    ]:
        if opt_field in field_names:
            defaults[opt_field] = value
    return defaults


def _perfil_table_ready() -> bool:
    """
    Devuelve True si la tabla y TODAS las columnas del modelo Perfil
    existen en la base. Así evitamos SELECTs que fallen cuando el modelo
    tiene campos nuevos pero aún no aplicaste migraciones.
    """
    try:
        Perfil = apps.get_model("App1", "Perfil")
    except LookupError:
        return False

    table = Perfil._meta.db_table
    try:
        with connection.cursor() as cursor:
            tables = connection.introspection.table_names(cursor)
            if table not in tables:
                return False
            desc = connection.introspection.get_table_description(cursor, table)
            db_cols = {c.name for c in desc}
    except Exception:
        return False

    model_cols = {f.column for f in Perfil._meta.local_fields}
    # Si falta alguna columna del modelo en la tabla => no está listo
    return model_cols.issubset(db_cols)


# ---------------------------------------------------------------------
# Signals
# ---------------------------------------------------------------------
@receiver(post_save, sender=User, dispatch_uid="app1_create_perfil_for_new_user")
def create_perfil_for_new_user(sender, instance: User, created: bool, **kwargs):
    """
    Crea Perfil automáticamente al crear un usuario.
    También asegura que usuarios existentes tengan su Perfil.
    """
    # Si el esquema aún no está listo, salir silenciosamente
    if not _perfil_table_ready():
        return

    try:
        Perfil = apps.get_model("App1", "Perfil")
        Perfil.objects.get_or_create(user=instance, defaults=_perfil_defaults_for(instance))
    except (OperationalError, ProgrammingError):
        # DB no lista (p.ej., sin migraciones aplicadas)
        return


@receiver(post_migrate, dispatch_uid="app1_backfill_perfiles_after_migrate")
def backfill_perfiles_after_migrate(sender, **kwargs):
    """
    Tras aplicar migraciones del app App1, nos aseguramos de que todos los
    usuarios tengan Perfil. Cubre usuarios históricos.
    """
    # Ejecutar SOLO cuando se migró App1
    try:
        if getattr(sender, "name", None) != "App1":
            return
    except Exception:
        return

    # Si la tabla/columnas aún no están listas (p.ej., se corrió migrate sin makemigrations)
    if not _perfil_table_ready():
        return

    try:
        Perfil = apps.get_model("App1", "Perfil")
        # Iteramos usuarios y creamos perfil en los que falte
        for u in User.objects.all().only("id", "username"):
            Perfil.objects.get_or_create(user=u, defaults=_perfil_defaults_for(u))
    except (OperationalError, ProgrammingError):
        # Ante cualquier inconsistencia de esquema, no rompemos la migración.
        return
