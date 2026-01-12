from django import template

register = template.Library()

@register.filter(name="add_class")
def add_class(bound_field, css_classes: str):
    """
    Agrega clases CSS a un campo de formulario sin mutar el widget original.
    Uso: {{ form.campo|add_class:"form-control is-invalid" }}
    """
    try:
        current = bound_field.field.widget.attrs.get("class", "")
        new = (current + " " + css_classes).strip() if current else css_classes
        return bound_field.as_widget(attrs={**bound_field.field.widget.attrs, "class": new})
    except Exception:
        # Si no es un BoundField, lo devolvemos tal cual
        return bound_field
