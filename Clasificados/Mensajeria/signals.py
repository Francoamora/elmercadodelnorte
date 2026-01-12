# Mensajeria/signals.py
from __future__ import annotations
import threading
from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.apps import apps

from .models import Mensaje
from .antivirus import scan_path

def _scan_and_cleanup(msg_id: int, path: str):
    clean, virus = scan_path(path)
    if clean is True or clean is None:
        return  # limpio o no se pudo escanear -> no tocar
    # Infectado: borrar adjunto del mensaje (silencioso)
    Mensaje = apps.get_model('Mensajeria', 'Mensaje')
    try:
        m = Mensaje.objects.get(pk=msg_id)
    except Mensaje.DoesNotExist:
        return
    try:
        if m.adjunto:
            m.adjunto.delete(save=False)  # elimina el archivo físico
            m.adjunto = None
            m.save(update_fields=['adjunto'])
    except Exception:
        # nunca levantar excepción aquí
        pass


@receiver(post_save, sender=Mensaje)
def trigger_antivirus_scan(sender, instance: Mensaje, created: bool, **kwargs):
    """
    Escaneo no bloqueante luego de guardar mensaje con adjunto.
    Requiere settings.CLAMAV_ENABLED=True.
    """
    if not created:
        return
    if not getattr(settings, "CLAMAV_ENABLED", False):
        return
    if not instance.adjunto:
        return

    path = getattr(instance.adjunto, "path", None)
    if not path:
        return

    def _spawn():
        t = threading.Thread(target=_scan_and_cleanup, args=(instance.id, path), daemon=True)
        t.start()

    # Esperamos a que la transacción se confirme (evita race con el archivo)
    try:
        transaction.on_commit(_spawn)
    except Exception:
        _spawn()
