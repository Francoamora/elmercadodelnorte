# App1/migrations/0016_alter_categoria_options_alter_cotizacion_options_and_more.py
from django.db import migrations, models
from django.db.models import Q
from django.utils.text import slugify
import uuid


def populate_categoria_subcategoria_slugs(apps, schema_editor):
    Categoria = apps.get_model("App1", "Categoria")
    Subcategoria = apps.get_model("App1", "Subcategoria")

    # --------- Categoría (UNIQUE) ----------
    existing_cat_slugs = set(
        Categoria.objects.exclude(Q(slug__isnull=True) | Q(slug=""))
        .values_list("slug", flat=True)
    )

    def unique_cat_slug(base_text):
        base = slugify(base_text) or "categoria"
        slug = base
        if slug in existing_cat_slugs:
            slug = f"{base}-{str(uuid.uuid4())[:4]}"
            while slug in existing_cat_slugs:
                slug = f"{base}-{str(uuid.uuid4())[:4]}"
        existing_cat_slugs.add(slug)
        return slug

    for c in Categoria.objects.filter(Q(slug__isnull=True) | Q(slug="")):
        nombre = c.nombre or f"categoria-{c.pk}"
        c.slug = unique_cat_slug(nombre)
        c.save(update_fields=["slug"])

    # --------- Subcategoría (NO unique a nivel modelo) ----------
    # Igual las poblamos prolijas
    for s in Subcategoria.objects.filter(Q(slug__isnull=True) | Q(slug="")):
        base = s.nombre or f"subcategoria-{s.pk}"
        s.slug = slugify(base) or f"subcategoria-{s.pk}"
        s.save(update_fields=["slug"])


class Migration(migrations.Migration):

    dependencies = [
        ("App1", "0015_fix_anuncio_vendedor"),
    ]

    operations = [
        # --- Limpiezas / renombres de tu estado previo ---
        # Si existían estas columnas/constraint en tu BD, las eliminamos:
        migrations.RemoveConstraint(
            model_name="favorito",
            name="uniq_user_anuncio_fav",
        ),
        migrations.RemoveField(
            model_name="anuncio",
            name="destacado_hasta",
        ),
        migrations.RemoveField(
            model_name="anuncio",
            name="portada_thumb",
        ),
        migrations.RemoveField(
            model_name="imagenanuncio",
            name="thumb",
        ),
        migrations.RemoveField(
            model_name="perfil",
            name="actualizado",
        ),
        migrations.RemoveField(
            model_name="perfil",
            name="creado",
        ),

        # --- Slugs en catálogo (paso seguro: crear como NULL/NO unique) ---
        migrations.AddField(
            model_name="categoria",
            name="slug",
            field=models.SlugField(max_length=140, null=True, blank=True),
        ),
        migrations.AddField(
            model_name="subcategoria",
            name="slug",
            field=models.SlugField(max_length=140, null=True, blank=True),
        ),

        # Poblar slugs para existentes (evita colisiones)
        migrations.RunPython(populate_categoria_subcategoria_slugs, migrations.RunPython.noop),

        # Endurecer schema: ahora sí, UNIQUE + NOT NULL en Categoria.slug
        migrations.AlterField(
            model_name="categoria",
            name="slug",
            field=models.SlugField(max_length=140, unique=True, blank=True),
        ),
        # Y NOT NULL (sin unique) en Subcategoria.slug (coincide con el modelo actual)
        migrations.AlterField(
            model_name="subcategoria",
            name="slug",
            field=models.SlugField(max_length=140, blank=True),
        ),

        # Volvemos a crear el constraint de favoritos con el nombre nuevo
        migrations.AddConstraint(
            model_name="favorito",
            constraint=models.UniqueConstraint(fields=("user", "anuncio"), name="uniq_fav_user_anuncio"),
        ),
    ]
