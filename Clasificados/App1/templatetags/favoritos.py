# App1/templatetags/favoritos.py
from django import template
from App1.models import Favorito

register = template.Library()

@register.simple_tag(takes_context=True)
def count_favoritos(context, user):
    """
    Devuelve la cantidad de favoritos del usuario autenticado.
    Úsalo así en templates:
      {% load favoritos %}
      {% count_favoritos request.user as fav_count %}
    """
    if not getattr(user, "is_authenticated", False):
        return 0
    return Favorito.objects.filter(user=user).count()
