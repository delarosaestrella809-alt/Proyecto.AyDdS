"""Rutas del módulo de catálogo (RF-05 a RF-08)."""

from django.urls import path

from . import views

app_name = "catalogo"

urlpatterns = [
    # P-03 Catálogo: es la página de entrada de la tienda
    path("", views.lista, name="lista"),
    # P-04 Detalle de producto
    path("producto/<int:pk>/", views.detalle, name="detalle"),
    # P-10 Inventario (panel interno: Administrador y Empleado)
    path("panel/inventario/", views.inventario, name="inventario"),
    # RF-05 Alta, modificación y baja (solo Administrador)
    path("panel/inventario/nuevo/", views.producto_nuevo, name="producto_nuevo"),
    path("panel/inventario/<int:pk>/editar/", views.producto_editar, name="producto_editar"),
    path(
        "panel/inventario/<int:pk>/estado/",
        views.producto_cambiar_estado,
        name="producto_cambiar_estado",
    ),
]
