# Mensajeria/context_processors.py
from django.db.models import Q
from .models import Mensaje

def mensajes_unread_count(request):
    """
    Devuelve el total de mensajes NO leídos para el usuario autenticado.
    - Clave principal: 'mensajes_unread' (la que usa base.html)
    - Compat: también expone 'unread_total' con el mismo valor

    Implementación en UNA sola consulta:
      - Mensajes de conversaciones donde el usuario participa
      - Aún no leídos por ese rol (vendedor/comprador)
      - Excluye los mensajes escritos por el propio usuario
    """
    try:
        user = getattr(request, "user", None)
        if not getattr(user, "is_authenticated", False):
            return {"mensajes_unread": 0, "unread_total": 0}

        uid = user.id

        total = (
            Mensaje.objects
            .filter(
                Q(conversacion__vendedor_id=uid, leido_por_vendedor=False) |
                Q(conversacion__comprador_id=uid, leido_por_comprador=False)
            )
            .exclude(autor_id=uid)
            .count()
        )

        # Clave usada por base.html + compat antigua
        return {"mensajes_unread": total, "unread_total": total}

    except Exception:
        # Nunca romper el render por un error de conteo
        return {"mensajes_unread": 0, "unread_total": 0}
