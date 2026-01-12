# App1/decorators.py
from functools import wraps
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from .models import Subscription

def _is_premium_user(user):
    if not getattr(user, "is_authenticated", False):
        return False
    s = (
        Subscription.objects
        .filter(user=user, is_active=True)
        .order_by("-starts_at")
        .first()
    )
    if not s or s.plan != "PREMIUM":
        return False
    now = timezone.now()
    return (s.starts_at <= now) and (not s.ends_at or s.ends_at >= now)

def plan_required(required="PREMIUM"):
    def decorator(viewfunc):
        @wraps(viewfunc)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f"{reverse('login')}?next={request.get_full_path()}")
            if required == "PREMIUM" and not _is_premium_user(request.user):
                messages.warning(request, "Esta función es para usuarios Premium.")
                return redirect("/")
            return viewfunc(request, *args, **kwargs)
        return _wrapped
    return decorator

premium_required = plan_required("PREMIUM")
