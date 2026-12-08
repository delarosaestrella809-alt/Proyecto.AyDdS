"""Registro del módulo de pedidos en el admin de Django (apoyo del equipo)."""

from django.contrib import admin

from .models import Carrito, DetallePedido, HistorialEstado, ItemCarrito, Pago, Pedido


class DetallePedidoInline(admin.TabularInline):
    """Renglones del pedido dentro de su ficha."""

    model = DetallePedido
    extra = 0
    readonly_fields = ("precio_unitario",)


class HistorialEstadoInline(admin.TabularInline):
    """Historial de estados dentro de la ficha del pedido."""

    model = HistorialEstado
    extra = 0
    readonly_fields = ("estado", "usuario", "fecha_hora")


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    """Listado de pedidos con su estado y su repartidor."""

    list_display = ("folio", "cliente", "estado", "total", "repartidor", "fecha")
    list_filter = ("estado", "fecha")
    search_fields = ("folio", "cliente__correo", "cliente__first_name")
    list_select_related = ("cliente", "repartidor")
    date_hierarchy = "fecha"
    inlines = [DetallePedidoInline, HistorialEstadoInline]


@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    """Listado de pagos simulados."""

    list_display = ("pedido", "metodo", "monto", "estado", "fecha")
    list_filter = ("metodo", "estado")
    search_fields = ("pedido__folio",)
    list_select_related = ("pedido",)


class ItemCarritoInline(admin.TabularInline):
    """Artículos dentro del carrito."""

    model = ItemCarrito
    extra = 0


@admin.register(Carrito)
class CarritoAdmin(admin.ModelAdmin):
    """Carritos abiertos de los clientes."""

    list_display = ("cliente", "total_articulos", "total")
    search_fields = ("cliente__correo",)
    inlines = [ItemCarritoInline]


@admin.register(HistorialEstado)
class HistorialEstadoAdmin(admin.ModelAdmin):
    """Bitácora de los cambios de estado de los pedidos."""

    list_display = ("pedido", "estado", "usuario", "fecha_hora")
    list_filter = ("estado",)
    search_fields = ("pedido__folio",)
    list_select_related = ("pedido", "usuario")
