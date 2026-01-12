# App1/templatetags/editor_perms.py
from django import template

register = template.Library()

@register.filter
def is_editor(user):
    try:
        return user.is_authenticated and (user.is_staff or user.groups.filter(name="Editores").exists())
    except Exception:
        return False
