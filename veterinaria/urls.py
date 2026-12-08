"""Rutas del módulo de veterinaria (RF-16)."""

from django.urls import path

from . import views

app_name = "veterinaria"

urlpatterns = [
    # P-08 Servicio veterinario (cliente)
    path("veterinaria/", views.inicio, name="inicio"),
    path("veterinaria/mascotas/nueva/", views.mascota_nueva, name="mascota_nueva"),
    path("veterinaria/mascotas/<int:pk>/editar/", views.mascota_editar, name="mascota_editar"),
    path(
        "veterinaria/mascotas/<int:pk>/eliminar/",
        views.mascota_eliminar,
        name="mascota_eliminar",
    ),
    path("veterinaria/agendar/", views.agendar, name="agendar"),
    path("veterinaria/citas/<int:pk>/cancelar/", views.cancelar_cita, name="cancelar_cita"),
    # P-16 Agenda del veterinario
    path("panel/agenda/", views.agenda, name="agenda"),
    path(
        "panel/agenda/<int:pk>/diagnostico/",
        views.registrar_diagnostico,
        name="registrar_diagnostico",
    ),
    # P-16 Servicios veterinarios (Administrador)
    path("panel/servicios/", views.servicios, name="servicios"),
    path("panel/servicios/nuevo/", views.servicio_nuevo, name="servicio_nuevo"),
    path("panel/servicios/<int:pk>/editar/", views.servicio_editar, name="servicio_editar"),
    path(
        "panel/servicios/<int:pk>/estado/",
        views.servicio_cambiar_estado,
        name="servicio_cambiar_estado",
    ),
]
