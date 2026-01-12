from django import forms
from .models import Review

class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ['puntuacion', 'titulo', 'comentario']
        widgets = {
            'puntuacion': forms.NumberInput(attrs={'min': 1, 'max': 5, 'class': 'form-control', 'inputmode': 'numeric'}),
            'titulo': forms.TextInput(attrs={'class': 'form-control', 'maxlength': 120, 'placeholder': 'Título (opcional)'}),
            'comentario': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Contá tu experiencia...'}),
        }

    def clean_puntuacion(self):
        val = int(self.cleaned_data['puntuacion'])
        if val < 1 or val > 5:
            raise forms.ValidationError('La puntuación debe ser entre 1 y 5.')
        return val
