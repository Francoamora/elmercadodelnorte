# App1/migrations/0015_fix_anuncio_vendedor.py
from django.db import migrations, models
from django.conf import settings
import django.db.models.deletion


def assign_missing_vendedor(apps, schema_editor):
    Anuncio = apps.get_model("App1", "Anuncio")
    User = apps.get_model("auth", "User")

    # Elegimos un usuario existente o creamos placeholder
    user = (
        User.objects.filter(is_superuser=True).order_by("id").first()
        or User.objects.filter(is_staff=True).order_by("id").first()
        or User.objects.order_by("id").first()
    )
    if not user:
        user = User.objects.create(username="publicalo_placeholder", email="", is_active=False)

    # Seteamos vendedor donde está NULL
    Anuncio.objects.filter(vendedor__isnull=True).update(vendedor=user)


class Migration(migrations.Migration):

    dependencies = [
        ("App1", "0014_slug_and_cotizacion_updates"),
    ]

    operations = [
        # 1) Poblar vendedor faltante
        migrations.RunPython(assign_missing_vendedor, migrations.RunPython.noop),

        # 2) Forzar NO NULL en el FK
        migrations.AlterField(
            model_name="anuncio",
            name="vendedor",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
