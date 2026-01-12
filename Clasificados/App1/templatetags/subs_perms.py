# App1/templatetags/subs_perms.py
from django import template
from django.utils import timezone
from App1.models import Subscription

register = template.Library()

@register.filter
def is_premium(user) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    now = timezone.now()
    return Subscription.objects.filter(
        user=user,
        plan="PREMIUM",
        is_active=True,
        starts_at__lte=now
    ).filter(
        ends_at__isnull=True
    ).exists() or Subscription.objects.filter(
        user=user,
        plan="PREMIUM",
        is_active=True,
        starts_at__lte=now,
        ends_at__gte=now
    ).exists()
