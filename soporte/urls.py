"""Rutas del módulo de soporte (RF-14)."""

from django.urls import path

from . import views

app_name = "soporte"

urlpatterns = [
    # P-09 Ayuda (cliente)
    path("ayuda/", views.ayuda, name="ayuda"),
    path("ayuda/<int:pk>/", views.mi_ticket, name="mi_ticket"),
    # P-13 Bandeja de tickets (Soporte)
    path("panel/tickets/", views.bandeja, name="bandeja"),
    path("panel/tickets/<int:pk>/", views.atender_ticket, name="atender_ticket"),
    path("panel/tickets/<int:pk>/responder/", views.responder, name="responder"),
    path("panel/tickets/<int:pk>/cerrar/", views.cerrar_ticket, name="cerrar_ticket"),
    path(
        "panel/tickets/<int:pk>/devolucion/aprobar/",
        views.aprobar_devolucion,
        name="aprobar_devolucion",
    ),
    path(
        "panel/tickets/<int:pk>/devolucion/completar/",
        views.completar_devolucion,
        name="completar_devolucion",
    ),
]
