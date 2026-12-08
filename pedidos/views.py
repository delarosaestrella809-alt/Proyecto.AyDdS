"""
Vistas del módulo de pedidos.

RF-09 Carrito                -> carrito, agregar_al_carrito, actualizar_item,
                                eliminar_item
RF-10 Pago y orden de compra -> confirmar_compra, confirmacion
RF-11 Gestión de pedidos     -> panel, detalle_pedido, asignar_repartidor,
                                cambiar_estado
RF-12 Entregas               -> mis_entregas, confirmar_entrega
RF-13 Seguimiento            -> mis_pedidos, detalle_mi_pedido, cancelar_pedido
"""

from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from catalogo.models import Producto
from usuarios.decoradores import rol_requerido
from usuarios.models import Usuario

from .forms import AsignarRepartidorForm, ConfirmarCompraForm
from .models import Carrito, DetallePedido, HistorialEstado, Pago, Pedido


# ==================================================================
# Funciones de apoyo
# ==================================================================

def obtener_carrito(cliente):
    """Devuelve el carrito del cliente; lo crea la primera vez."""
    carrito_del_cliente, _ = Carrito.objects.get_or_create(cliente=cliente)
    return carrito_del_cliente


def pesos(cantidad):
    """Da formato de pesos mexicanos a una cantidad: $1,150.00."""
    return f"${Decimal(cantidad):,.2f}"


def resumen_carrito(carrito_actual):
    """Datos del carrito que devuelven las respuestas AJAX (RF-09)."""
    return {
        "ok": True,
        "contador": carrito_actual.total_articulos,
        "total": pesos(carrito_actual.total),
        "vacio": not carrito_actual.items.exists(),
        "requiere_receta": carrito_actual.requiere_receta,
    }


# ==================================================================
# RF-09 Carrito de compras
# ==================================================================

@rol_requerido(Usuario.Rol.CLIENTE)
def carrito(request):
    """P-05 Carrito: artículos, subtotales y total."""
    carrito_actual = obtener_carrito(request.user)
    items = carrito_actual.items.select_related("producto", "producto__categoria")

    contexto = {
        "carrito": carrito_actual,
        "items": items,
        "total": carrito_actual.total,
    }
    return render(request, "pedidos/carrito.html", contexto)


@require_POST
@rol_requerido(Usuario.Rol.CLIENTE)
def agregar_al_carrito(request, pk):
    """
    RF-09: agrega un artículo al carrito (responde a una llamada AJAX).

    Si el artículo ya estaba, suma la cantidad. Nunca deja meter más
    unidades de las que hay en existencia (RF-07).
    """
    producto = get_object_or_404(Producto, pk=pk, activo=True)
    carrito_actual = obtener_carrito(request.user)

    try:
        cantidad = int(request.POST.get("cantidad", 1))
    except (TypeError, ValueError):
        cantidad = 1
    cantidad = max(1, cantidad)

    item, creado = carrito_actual.items.get_or_create(
        producto=producto, defaults={"cantidad": 0}
    )
    cantidad_nueva = item.cantidad + cantidad

    if cantidad_nueva > producto.stock:
        if creado:
            item.delete()
        respuesta = {
            "ok": False,
            "mensaje": (
                f"Solo quedan {producto.stock} unidades de «{producto.nombre}»."
                if producto.stock
                else f"«{producto.nombre}» está agotado."
            ),
            "contador": carrito_actual.total_articulos,
        }
        return JsonResponse(respuesta, status=400)

    item.cantidad = cantidad_nueva
    item.save(update_fields=["cantidad"])

    datos = resumen_carrito(carrito_actual)
    datos["mensaje"] = f"«{producto.nombre}» se agregó a tu carrito."
    return JsonResponse(datos)


@require_POST
@rol_requerido(Usuario.Rol.CLIENTE)
def actualizar_item(request, pk):
    """RF-09: cambia la cantidad de un artículo del carrito (AJAX)."""
    carrito_actual = obtener_carrito(request.user)
    item = get_object_or_404(carrito_actual.items.select_related("producto"), pk=pk)

    try:
        cantidad = int(request.POST.get("cantidad", 1))
    except (TypeError, ValueError):
        cantidad = 1

    if cantidad < 1:
        return JsonResponse(
            {"ok": False, "mensaje": "La cantidad mínima es 1."}, status=400
        )

    if cantidad > item.producto.stock:
        return JsonResponse(
            {
                "ok": False,
                "mensaje": f"Solo quedan {item.producto.stock} unidades disponibles.",
                "cantidad": item.cantidad,
            },
            status=400,
        )

    item.cantidad = cantidad
    item.save(update_fields=["cantidad"])

    datos = resumen_carrito(carrito_actual)
    datos["subtotal"] = pesos(item.subtotal)
    return JsonResponse(datos)


@require_POST
@rol_requerido(Usuario.Rol.CLIENTE)
def eliminar_item(request, pk):
    """RF-09: quita un artículo del carrito (AJAX)."""
    carrito_actual = obtener_carrito(request.user)
    item = get_object_or_404(carrito_actual.items, pk=pk)
    item.delete()

    datos = resumen_carrito(carrito_actual)
    datos["mensaje"] = "Artículo eliminado del carrito."
    return JsonResponse(datos)


# ==================================================================
# RF-10 Pago y orden de compra
# ==================================================================

@rol_requerido(Usuario.Rol.CLIENTE)
def confirmar_compra(request):
    """
    P-06 Confirmar compra.

    Segundo paso de la compra (RNF-01: carrito, confirmar y listo). Valida
    el stock dentro de una transacción, genera el folio, descuenta las
    existencias y vacía el carrito.
    """
    carrito_actual = obtener_carrito(request.user)
    items = list(carrito_actual.items.select_related("producto"))

    if not items:
        messages.warning(request, "Tu carrito está vacío.")
        return redirect("catalogo:lista")

    direcciones = request.user.direcciones.filter(activa=True)
    if not direcciones.exists():
        messages.warning(
            request, "Primero registra una dirección de envío para poder comprar."
        )
        return redirect("usuarios:direccion_nueva")

    formulario = ConfirmarCompraForm(
        request.POST or None,
        request.FILES or None,
        cliente=request.user,
        requiere_receta=carrito_actual.requiere_receta,
    )

    if request.method == "POST" and formulario.is_valid():
        try:
            pedido = crear_pedido(
                cliente=request.user,
                carrito_actual=carrito_actual,
                direccion=formulario.cleaned_data["direccion"],
                metodo_pago=formulario.cleaned_data["metodo_pago"],
                receta=formulario.cleaned_data.get("receta_adjunta"),
            )
        except ValidationError as error:
            messages.error(request, error.messages[0])
            return redirect("pedidos:carrito")

        messages.success(request, f"Pedido {pedido.folio} registrado correctamente.")
        return redirect("pedidos:confirmacion", pk=pedido.pk)

    if request.method == "POST":
        messages.error(request, "Revisa los datos para completar tu compra.")

    contexto = {
        "formulario": formulario,
        "items": items,
        "total": carrito_actual.total,
        "requiere_receta": carrito_actual.requiere_receta,
    }
    return render(request, "pedidos/confirmar.html", contexto)


@transaction.atomic
def crear_pedido(cliente, carrito_actual, direccion, metodo_pago, receta=None):
    """
    Crea el pedido completo de forma atómica (RF-10).

    Bloquea los artículos con select_for_update para que dos compras
    simultáneas no dejen el stock en negativo (RF-07). Si algo falla, la
    transacción se deshace entera y no se crea nada.
    """
    items = list(carrito_actual.items.select_related("producto"))
    if not items:
        raise ValidationError("Tu carrito está vacío.")

    # Se bloquean los renglones de producto hasta terminar la transacción
    bloqueados = Producto.objects.select_for_update().filter(
        pk__in=[item.producto_id for item in items]
    )
    productos = {producto.pk: producto for producto in bloqueados}

    total = Decimal("0.00")
    for item in items:
        producto = productos.get(item.producto_id)
        if producto is None or not producto.activo:
            raise ValidationError(f"«{item.producto.nombre}» ya no está disponible.")
        if producto.stock < item.cantidad:
            raise ValidationError(
                f"No hay existencias suficientes de «{producto.nombre}»: "
                f"quedan {producto.stock} y pediste {item.cantidad}."
            )
        total += producto.precio * item.cantidad

    pedido = Pedido.objects.create(
        folio=Pedido.generar_folio(),
        cliente=cliente,
        direccion=direccion,
        estado=Pedido.Estado.EN_PREPARACION,
        total=total,
        receta_adjunta=receta,
    )

    for item in items:
        producto = productos[item.producto_id]
        DetallePedido.objects.create(
            pedido=pedido,
            producto=producto,
            cantidad=item.cantidad,
            # El precio se copia tal como está en el momento de la compra
            precio_unitario=producto.precio,
        )
        # El stock baja dentro de la misma transacción (RF-07)
        Producto.objects.filter(pk=producto.pk).update(
            stock=F("stock") - item.cantidad
        )

    # El cobro es simulado: no hay pasarela real
    Pago.objects.create(
        pedido=pedido,
        metodo=metodo_pago,
        monto=total,
        estado=(
            Pago.Estado.PENDIENTE
            if metodo_pago == Pago.Metodo.CONTRA_ENTREGA
            else Pago.Estado.PAGADO
        ),
    )

    HistorialEstado.objects.create(
        pedido=pedido, usuario=cliente, estado=Pedido.Estado.EN_PREPARACION
    )

    carrito_actual.vaciar()
    return pedido


@rol_requerido(Usuario.Rol.CLIENTE)
def confirmacion(request, pk):
    """Pantalla de confirmación con el folio del pedido (RF-10)."""
    pedido = get_object_or_404(
        Pedido.objects.select_related("direccion", "pago"), pk=pk, cliente=request.user
    )
    contexto = {
        "pedido": pedido,
        "detalles": pedido.detalles.select_related("producto"),
    }
    return render(request, "pedidos/confirmacion.html", contexto)


# ==================================================================
# RF-13 Seguimiento del cliente
# ==================================================================

@rol_requerido(Usuario.Rol.CLIENTE)
def mis_pedidos(request):
    """P-07 Mis pedidos: el cliente solo ve los suyos."""
    pedidos = (
        Pedido.objects.filter(cliente=request.user)
        .select_related("direccion", "pago")
        .prefetch_related("detalles")
    )

    estado = request.GET.get("estado", "").strip()
    if estado in Pedido.Estado.values:
        pedidos = pedidos.filter(estado=estado)

    contexto = {
        "pedidos": pedidos,
        "estados": Pedido.Estado.choices,
        "estado_elegido": estado,
    }
    return render(request, "pedidos/mis_pedidos.html", contexto)


@rol_requerido(Usuario.Rol.CLIENTE)
def detalle_mi_pedido(request, pk):
    """P-07 Detalle del pedido con su historial de estados (RF-13)."""
    pedido = get_object_or_404(
        Pedido.objects.select_related("direccion", "pago", "repartidor"),
        pk=pk,
        cliente=request.user,
    )
    contexto = {
        "pedido": pedido,
        "detalles": pedido.detalles.select_related("producto"),
        "historial": pedido.historial.select_related("usuario"),
    }
    return render(request, "pedidos/detalle_cliente.html", contexto)


@require_POST
@rol_requerido(Usuario.Rol.CLIENTE)
def cancelar_pedido(request, pk):
    """RF-13: el cliente cancela su pedido mientras está en preparación."""
    pedido = get_object_or_404(Pedido, pk=pk, cliente=request.user)

    try:
        pedido.cambiar_estado(Pedido.Estado.CANCELADO, request.user)
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("pedidos:detalle_mi_pedido", pk=pedido.pk)

    messages.success(
        request,
        f"El pedido {pedido.folio} se canceló y las existencias se repusieron.",
    )
    return redirect("pedidos:detalle_mi_pedido", pk=pedido.pk)


# ==================================================================
# RF-11 Gestión de pedidos (Empleado)
# ==================================================================

@rol_requerido(Usuario.Rol.EMPLEADO)
def panel(request):
    """P-11 Panel de pedidos: los que faltan por mover, con filtro y buscador."""
    pedidos = Pedido.objects.select_related("cliente", "repartidor", "pago")

    estado = request.GET.get("estado", "").strip()
    if estado in Pedido.Estado.values:
        pedidos = pedidos.filter(estado=estado)
    elif not estado:
        # Por omisión interesan los pedidos que todavía hay que atender
        pedidos = pedidos.exclude(
            estado__in=[
                Pedido.Estado.ENTREGADO,
                Pedido.Estado.CANCELADO,
                Pedido.Estado.DEVUELTO,
            ]
        )

    busqueda = request.GET.get("q", "").strip()
    if busqueda:
        pedidos = pedidos.filter(folio__icontains=busqueda)

    contexto = {
        "pedidos": pedidos,
        "estados": Pedido.Estado.choices,
        "estado_elegido": estado,
        "busqueda": busqueda,
        "en_preparacion": Pedido.objects.filter(
            estado=Pedido.Estado.EN_PREPARACION
        ).count(),
    }
    return render(request, "pedidos/panel.html", contexto)


@rol_requerido(Usuario.Rol.EMPLEADO)
def detalle_pedido(request, pk):
    """P-11 Detalle del pedido con la asignación de repartidor (RF-11)."""
    pedido = get_object_or_404(
        Pedido.objects.select_related("cliente", "direccion", "pago", "repartidor"),
        pk=pk,
    )

    contexto = {
        "pedido": pedido,
        "detalles": pedido.detalles.select_related("producto"),
        "historial": pedido.historial.select_related("usuario"),
        "formulario": AsignarRepartidorForm(),
        # Pares (valor, etiqueta) de los estados a los que puede pasar
        "transiciones": [
            (estado.value, estado.label) for estado in pedido.transiciones_posibles()
        ],
    }
    return render(request, "pedidos/detalle_pedido.html", contexto)


@require_POST
@rol_requerido(Usuario.Rol.EMPLEADO)
def asignar_repartidor(request, pk):
    """
    RF-11: el Empleado asigna al repartidor.

    Al asignarlo, el pedido pasa de «En preparación» a «En camino» y el
    cambio queda registrado en el historial con su fecha y hora.
    """
    pedido = get_object_or_404(Pedido, pk=pk)
    formulario = AsignarRepartidorForm(request.POST)

    if not formulario.is_valid():
        messages.error(request, "Elige al repartidor que hará la entrega.")
        return redirect("pedidos:detalle_pedido", pk=pedido.pk)

    repartidor = formulario.cleaned_data["repartidor"]

    try:
        pedido.cambiar_estado(Pedido.Estado.EN_CAMINO, request.user)
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("pedidos:detalle_pedido", pk=pedido.pk)

    pedido.repartidor = repartidor
    pedido.save(update_fields=["repartidor"])

    messages.success(
        request,
        f"El pedido {pedido.folio} va en camino con {repartidor.nombre_completo}.",
    )
    return redirect("pedidos:detalle_pedido", pk=pedido.pk)


@require_POST
@rol_requerido(Usuario.Rol.EMPLEADO)
def cambiar_estado(request, pk):
    """RF-11: el Empleado mueve el pedido al siguiente estado permitido."""
    pedido = get_object_or_404(Pedido, pk=pk)
    nuevo_estado = request.POST.get("estado", "")

    try:
        pedido.cambiar_estado(nuevo_estado, request.user)
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("pedidos:detalle_pedido", pk=pedido.pk)

    messages.success(
        request,
        f"El pedido {pedido.folio} quedó como «{pedido.get_estado_display()}».",
    )
    return redirect("pedidos:detalle_pedido", pk=pedido.pk)


# ==================================================================
# RF-12 Entregas (Repartidor)
# ==================================================================

@rol_requerido(Usuario.Rol.REPARTIDOR)
def mis_entregas(request):
    """
    P-12 Mis entregas.

    El repartidor solo ve los pedidos que tiene asignados, con la dirección
    y el teléfono del cliente. La pantalla está pensada para verse en el
    celular (RNF-02).
    """
    pedidos = Pedido.objects.filter(repartidor=request.user).select_related(
        "cliente", "direccion", "pago"
    )

    pendientes = pedidos.filter(estado=Pedido.Estado.EN_CAMINO)
    entregados = pedidos.filter(estado=Pedido.Estado.ENTREGADO)

    contexto = {
        "pendientes": pendientes,
        "entregados": entregados,
        "total_pendientes": pendientes.count(),
    }
    return render(request, "pedidos/mis_entregas.html", contexto)


@require_POST
@rol_requerido(Usuario.Rol.REPARTIDOR)
def confirmar_entrega(request, pk):
    """RF-12: al confirmar la entrega el pedido pasa a «Entregado»."""
    pedido = get_object_or_404(Pedido, pk=pk, repartidor=request.user)

    try:
        pedido.cambiar_estado(Pedido.Estado.ENTREGADO, request.user)
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("pedidos:mis_entregas")

    # El pago contra entrega se cobra justo al entregar
    pago = getattr(pedido, "pago", None)
    if pago and pago.metodo == Pago.Metodo.CONTRA_ENTREGA:
        pago.estado = Pago.Estado.PAGADO
        pago.save(update_fields=["estado"])

    messages.success(request, f"Entrega del pedido {pedido.folio} confirmada.")
    return redirect("pedidos:mis_entregas")


# ==================================================================
# RNF-03 La receta solo la ve su dueño y el personal autorizado
# ==================================================================

@rol_requerido(
    Usuario.Rol.CLIENTE,
    Usuario.Rol.EMPLEADO,
    Usuario.Rol.ADMINISTRADOR,
    Usuario.Rol.SOPORTE,
)
def ver_receta(request, pk):
    """
    Entrega el archivo de la receta médica de un pedido.

    El cliente solo puede abrir la suya; el personal interno (Empleado,
    Administrador y Soporte) puede abrir cualquiera, porque necesita
    revisarlas para surtir el pedido o atender una devolución.
    """
    pedido = get_object_or_404(Pedido, pk=pk)

    if request.user.es_cliente and pedido.cliente_id != request.user.pk:
        raise PermissionDenied("Esta receta no es tuya.")

    if not pedido.receta_adjunta:
        raise Http404("Este pedido no tiene receta adjunta.")

    return FileResponse(pedido.receta_adjunta.open("rb"))
