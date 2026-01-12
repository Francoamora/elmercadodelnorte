# App1/templatetags/subs.py
from __future__ import annotations

from typing import Any, Optional
from datetime import datetime

from django import template
from django.apps import apps
from django.db.models import Q
from django.utils import timezone

register = template.Library()

# Intentamos usar el service único. Si no está, caemos a fallback local.
try:
    from ..services.subscriptions import user_has_active_premium as _svc_user_has_active_premium  # type: ignore
except Exception:
    _svc_user_has_active_premium = None  # fallback más abajo


def _fallback_user_has_active_premium(user_id: int, at: Optional[datetime] = None) -> bool:
    """
    Fallback directo al modelo si el service no está disponible.
    Regla: plan='PREMIUM', is_active=True, starts_at<=at y (ends_at NULL o >= at).
    """
    if not user_id:
        return False

    Subscription = apps.get_model("App1", "Subscription")
    if Subscription is None:
        return False

    if at is None:
        at = timezone.now()

    try:
        return Subscription.objects.filter(
            user_id=user_id,
            plan="PREMIUM",
            is_active=True,
            starts_at__lte=at,
        ).filter(Q(ends_at__isnull=True) | Q(ends_at__gte=at)).exists()
    except Exception:
        return False


def _coerce_at(value: Any) -> Optional[datetime]:
    """
    Convierte un valor opcional 'at' a datetime si viene del contexto.
    Soporta ISO-8601. Si es naive, lo vuelve aware en TZ actual.
    """
    if value is None or value is False:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            value = value.replace(" ", "T")
            dt = datetime.fromisoformat(value)
            if timezone.is_naive(dt):
                return timezone.make_aware(dt, timezone.get_current_timezone())
            return dt
        except Exception:
            return None
    return None


@register.filter(name="is_premium")
def is_premium(user: Any, at: Any = None) -> bool:
    """
    Uso en templates: {{ vendedor|is_premium }}  o  {{ vendedor|is_premium:mi_fecha }}
    Devuelve True/False según suscripción PREMIUM vigente.
    Tolerante: ante cualquier error, devuelve False.
    """
    try:
        if not getattr(user, "is_authenticated", False):
            return False
        uid = getattr(user, "id", None) or getattr(user, "pk", None)
        if not uid:
            return False

        at_dt = _coerce_at(at)

        if callable(_svc_user_has_active_premium):
            return bool(_svc_user_has_active_premium(uid, at_dt))
        return _fallback_user_has_active_premium(uid, at_dt)
    except Exception:
        return False
