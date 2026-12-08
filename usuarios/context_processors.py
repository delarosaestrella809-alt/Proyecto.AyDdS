"""
Procesador de contexto que arma el menú según el rol del usuario.

Gracias a esto base.html solo dibuja las opciones que le corresponden al rol
conectado: "Cada usuario solo ve las opciones de su rol" (RF-04).
"""

from django.db.models import Sum

from .models import Usuario

# Barra superior de la tienda (solo clientes y visitantes)
MENU_TIENDA = [
    {"etiqueta": "Catálogo", "url": "catalogo:lista", "icono": "bi-shop"},
    {"etiqueta": "Servicio veterinario", "url": "veterinaria:inicio", "icono": "bi-heart-pulse"},
    {"etiqueta": "Mis pedidos", "url": "pedidos:mis_pedidos", "icono": "bi-box-seam"},
    {"etiqueta": "Ayuda", "url": "soporte:ayuda", "icono": "bi-life-preserver"},
]

# Menú lateral del panel interno (/panel/), una lista por rol
MENU_PANEL_POR_ROL = {
    Usuario.Rol.ADMINISTRADOR: [
        {"etiqueta": "Inventario", "url": "catalogo:inventario", "icono": "bi-boxes"},
        {"etiqueta": "Usuarios y roles", "url": "usuarios:lista_usuarios", "icono": "bi-people"},
        {"etiqueta": "Reportes", "url": "reportes:panel", "icono": "bi-graph-up"},
        {"etiqueta": "Servicios veterinarios", "url": "veterinaria:servicios", "icono": "bi-clipboard-pulse"},
    ],
    Usuario.Rol.EMPLEADO: [
        {"etiqueta": "Panel de pedidos", "url": "pedidos:panel", "icono": "bi-clipboard-check"},
        {"etiqueta": "Inventario", "url": "catalogo:inventario", "icono": "bi-boxes"},
    ],
    Usuario.Rol.REPARTIDOR: [
        {"etiqueta": "Mis entregas", "url": "pedidos:mis_entregas", "icono": "bi-truck"},
    ],
    Usuario.Rol.SOPORTE: [
        {"etiqueta": "Bandeja de tickets", "url": "soporte:bandeja", "icono": "bi-chat-left-text"},
    ],
    Usuario.Rol.VETERINARIO: [
        {"etiqueta": "Agenda veterinaria", "url": "veterinaria:agenda", "icono": "bi-calendar-week"},
    ],
}


def menu_por_rol(request):
    """
    Agrega al contexto de todas las plantillas:

    * menu_tienda       : opciones de la barra superior (clientes/visitantes).
    * menu_panel        : opciones del menú lateral del rol interno conectado.
    * usa_panel_interno : True si el usuario es personal interno.
    """
    usuario = getattr(request, "user", None)

    if usuario is None or not usuario.is_authenticated:
        return {
            "menu_tienda": MENU_TIENDA,
            "menu_panel": [],
            "usa_panel_interno": False,
            "contador_carrito": 0,
        }

    usa_panel_interno = usuario.es_personal_interno

    return {
        # El cliente ve la tienda; el personal interno no necesita esa barra
        "menu_tienda": [] if usa_panel_interno else MENU_TIENDA,
        "menu_panel": MENU_PANEL_POR_ROL.get(usuario.rol, []),
        "usa_panel_interno": usa_panel_interno,
        "contador_carrito": contador_carrito(usuario),
    }


def contador_carrito(usuario):
    """
    Unidades que el cliente lleva en el carrito (RF-09).

    Es el numerito de la barra superior. Se calcula con una sola consulta
    para no castigar el tiempo de respuesta (RNF-04).
    """
    if not usuario.es_cliente:
        return 0

    # La importación va aquí dentro para no crear un ciclo entre las apps
    from pedidos.models import ItemCarrito

    total = ItemCarrito.objects.filter(carrito__cliente=usuario).aggregate(
        unidades=Sum("cantidad")
    )["unidades"]
    return total or 0
