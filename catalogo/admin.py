"""Registro del módulo de catálogo en el admin de Django (apoyo del equipo)."""

from django.contrib import admin

from .models import Categoria, Producto


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    """Listado de categorías."""

    list_display = ("nombre", "total_productos_activos")
    search_fields = ("nombre",)


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    """Listado de artículos con sus datos de inventario."""

    list_display = (
        "nombre", "categoria", "precio", "stock", "stock_minimo",
        "requiere_receta", "activo",
    )
    list_filter = ("categoria", "activo", "requiere_receta")
    search_fields = ("nombre", "descripcion")
    list_select_related = ("categoria",)
    list_editable = ("stock", "activo")
