from django.contrib import admin
from .models import Review

@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('id', 'vendedor', 'comprador', 'anuncio', 'puntuacion', 'estado', 'creado')
    list_filter = ('estado', 'puntuacion', 'creado')
    search_fields = ('vendedor__username', 'comprador__username', 'anuncio__titulo', 'comentario', 'titulo')
    autocomplete_fields = ('vendedor', 'comprador', 'anuncio')
    ordering = ('-creado',)
