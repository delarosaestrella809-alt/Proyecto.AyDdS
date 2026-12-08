"""
Vistas del módulo de soporte (RF-14).

Cliente -> ayuda, mi_ticket
Soporte -> bandeja, atender_ticket, responder, cambiar_estado,
           aprobar_devolucion, completar_devolucion
"""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from pedidos.models import Pedido
from usuarios.decoradores import rol_requerido
from usuarios.models import Usuario

from .forms import RespuestaForm, TicketForm
from .models import Ticket


# ==================================================================
# RF-14 Lado del cliente
# ==================================================================

@rol_requerido(Usuario.Rol.CLIENTE)
def ayuda(request):
    """
    P-09 Ayuda: formulario de ticket nuevo y lista de mis tickets.

    Las dos cosas van en la misma pantalla, tal como se diseñó.
    """
    if request.method == "POST":
        formulario = TicketForm(request.POST, cliente=request.user)
        if formulario.is_valid():
            ticket = formulario.save(commit=False)
            ticket.cliente = request.user
            ticket.save()
            messages.success(
                request,
                f"Tu solicitud #{ticket.pk} quedó registrada. Soporte te responderá pronto.",
            )
            return redirect("soporte:mi_ticket", pk=ticket.pk)
        messages.error(request, "Revisa los datos de tu solicitud.")
    else:
        formulario = TicketForm(cliente=request.user)

    contexto = {
        "formulario": formulario,
        "tickets": Ticket.objects.filter(cliente=request.user).select_related("pedido"),
    }
    return render(request, "soporte/ayuda.html", contexto)


@rol_requerido(Usuario.Rol.CLIENTE)
def mi_ticket(request, pk):
    """P-09: el cliente ve su ticket, el estado y las respuestas (RF-14)."""
    ticket = get_object_or_404(
        Ticket.objects.select_related("pedido"), pk=pk, cliente=request.user
    )

    if request.method == "POST":
        if ticket.esta_cerrado:
            messages.error(request, "Este ticket ya está cerrado.")
            return redirect("soporte:mi_ticket", pk=ticket.pk)

        formulario = RespuestaForm(request.POST)
        if formulario.is_valid():
            respuesta = formulario.save(commit=False)
            respuesta.ticket = ticket
            respuesta.autor = request.user
            respuesta.save()
            messages.success(request, "Mensaje enviado.")
            return redirect("soporte:mi_ticket", pk=ticket.pk)
        messages.error(request, "Escribe un mensaje antes de enviarlo.")
    else:
        formulario = RespuestaForm()

    contexto = {
        "ticket": ticket,
        "respuestas": ticket.respuestas.select_related("autor"),
        "formulario": formulario,
    }
    return render(request, "soporte/mi_ticket.html", contexto)


# ==================================================================
# RF-14 Lado de Soporte
# ==================================================================

@rol_requerido(Usuario.Rol.SOPORTE)
def bandeja(request):
    """
    P-13 Bandeja de tickets.

    Por omisión muestra los que faltan por atender; con los filtros se ven
    también los cerrados.
    """
    tickets = Ticket.objects.select_related("cliente", "pedido")

    estado = request.GET.get("estado", "").strip()
    if estado in Ticket.Estado.values:
        tickets = tickets.filter(estado=estado)
    elif not estado:
        tickets = tickets.exclude(estado=Ticket.Estado.CERRADO)

    tipo = request.GET.get("tipo", "").strip()
    if tipo in Ticket.Tipo.values:
        tickets = tickets.filter(tipo=tipo)

    busqueda = request.GET.get("q", "").strip()
    if busqueda:
        tickets = tickets.filter(
            Q(asunto__icontains=busqueda)
            | Q(cliente__first_name__icontains=busqueda)
            | Q(cliente__last_name__icontains=busqueda)
            | Q(cliente__correo__icontains=busqueda)
        )

    contexto = {
        "tickets": tickets,
        "estados": Ticket.Estado.choices,
        "tipos": Ticket.Tipo.choices,
        "estado_elegido": estado,
        "tipo_elegido": tipo,
        "busqueda": busqueda,
        "abiertos": Ticket.objects.filter(estado=Ticket.Estado.ABIERTO).count(),
        "devoluciones": Ticket.objects.filter(
            tipo=Ticket.Tipo.DEVOLUCION, estado=Ticket.Estado.ABIERTO
        ).count(),
    }
    return render(request, "soporte/bandeja.html", contexto)


@rol_requerido(Usuario.Rol.SOPORTE)
def atender_ticket(request, pk):
    """
    P-13 Detalle del ticket para Soporte (RF-14).

    Desde aquí se responde, se aprueba la devolución y se cierra.
    """
    ticket = get_object_or_404(
        Ticket.objects.select_related("cliente", "pedido"), pk=pk
    )

    contexto = {
        "ticket": ticket,
        "respuestas": ticket.respuestas.select_related("autor"),
        "formulario": RespuestaForm(),
    }
    return render(request, "soporte/atender_ticket.html", contexto)


@require_POST
@rol_requerido(Usuario.Rol.SOPORTE)
def responder(request, pk):
    """
    RF-14: Soporte contesta el ticket.

    Al primer mensaje, el ticket pasa de "Abierto" a "En atención" para que
    el resto del equipo sepa que alguien ya lo tomó.
    """
    ticket = get_object_or_404(Ticket, pk=pk)

    if ticket.esta_cerrado:
        messages.error(request, "Este ticket ya está cerrado.")
        return redirect("soporte:atender_ticket", pk=ticket.pk)

    formulario = RespuestaForm(request.POST)
    if not formulario.is_valid():
        messages.error(request, "Escribe un mensaje antes de enviarlo.")
        return redirect("soporte:atender_ticket", pk=ticket.pk)

    respuesta = formulario.save(commit=False)
    respuesta.ticket = ticket
    respuesta.autor = request.user
    respuesta.save()

    if ticket.estado == Ticket.Estado.ABIERTO:
        ticket.estado = Ticket.Estado.EN_ATENCION
        ticket.save(update_fields=["estado"])

    messages.success(request, "Respuesta enviada al cliente.")
    return redirect("soporte:atender_ticket", pk=ticket.pk)


@require_POST
@rol_requerido(Usuario.Rol.SOPORTE)
def cerrar_ticket(request, pk):
    """RF-14: Soporte cierra el ticket cuando la solicitud quedó resuelta."""
    ticket = get_object_or_404(Ticket, pk=pk)

    ticket.estado = Ticket.Estado.CERRADO
    ticket.save(update_fields=["estado"])

    messages.success(request, f"El ticket #{ticket.pk} quedó cerrado.")
    return redirect("soporte:atender_ticket", pk=ticket.pk)


@require_POST
@rol_requerido(Usuario.Rol.SOPORTE)
def aprobar_devolucion(request, pk):
    """
    RF-14: Soporte autoriza la devolución de un pedido entregado.

    El pedido pasa a "En devolución" usando el mismo método que valida las
    transiciones, así que el cambio queda en el historial del pedido.
    """
    ticket = get_object_or_404(Ticket.objects.select_related("pedido"), pk=pk)

    if not ticket.puede_aprobar_devolucion:
        messages.error(
            request,
            "Solo se puede autorizar la devolución de un pedido entregado "
            "y ligado a un ticket de devolución.",
        )
        return redirect("soporte:atender_ticket", pk=ticket.pk)

    try:
        ticket.pedido.cambiar_estado(Pedido.Estado.EN_DEVOLUCION, request.user)
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("soporte:atender_ticket", pk=ticket.pk)

    if ticket.estado == Ticket.Estado.ABIERTO:
        ticket.estado = Ticket.Estado.EN_ATENCION
        ticket.save(update_fields=["estado"])

    messages.success(
        request,
        f"Devolución autorizada: el pedido {ticket.pedido.folio} quedó en devolución.",
    )
    return redirect("soporte:atender_ticket", pk=ticket.pk)


@require_POST
@rol_requerido(Usuario.Rol.SOPORTE)
def completar_devolucion(request, pk):
    """RF-14: la devolución termina y el pedido queda como "Devuelto"."""
    ticket = get_object_or_404(Ticket.objects.select_related("pedido"), pk=pk)

    if ticket.pedido is None:
        messages.error(request, "Este ticket no tiene un pedido ligado.")
        return redirect("soporte:atender_ticket", pk=ticket.pk)

    try:
        ticket.pedido.cambiar_estado(Pedido.Estado.DEVUELTO, request.user)
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("soporte:atender_ticket", pk=ticket.pk)

    messages.success(
        request, f"El pedido {ticket.pedido.folio} quedó registrado como devuelto."
    )
    return redirect("soporte:atender_ticket", pk=ticket.pk)
