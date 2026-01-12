# App1/migrations/0014_slug_and_cotizacion_updates.py
from django.db import migrations, models
from django.db.models import Q
from django.utils.text import slugify
import django.utils.timezone
import uuid


def populate_anuncio_slugs(apps, schema_editor):
    Anuncio = apps.get_model("App1", "Anuncio")

    existing = set(
        Anuncio.objects
        .exclude(Q(slug__isnull=True) | Q(slug=""))
        .values_list("slug", flat=True)
    )

    def unique_slug(base):
        base = slugify(base) or "anuncio"
        slug = base
        if slug in existing:
            slug = f"{base}-{str(uuid.uuid4())[:4]}"
            while slug in existing:
                slug = f"{base}-{str(uuid.uuid4())[:4]}"
        existing.add(slug)
        return slug

    for a in Anuncio.objects.filter(Q(slug__isnull=True) | Q(slug="")):
        titulo = a.titulo or f"anuncio-{a.pk}"
        a.slug = unique_slug(titulo)
        a.save(update_fields=["slug"])


class Migration(migrations.Migration):

    dependencies = [
        ("App1", "0013_alter_cotizacion_options_remove_cotizacion_fuente_and_more"),
    ]

    operations = [
        # Si en tu BD todavía existe 'actualizado' en Cotizacion, lo renombramos:
        migrations.RenameField(
            model_name="cotizacion",
            old_name="actualizado",
            new_name="fecha",
        ),

        # Aseguramos default para evitar prompts si hay filas viejas
        migrations.AlterField(
            model_name="cotizacion",
            name="fecha",
            field=models.DateTimeField(default=django.utils.timezone.now),
        ),

        # Rellenamos slugs faltantes en Anuncio (antes de volverlo NOT NULL/único)
        migrations.RunPython(populate_anuncio_slugs, migrations.RunPython.noop),

        # Alineamos definición del campo slug (NOT NULL + unique + blank=True)
        migrations.AlterField(
            model_name="anuncio",
            name="slug",
            field=models.SlugField(max_length=255, unique=True, blank=True),
        ),
    ]
