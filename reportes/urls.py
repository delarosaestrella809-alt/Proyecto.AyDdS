"""Rutas del módulo de reportes (RF-15)."""

from django.urls import path

from . import views

app_name = "reportes"

urlpatterns = [
    path("panel/reportes/", views.panel, name="panel"),
]
