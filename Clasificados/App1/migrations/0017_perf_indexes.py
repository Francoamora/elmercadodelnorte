# App1/migrations/0017_perf_indexes.py
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("App1", "0016_alter_categoria_options_alter_cotizacion_options_and_more"),
    ]

    operations = [
        # Búsquedas por activos recientes
        migrations.AddIndex(
            model_name="anuncio",
            index=models.Index(
                fields=["activo", "creado"], name="idx_anuncio_activo_creado"
            ),
        ),
        # Listados por categoría con rango de precio
        migrations.AddIndex(
            model_name="anuncio",
            index=models.Index(
                fields=["activo", "categoria", "precio"],
                name="idx_anuncio_act_cat_precio",
            ),
        ),
        # Navegación por categoría/subcategoría ordenado por fecha
        migrations.AddIndex(
            model_name="anuncio",
            index=models.Index(
                fields=["categoria", "subcategoria", "creado"],
                name="idx_anuncio_cat_sub_creado",
            ),
        ),
        # Vista del vendedor: sus anuncios activos y recientes
        migrations.AddIndex(
            model_name="anuncio",
            index=models.Index(
                fields=["vendedor", "activo", "creado"],
                name="idx_anuncio_vend_act_creado",
            ),
        ),
        # Filtros por precio (gte/lte)
        migrations.AddIndex(
            model_name="anuncio",
            index=models.Index(fields=["precio"], name="idx_anuncio_precio"),
        ),
    ]
