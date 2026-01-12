# Mensajeria/migrations/0004_perf_indexes.py
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [
        ("Mensajeria", "0003_alter_mensaje_adjunto_alter_mensaje_cuerpo"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="conversacion",
            index=models.Index(fields=["vendedor", "actualizado"], name="conv_vend_act_idx"),
        ),
        migrations.AddIndex(
            model_name="conversacion",
            index=models.Index(fields=["comprador", "actualizado"], name="conv_comp_act_idx"),
        ),
        migrations.AddIndex(
            model_name="mensaje",
            index=models.Index(fields=["conversacion", "creado"], name="msg_conv_creado_idx"),
        ),
        migrations.AddIndex(
            model_name="mensaje",
            index=models.Index(fields=["conversacion", "autor"], name="msg_conv_autor_idx"),
        ),
        migrations.AddIndex(
            model_name="mensaje",
            index=models.Index(fields=["conversacion", "leido_por_vendedor"], name="msg_conv_lpv_idx"),
        ),
        migrations.AddIndex(
            model_name="mensaje",
            index=models.Index(fields=["conversacion", "leido_por_comprador"], name="msg_conv_lpc_idx"),
        ),
    ]
