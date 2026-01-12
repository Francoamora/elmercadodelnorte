# Reputacion/urls.py
from django.urls import path
from . import views

app_name = "reputacion"

urlpatterns = [
    # Alternativos JSON / crear (si querés usarlos fuera de App1)
    path("<str:username>/", views.vendedor_reviews, name="vendedor_reviews"),
    path("<str:username>/crear/", views.crear_review, name="crear"),
]

