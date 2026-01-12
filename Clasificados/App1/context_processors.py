# App1/context_processors.py
from __future__ import annotations

from django.utils import timezone
from django.apps import apps

from .models import Subscription


def user_plan(request):
    """
    Expone plan del usuario:
      - user_plan, is_premium
      - request_is_premium (alias)
    Además setea atributos en request.* para quien quiera usarlos.
    """
    plan = "BASIC"
    is_premium = False
    u = getattr(request, "user", None)

    if getattr(u, "is_authenticated", False):
        s = (
            Subscription.objects
            .filter(user=u, is_active=True)
            .order_by("-starts_at")
            .first()
        )
        now = timezone.now()
        if s and s.starts_at <= now and (not s.ends_at or s.ends_at >= now):
            plan = s.plan or plan
            is_premium = (plan == "PREMIUM")

    setattr(request, "user_plan", plan)
    setattr(request, "is_premium", is_premium)

    return {
        "user_plan": plan,
        "is_premium": is_premium,
        "request_is_premium": is_premium,
    }


# ===== utilidades defensivas ==================================================
def _get_model(app_label: str, names: list[str]):
    """Resuelve dinámicamente un modelo por varios nombres posibles sin romper si no existe."""
    for name in names:
        try:
            m = apps.get_model(app_label, name)
            if m:
                return m
        except Exception:
            continue
    return None


def _first_field(model, candidates: list[str]) -> str | None:
    if not model:
        return None
    try:
        names = {f.name for f in model._meta.get_fields() if hasattr(f, "name")}
    except Exception:
        return None
    for c in candidates:
        if c in names:
            return c
    return None


# ===== contadores para la navbar =============================================
def nav_counters(request):
    """
    Devuelve contadores de navegación de forma robusta y con ALIASES retro-compatibles:
      - nav_counters = { unread_messages, favorites, compare }
      - nav = { msg_unread, fav_count, cmp_count }  (alias)
      - msg_unread / msg_unread_count / nav_unread_count
      - fav_count / nav_fav_count
      - cmp_count
    Nunca rompe aunque las apps/modelos no estén presentes.
    """
    counters = {
        "unread_messages": 0,
        "favorites": 0,
        "compare": 0,
    }

    u = getattr(request, "user", None)
    is_auth = getattr(u, "is_authenticated", False)

    # ===== Mensajes no leídos (app Mensajeria) =====
    if is_auth:
        Message = _get_model("Mensajeria", ["Mensaje", "Message", "MensajePrivado", "ChatMessage", "ThreadMessage"])
        if Message:
            to_field = _first_field(Message, ["destinatario", "para", "receptor", "receiver", "to_user", "to", "user_to"])
            unread_bool = _first_field(Message, ["leido", "is_read", "read", "visto"])
            unread_dt = _first_field(Message, ["leido_en", "read_at", "visto_en", "fecha_leido"])
            try:
                qs = Message.objects.all()
                if to_field:
                    qs = qs.filter(**{to_field: u})
                # preferimos flag booleano, si no existe usamos timestamp nulo
                if unread_bool:
                    qs = qs.filter(**{unread_bool: False})
                elif unread_dt:
                    qs = qs.filter(**{f"{unread_dt}__isnull": True})
                counters["unread_messages"] = qs.count()
            except Exception:
                counters["unread_messages"] = 0

    # ===== Favoritos (modelo App1.Favorito/Favorite o sesión) =====
    if is_auth:
        Favorite = _get_model("App1", ["Favorito", "Favorite", "Favoritos"])
        try:
            if Favorite:
                user_field = _first_field(Favorite, ["user", "usuario", "owner", "creator"])
                if user_field:
                    qs = Favorite.objects.filter(**{user_field: u})
                    active_field = _first_field(Favorite, ["activo", "is_active", "active"])
                    if active_field:
                        qs = qs.filter(**{active_field: True})
                    counters["favorites"] = qs.count()
        except Exception:
            counters["favorites"] = 0

    if counters["favorites"] == 0:
        # fallback por sesión
        for key in ("favoritos", "favs", "favorites", "favorite_ids"):
            val = request.session.get(key)
            if isinstance(val, (list, tuple, set)):
                counters["favorites"] = len(val)
                break
            if isinstance(val, int):
                counters["favorites"] = max(0, val)
                break

    # ===== Comparador (sesión) =====
    for key in ("compare_ids", "comparar_ids", "cmp_ids", "comparador"):
        val = request.session.get(key)
        if isinstance(val, (list, tuple, set)):
            counters["compare"] = len(val)
            break
        if isinstance(val, int):
            counters["compare"] = max(0, val)
            break

    # Exponer también en request.* por si se usa en vistas/middlewares
    try:
        setattr(request, "nav_counters", counters)
        setattr(request, "msg_unread", counters["unread_messages"])
        setattr(request, "fav_count", counters["favorites"])
        setattr(request, "cmp_count", counters["compare"])
    except Exception:
        pass

    # ALIASES retro-compatibles (clave para no volver a ver VariableDoesNotExist)
    nav_alias = {
        "msg_unread": counters["unread_messages"],
        "fav_count": counters["favorites"],
        "cmp_count": counters["compare"],
    }

    return {
        "nav_counters": counters,
        "nav": nav_alias,  # <— alias clave para plantillas antiguas

        # mensajes
        "msg_unread": counters["unread_messages"],
        "msg_unread_count": counters["unread_messages"],
        "nav_unread_count": counters["unread_messages"],

        # favoritos
        "fav_count": counters["favorites"],
        "nav_fav_count": counters["favorites"],

        # comparador
        "cmp_count": counters["compare"],
    }
