# App1/templatetags/plan_extras.py
from django import template
from django.utils import timezone
from App1.models import Subscription

register = template.Library()

def _plan_for(user):
    if not getattr(user, "is_authenticated", False):
        return "BASIC"
    s = (
        Subscription.objects
        .filter(user=user, is_active=True)
        .order_by("-starts_at")
        .first()
    )
    if not s:
        return "BASIC"
    now = timezone.now()
    if s.starts_at and s.starts_at > now:
        return "BASIC"
    if s.ends_at and s.ends_at < now:
        return "BASIC"
    return s.plan or "BASIC"

@register.filter
def plan_of(user):
    return _plan_for(user)

@register.filter
def has_premium(user):
    return _plan_for(user) == "PREMIUM"
