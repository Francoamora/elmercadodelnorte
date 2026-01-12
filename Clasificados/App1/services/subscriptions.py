# App1/services/subscriptions.py
from django.db.models import Q
from django.utils import timezone

from ..models import Subscription


def user_has_active_premium(user_id: int, at=None) -> bool:
    """
    True si el usuario tiene suscripción PREMIUM activa y vigente en 'at' (o ahora).
    Criterios: plan=PREMIUM, is_active=True, starts_at <= at, (ends_at is null o >= at)
    """
    if not user_id:
        return False
    if at is None:
        at = timezone.now()
    return Subscription.objects.filter(
        user_id=user_id,
        plan="PREMIUM",
        is_active=True,
        starts_at__lte=at,
    ).filter(Q(ends_at__isnull=True) | Q(ends_at__gte=at)).exists()
