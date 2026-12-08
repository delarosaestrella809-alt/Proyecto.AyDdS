"""
Registro del módulo de usuarios en el admin de Django.

El admin es solo un apoyo para el equipo de desarrollo: el sistema funciona
completo desde sus propias pantallas (sección 7 del diseño).
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Direccion, Usuario


class DireccionInline(admin.TabularInline):
    """Permite ver y editar las direcciones desde la ficha del usuario."""

    model = Direccion
    extra = 0


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    """Ficha de usuario adaptada al modelo personalizado (identidad: correo)."""

    list_display = ("correo", "first_name", "last_name", "rol", "telefono", "is_active")
    list_filter = ("rol", "is_active", "is_staff")
    search_fields = ("correo", "first_name", "last_name", "telefono")
    ordering = ("correo",)
    inlines = [DireccionInline]

    # Secciones del formulario de edición
    fieldsets = (
        (None, {"fields": ("correo", "password")}),
        ("Datos personales", {"fields": ("first_name", "last_name", "telefono")}),
        ("Rol y permisos", {
            "fields": ("rol", "is_active", "is_staff", "is_superuser", "groups", "user_permissions"),
        }),
        ("Fechas", {"fields": ("last_login", "date_joined")}),
    )

    # Formulario de alta
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": (
                "correo", "first_name", "last_name", "telefono", "rol",
                "password1", "password2",
            ),
        }),
    )


@admin.register(Direccion)
class DireccionAdmin(admin.ModelAdmin):
    """Listado de direcciones de envío."""

    list_display = ("usuario", "calle_numero", "colonia", "ciudad", "codigo_postal", "activa")
    list_filter = ("activa", "ciudad")
    search_fields = ("calle_numero", "colonia", "ciudad", "usuario__correo")
    list_select_related = ("usuario",)
