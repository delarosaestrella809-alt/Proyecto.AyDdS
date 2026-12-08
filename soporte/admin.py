"""Registro del módulo de soporte en el admin de Django (apoyo del equipo)."""

from django.contrib import admin

from .models import RespuestaTicket, Ticket


class RespuestaTicketInline(admin.TabularInline):
    """Conversación del ticket dentro de su ficha."""

    model = RespuestaTicket
    extra = 0


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    """Listado de tickets de ayuda y devoluciones."""

    list_display = ("id", "asunto", "cliente", "tipo", "estado", "pedido", "fecha")
    list_filter = ("estado", "tipo", "fecha")
    search_fields = ("asunto", "descripcion", "cliente__correo", "pedido__folio")
    list_select_related = ("cliente", "pedido")
    date_hierarchy = "fecha"
    inlines = [RespuestaTicketInline]


@admin.register(RespuestaTicket)
class RespuestaTicketAdmin(admin.ModelAdmin):
    """Mensajes de las conversaciones."""

    list_display = ("ticket", "autor", "fecha")
    search_fields = ("mensaje", "autor__correo")
    list_select_related = ("ticket", "autor")
