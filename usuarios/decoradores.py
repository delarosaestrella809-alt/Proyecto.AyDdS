"""
Control de acceso por rol (RNF-03 Seguridad y matriz de acceso por rol).

Ofrece tres herramientas que se usan en todas las apps del proyecto:

* rol_requerido(*roles)  -> decorador para vistas de función.
* RolRequeridoMixin      -> mixin para vistas basadas en clase.
* url_inicio_por_rol()   -> pantalla principal de cada rol tras iniciar sesión.

Si un usuario conectado intenta abrir una función que no le corresponde se
lanza PermissionDenied, que el proyecto atiende con la página "Acceso
denegado" (plantilla templates/403.html).
"""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.urls import reverse

# Pantalla principal de cada rol después de iniciar sesión (sección 7)
PANTALLA_INICIO_POR_ROL = {
    "CLIENTE": "catalogo:lista",              # P-03 Catálogo
    "ADMINISTRADOR": "catalogo:inventario",   # P-10 Inventario
    "EMPLEADO": "pedidos:panel",              # P-11 Panel de pedidos
    "REPARTIDOR": "pedidos:mis_entregas",     # P-12 Mis entregas
    "SOPORTE": "soporte:bandeja",             # P-13 Bandeja de tickets
    "VETERINARIO": "veterinaria:agenda",      # P-16 Agenda veterinaria
}


def url_inicio_por_rol(usuario):
    """Devuelve la URL de la pantalla principal que le toca a este usuario."""
    nombre_url = PANTALLA_INICIO_POR_ROL.get(usuario.rol, "catalogo:lista")
    return reverse(nombre_url)


def rol_requerido(*roles):
    """
    Decorador que restringe una vista a uno o varios roles.

    Uso:
        @rol_requerido(Usuario.Rol.ADMINISTRADOR, Usuario.Rol.EMPLEADO)
        def inventario(request): ...

    * Usuario sin sesión  -> se le manda a la pantalla de inicio de sesión.
    * Usuario con un rol distinto -> página 403 "Acceso denegado".
    """
    roles_permitidos = {str(rol) for rol in roles}

    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if request.user.rol not in roles_permitidos:
                raise PermissionDenied(
                    "Tu rol no tiene permiso para usar esta función."
                )
            return vista(request, *args, **kwargs)

        return envoltura

    return decorador


class RolRequeridoMixin:
    """
    Versión para vistas basadas en clase del decorador anterior.

    La clase hija declara los roles que puede entrar:
        class Inventario(RolRequeridoMixin, ListView):
            roles_permitidos = [Usuario.Rol.ADMINISTRADOR]
    """

    roles_permitidos = []

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if request.user.rol not in {str(rol) for rol in self.roles_permitidos}:
            raise PermissionDenied("Tu rol no tiene permiso para usar esta función.")
        return super().dispatch(request, *args, **kwargs)
