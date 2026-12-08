"""Rutas del módulo de pedidos (RF-09 a RF-13)."""

from django.urls import path

from . import views

app_name = "pedidos"

urlpatterns = [
    # --- RF-09 Carrito (P-05) ---
    path("carrito/", views.carrito, name="carrito"),
    path("carrito/agregar/<int:pk>/", views.agregar_al_carrito, name="agregar_al_carrito"),
    path("carrito/item/<int:pk>/actualizar/", views.actualizar_item, name="actualizar_item"),
    path("carrito/item/<int:pk>/eliminar/", views.eliminar_item, name="eliminar_item"),
    # --- RF-10 Confirmar compra (P-06) ---
    path("confirmar-compra/", views.confirmar_compra, name="confirmar_compra"),
    path("pedido/<int:pk>/confirmacion/", views.confirmacion, name="confirmacion"),
    path("pedido/<int:pk>/receta/", views.ver_receta, name="ver_receta"),
    # --- RF-13 Seguimiento del cliente (P-07) ---
    path("mis-pedidos/", views.mis_pedidos, name="mis_pedidos"),
    path("mis-pedidos/<int:pk>/", views.detalle_mi_pedido, name="detalle_mi_pedido"),
    path("mis-pedidos/<int:pk>/cancelar/", views.cancelar_pedido, name="cancelar_pedido"),
    # --- RF-11 Panel de pedidos del Empleado (P-11) ---
    path("panel/pedidos/", views.panel, name="panel"),
    path("panel/pedidos/<int:pk>/", views.detalle_pedido, name="detalle_pedido"),
    path(
        "panel/pedidos/<int:pk>/repartidor/",
        views.asignar_repartidor,
        name="asignar_repartidor",
    ),
    path("panel/pedidos/<int:pk>/estado/", views.cambiar_estado, name="cambiar_estado"),
    # --- RF-12 Entregas del Repartidor (P-12) ---
    path("panel/entregas/", views.mis_entregas, name="mis_entregas"),
    path(
        "panel/entregas/<int:pk>/confirmar/",
        views.confirmar_entrega,
        name="confirmar_entrega",
    ),
]
