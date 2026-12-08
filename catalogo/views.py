"""
Vistas del módulo de catálogo.

RF-05 Alta, modificación y baja de artículos -> producto_nuevo/editar/baja
RF-06 Categorización                         -> categorías en los filtros
RF-07 Stock en tiempo real y alertas         -> inventario
RF-08 Búsqueda, filtros y paginación         -> lista, detalle
"""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render

from usuarios.decoradores import rol_requerido
from usuarios.models import Usuario

from .forms import ProductoForm
from .models import Categoria, Producto

# RF-08: el catálogo muestra 12 artículos por página
PRODUCTOS_POR_PAGINA = 12


def _a_decimal(texto):
    """Convierte un texto a Decimal; devuelve None si no es un número valido."""
    if not texto:
        return None
    try:
        return Decimal(texto)
    except (InvalidOperation, TypeError, ValueError):
        return None


# ==================================================================
# RF-06 y RF-08: catálogo público
# ==================================================================

def lista(request):
    """
    P-03 Catálogo.

    Muestra solo los artículos activos (RF-05: un artículo dado de baja ya
    no se ve). Permite buscar por nombre sin distinguir mayusculas, filtrar
    por categoría y por rango de precio, y página de 12 en 12 (RF-08).
    """
    productos = Producto.objects.select_related("categoria").filter(activo=True)

    # --- Buscador por nombre (coincidencia parcial) ---
    busqueda = request.GET.get("q", "").strip()
    if busqueda:
        productos = productos.filter(nombre__icontains=busqueda)

    # --- Filtro por categoría ---
    categoria_id = request.GET.get("categoria", "").strip()
    categoria_elegida = None
    if categoria_id.isdigit():
        categoria_elegida = Categoria.objects.filter(pk=int(categoria_id)).first()
        if categoria_elegida:
            productos = productos.filter(categoria=categoria_elegida)

    # --- Filtro por rango de precio ---
    precio_min = _a_decimal(request.GET.get("precio_min"))
    precio_max = _a_decimal(request.GET.get("precio_max"))
    if precio_min is not None:
        productos = productos.filter(precio__gte=precio_min)
    if precio_max is not None:
        productos = productos.filter(precio__lte=precio_max)

    # --- Paginación de 12 artículos ---
    paginador = Paginator(productos, PRODUCTOS_POR_PAGINA)
    pagina = paginador.get_page(request.GET.get("page"))

    # Los filtros se conservan al cambiar de página
    parametros = request.GET.copy()
    parametros.pop("page", None)

    contexto = {
        "pagina": pagina,
        "categorias": Categoria.objects.all(),
        "busqueda": busqueda,
        "categoria_elegida": categoria_elegida,
        "precio_min": request.GET.get("precio_min", ""),
        "precio_max": request.GET.get("precio_max", ""),
        "parametros": parametros.urlencode(),
        "total_resultados": paginador.count,
        "hay_filtros": bool(busqueda or categoria_elegida or precio_min or precio_max),
    }
    return render(request, "catalogo/lista.html", contexto)


def detalle(request, pk):
    """
    P-04 Detalle de producto.

    Un artículo dado de baja no es visible para el cliente: devuelve 404.
    """
    producto = get_object_or_404(
        Producto.objects.select_related("categoria"), pk=pk, activo=True
    )

    # Artículos parecidos para seguir comprando
    relacionados = (
        Producto.objects.filter(categoria=producto.categoria, activo=True)
        .exclude(pk=producto.pk)[:4]
    )

    contexto = {"producto": producto, "relacionados": relacionados}
    return render(request, "catalogo/detalle.html", contexto)


# ==================================================================
# RF-07: inventario y alertas de stock (Administrador y Empleado)
# ==================================================================

@rol_requerido(Usuario.Rol.ADMINISTRADOR, Usuario.Rol.EMPLEADO)
def inventario(request):
    """
    P-10 Inventario.

    Arriba aparece la alerta roja con los artículos que llegaron al stock
    mínimo; abajo, la tabla completa con buscador y filtro de categoría.
    Las acciones de alta, edición y baja solo las ve el Administrador.
    """
    productos = Producto.objects.select_related("categoria")

    busqueda = request.GET.get("q", "").strip()
    if busqueda:
        productos = productos.filter(nombre__icontains=busqueda)

    categoria_id = request.GET.get("categoria", "").strip()
    categoria_elegida = None
    if categoria_id.isdigit():
        categoria_elegida = Categoria.objects.filter(pk=int(categoria_id)).first()
        if categoria_elegida:
            productos = productos.filter(categoria=categoria_elegida)

    # Filtro rápido por estado del artículo
    estado = request.GET.get("estado", "").strip()
    if estado == "activos":
        productos = productos.filter(activo=True)
    elif estado == "baja":
        productos = productos.filter(activo=False)
    elif estado == "alerta":
        productos = productos.filter(activo=True, stock__lte=F("stock_minimo"))

    # Alerta de stock mínimo: solo artículos a la venta (RF-07)
    en_alerta = (
        Producto.objects.select_related("categoria")
        .filter(activo=True, stock__lte=F("stock_minimo"))
        .order_by("stock")
    )

    contexto = {
        "productos": productos,
        "categorias": Categoria.objects.all(),
        "busqueda": busqueda,
        "categoria_elegida": categoria_elegida,
        "estado": estado,
        "en_alerta": en_alerta,
        "total_alertas": en_alerta.count(),
        "puede_editar": request.user.es_administrador,
    }
    return render(request, "catalogo/inventario.html", contexto)


# ==================================================================
# RF-05: alta, modificación y baja de artículos (solo Administrador)
# ==================================================================

@rol_requerido(Usuario.Rol.ADMINISTRADOR)
def producto_nuevo(request):
    """RF-05: da de alta un artículo nuevo."""
    if request.method == "POST":
        formulario = ProductoForm(request.POST, request.FILES)
        if formulario.is_valid():
            producto = formulario.save()
            messages.success(request, f'Artículo "{producto.nombre}" dado de alta.')
            return redirect("catalogo:inventario")
        messages.error(request, "Faltan datos o hay errores: revisa el formulario.")
    else:
        formulario = ProductoForm()

    contexto = {"formulario": formulario, "titulo": "Nuevo artículo"}
    return render(request, "catalogo/producto_form.html", contexto)


@rol_requerido(Usuario.Rol.ADMINISTRADOR)
def producto_editar(request, pk):
    """RF-05: modifica un artículo; los cambios se reflejan de inmediato."""
    producto = get_object_or_404(Producto, pk=pk)

    if request.method == "POST":
        formulario = ProductoForm(request.POST, request.FILES, instance=producto)
        if formulario.is_valid():
            formulario.save()
            messages.success(request, f'Artículo "{producto.nombre}" actualizado.')
            return redirect("catalogo:inventario")
        messages.error(request, "Faltan datos o hay errores: revisa el formulario.")
    else:
        formulario = ProductoForm(instance=producto)

    contexto = {
        "formulario": formulario,
        "titulo": f"Editar: {producto.nombre}",
        "producto": producto,
    }
    return render(request, "catalogo/producto_form.html", contexto)


@rol_requerido(Usuario.Rol.ADMINISTRADOR)
def producto_cambiar_estado(request, pk):
    """
    RF-05: da de baja o vuelve a dar de alta un artículo.

    Nunca se borra de la base de datos, porque puede estar en pedidos
    anteriores: solo cambia el campo activo.
    """
    producto = get_object_or_404(Producto, pk=pk)

    if request.method == "POST":
        producto.activo = not producto.activo
        producto.save(update_fields=["activo"])
        if producto.activo:
            messages.success(request, f'"{producto.nombre}" vuelve a estar a la venta.')
        else:
            messages.warning(
                request,
                f'"{producto.nombre}" se dio de baja y ya no se muestra a los clientes.',
            )
        return redirect("catalogo:inventario")

    contexto = {"producto": producto}
    return render(request, "catalogo/producto_baja.html", contexto)
