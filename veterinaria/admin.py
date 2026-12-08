"""Registro del módulo de veterinaria en el admin de Django."""

from django.contrib import admin

from .models import Cita, Mascota, ServicioVeterinario


@admin.register(ServicioVeterinario)
class ServicioVeterinarioAdmin(admin.ModelAdmin):
    """Listado de los servicios que ofrece la veterinaria."""

    list_display = ("nombre", "duracion_min", "precio", "activo")
    list_filter = ("activo",)
    search_fields = ("nombre", "descripcion")


@admin.register(Mascota)
class MascotaAdmin(admin.ModelAdmin):
    """Listado de las mascotas registradas por los clientes."""

    list_display = ("nombre", "especie", "raza", "dueno", "peso", "activa")
    list_filter = ("especie", "activa")
    search_fields = ("nombre", "raza", "dueno__correo")
    list_select_related = ("dueno",)


@admin.register(Cita)
class CitaAdmin(admin.ModelAdmin):
    """Listado de citas con su estado y su diagnóstico."""

    list_display = ("fecha_hora", "mascota", "servicio", "veterinario", "estado")
    list_filter = ("estado", "servicio", "fecha_hora")
    search_fields = ("mascota__nombre", "motivo", "diagnostico")
    list_select_related = ("mascota", "servicio", "veterinario")
    date_hierarchy = "fecha_hora"
