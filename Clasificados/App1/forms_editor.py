# App1/forms_editor.py
from django import forms
from django.utils import timezone
from .models import Categoria, Subcategoria, Subscription

# ========= Categorías =========
class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ("nombre", "imagen")
        widgets = {
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "imagen": forms.ClearableFileInput(attrs={"class": "form-control"}),
        }

# ========= Subcategorías =========
class SubcategoriaForm(forms.ModelForm):
    class Meta:
        model = Subcategoria
        fields = ("categoria", "nombre")
        widgets = {
            "categoria": forms.Select(attrs={"class": "form-select"}),
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
        }

# ========= Suscripciones =========
class SubscriptionForm(forms.ModelForm):
    class Meta:
        model = Subscription
        fields = ("user", "plan", "is_active", "starts_at", "ends_at", "notes")
        widgets = {
            "user": forms.Select(attrs={"class": "form-select"}),
            "plan": forms.Select(attrs={"class": "form-select"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"}),
            "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Notas internas…"}),
        }

    def clean(self):
        data = super().clean()
        start = data.get("starts_at")
        end = data.get("ends_at")
        if start and end and end <= start:
            self.add_error("ends_at", "La fecha de fin debe ser posterior al inicio.")
        return data

    def initial_from_instance(self):
        """
        Si usás inputs type=datetime-local, puede servir para normalizar iniciales (opcional).
        """
        inst = getattr(self, "instance", None)
        if inst and inst.pk:
            for f in ("starts_at", "ends_at"):
                val = getattr(inst, f, None)
                if val:
                    self.initial[f] = timezone.localtime(val).strftime("%Y-%m-%dT%H:%M")
