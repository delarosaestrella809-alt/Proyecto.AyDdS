"""
Vistas del módulo de veterinaria (RF-16).

Cliente       -> inicio, mascota_nueva/editar/eliminar, agendar, cancelar_cita
Veterinario   -> agenda, registrar_diagnostico
Administrador -> servicios, servicio_nuevo/editar/cambiar_estado
"""

from datetime import date, time, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from usuarios.decoradores import rol_requerido
from usuarios.models import Usuario

from .forms import (
    BuscarHorarioForm,
    ConfirmarCitaForm,
    DiagnosticoForm,
    MascotaForm,
    ServicioForm,
)
from .horarios import agenda_del_dia, momento_de, ya_paso
from .models import Cita, Mascota, ServicioVeterinario


# ==================================================================
# Funciones de apoyo
# ==================================================================

def veterinarios_activos():
    """Lista de veterinarios que pueden atender citas."""
    return list(
        Usuario.objects.filter(rol=Usuario.Rol.VETERINARIO, is_active=True).order_by(
            "first_name", "last_name"
        )
    )


def horarios_ocupados(dia):
    """
    Pares (veterinario, instante) que ya tienen cita ese día.

    Solo cuentan las citas agendadas: las canceladas liberan su horario.
    """
    inicio = momento_de(dia, time.min)
    fin = inicio + timedelta(days=1)

    citas = Cita.objects.filter(
        fecha_hora__gte=inicio,
        fecha_hora__lt=fin,
        estado=Cita.Estado.AGENDADA,
    ).values_list("veterinario_id", "fecha_hora")

    return {(veterinario, fecha_hora) for veterinario, fecha_hora in citas}


def leer_fecha(texto, por_omision=None):
    """Convierte un texto 'AAAA-MM-DD' en fecha; si falla, usa la dada."""
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return por_omision or timezone.localdate()


# ==================================================================
# RF-16 Lado del cliente
# ==================================================================

@rol_requerido(Usuario.Rol.CLIENTE)
def inicio(request):
    """P-08 Servicio veterinario: mis mascotas y mis citas."""
    citas = (
        Cita.objects.filter(mascota__dueno=request.user)
        .select_related("mascota", "servicio", "veterinario")
    )

    contexto = {
        "mascotas": request.user.mascotas.filter(activa=True),
        "proximas": citas.filter(estado=Cita.Estado.AGENDADA),
        "historial": citas.exclude(estado=Cita.Estado.AGENDADA).order_by("-fecha_hora"),
        "servicios": ServicioVeterinario.objects.filter(activo=True),
    }
    return render(request, "veterinaria/inicio.html", contexto)


@rol_requerido(Usuario.Rol.CLIENTE)
def mascota_nueva(request):
    """RF-16: el cliente registra una mascota."""
    if request.method == "POST":
        formulario = MascotaForm(request.POST)
        if formulario.is_valid():
            mascota = formulario.save(commit=False)
            mascota.dueno = request.user
            mascota.save()
            messages.success(request, f"{mascota.nombre} quedó registrada.")
            return redirect("veterinaria:inicio")
        messages.error(request, "Revisa los datos de tu mascota.")
    else:
        formulario = MascotaForm()

    contexto = {"formulario": formulario, "titulo": "Registrar mascota"}
    return render(request, "veterinaria/mascota_form.html", contexto)


@rol_requerido(Usuario.Rol.CLIENTE)
def mascota_editar(request, pk):
    """RF-16: el cliente corrige los datos de su mascota."""
    mascota = get_object_or_404(Mascota, pk=pk, dueno=request.user, activa=True)

    if request.method == "POST":
        formulario = MascotaForm(request.POST, instance=mascota)
        if formulario.is_valid():
            formulario.save()
            messages.success(request, f"Los datos de {mascota.nombre} se actualizaron.")
            return redirect("veterinaria:inicio")
        messages.error(request, "Revisa los datos de tu mascota.")
    else:
        formulario = MascotaForm(instance=mascota)

    contexto = {
        "formulario": formulario,
        "titulo": f"Editar a {mascota.nombre}",
        "mascota": mascota,
    }
    return render(request, "veterinaria/mascota_form.html", contexto)


@rol_requerido(Usuario.Rol.CLIENTE)
def mascota_eliminar(request, pk):
    """
    RF-16: el cliente da de baja una mascota.

    Es un borrado lógico: sus citas anteriores conservan el diagnóstico.
    """
    mascota = get_object_or_404(Mascota, pk=pk, dueno=request.user, activa=True)

    if request.method == "POST":
        pendientes = mascota.citas.filter(estado=Cita.Estado.AGENDADA)
        for cita in pendientes:
            cita.estado = Cita.Estado.CANCELADA
            cita.save(update_fields=["estado"])

        mascota.activa = False
        mascota.save(update_fields=["activa"])

        if pendientes:
            messages.warning(
                request,
                f"{mascota.nombre} se dio de baja y se cancelaron sus citas pendientes.",
            )
        else:
            messages.success(request, f"{mascota.nombre} se dio de baja.")
        return redirect("veterinaria:inicio")

    contexto = {"mascota": mascota}
    return render(request, "veterinaria/mascota_eliminar.html", contexto)


@rol_requerido(Usuario.Rol.CLIENTE)
def agendar(request):
    """
    P-08 Agendar cita (RF-16).

    Dos pasos en la misma pantalla: primero se eligen mascota, servicio y
    día, y entonces aparece la cuadrícula con los horarios libres; al
    confirmar se vuelve a comprobar que el horario siga disponible.
    """
    if not request.user.mascotas.filter(activa=True).exists():
        messages.warning(
            request, "Primero registra a tu mascota para poder agendar una cita."
        )
        return redirect("veterinaria:mascota_nueva")

    # --- Segundo paso: confirmar la cita ---
    if request.method == "POST":
        formulario = ConfirmarCitaForm(request.POST, cliente=request.user)
        if formulario.is_valid():
            try:
                cita = crear_cita(
                    mascota=formulario.cleaned_data["mascota"],
                    servicio=formulario.cleaned_data["servicio"],
                    dia=formulario.cleaned_data["fecha"],
                    hora=formulario.cleaned_data["hora"],
                    motivo=formulario.cleaned_data["motivo"],
                )
            except ValidationError as error:
                messages.error(request, error.messages[0])
                return redirect(
                    f"{request.path}?mascota={request.POST.get('mascota', '')}"
                    f"&servicio={request.POST.get('servicio', '')}"
                    f"&fecha={request.POST.get('fecha', '')}"
                )

            messages.success(
                request,
                f"Cita agendada para {cita.mascota.nombre} el "
                f"{timezone.localtime(cita.fecha_hora):%d/%m/%Y a las %H:%M} "
                f"con {cita.veterinario.nombre_completo}.",
            )
            return redirect("veterinaria:inicio")

        messages.error(request, "Revisa los datos de la cita.")

    # --- Primer paso: elegir mascota, servicio y día ---
    datos = request.GET or None
    buscador = BuscarHorarioForm(datos, cliente=request.user)

    cuadricula = None
    seleccion = None
    if datos and buscador.is_valid():
        seleccion = buscador.cleaned_data
        cuadricula = agenda_del_dia(
            seleccion["fecha"],
            veterinarios_activos(),
            horarios_ocupados(seleccion["fecha"]),
        )

    contexto = {
        "buscador": buscador,
        "cuadricula": cuadricula,
        "seleccion": seleccion,
        "hay_veterinarios": bool(veterinarios_activos()),
        "minimo": timezone.localdate(),
    }
    return render(request, "veterinaria/agendar.html", contexto)


@transaction.atomic
def crear_cita(mascota, servicio, dia, hora, motivo):
    """
    Registra la cita comprobando que el horario siga libre (RF-16).

    Se vuelve a validar aquí, y no solo al dibujar la cuadrícula, porque
    entre que el cliente vio los horarios y confirmó pudo haber entrado
    otra cita. Si aun así dos confirmaciones coinciden, la restricción de
    unicidad de la base de datos lo impide.
    """
    if ya_paso(dia, hora):
        raise ValidationError("Ese horario ya pasó. Elige otro.")

    instante = momento_de(dia, hora)
    ocupados = horarios_ocupados(dia)

    veterinario = next(
        (
            quien
            for quien in veterinarios_activos()
            if (quien.pk, instante) not in ocupados
        ),
        None,
    )
    if veterinario is None:
        raise ValidationError(
            "Alguien acaba de tomar ese horario. Elige otro de la lista."
        )

    try:
        return Cita.objects.create(
            mascota=mascota,
            servicio=servicio,
            veterinario=veterinario,
            fecha_hora=instante,
            motivo=motivo,
            estado=Cita.Estado.AGENDADA,
        )
    except IntegrityError as error:
        raise ValidationError(
            "Alguien acaba de tomar ese horario. Elige otro de la lista."
        ) from error


@require_POST
@rol_requerido(Usuario.Rol.CLIENTE)
def cancelar_cita(request, pk):
    """RF-16: el cliente cancela su cita y el horario queda libre."""
    cita = get_object_or_404(Cita, pk=pk, mascota__dueno=request.user)

    try:
        cita.cancelar()
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("veterinaria:inicio")

    messages.success(request, f"La cita de {cita.mascota.nombre} quedó cancelada.")
    return redirect("veterinaria:inicio")


# ==================================================================
# RF-16 Lado del veterinario
# ==================================================================

@rol_requerido(Usuario.Rol.VETERINARIO)
def agenda(request):
    """
    P-16 Agenda del día (RF-16).

    El veterinario ve solo sus citas, del día que elija (hoy por omisión).
    """
    dia = leer_fecha(request.GET.get("fecha"))

    inicio_dia = momento_de(dia, time.min)
    fin_dia = inicio_dia + timedelta(days=1)

    citas = (
        Cita.objects.filter(
            veterinario=request.user,
            fecha_hora__gte=inicio_dia,
            fecha_hora__lt=fin_dia,
        )
        .select_related("mascota", "mascota__dueno", "servicio")
    )

    contexto = {
        "dia": dia,
        "ayer": dia - timedelta(days=1),
        "manana": dia + timedelta(days=1),
        "hoy": timezone.localdate(),
        "citas": citas,
        "pendientes": citas.filter(estado=Cita.Estado.AGENDADA).count(),
        "formulario": DiagnosticoForm(),
    }
    return render(request, "veterinaria/agenda.html", contexto)


@require_POST
@rol_requerido(Usuario.Rol.VETERINARIO)
def registrar_diagnostico(request, pk):
    """RF-16: el veterinario escribe el diagnóstico y la cita pasa a atendida."""
    cita = get_object_or_404(Cita, pk=pk)
    formulario = DiagnosticoForm(request.POST)

    # Se vuelve al día de la cita, nunca a una dirección que venga en el
    # formulario: así no se puede usar para mandar al usuario a otro sitio.
    dia = timezone.localtime(cita.fecha_hora).date()
    destino = f"{reverse('veterinaria:agenda')}?fecha={dia:%Y-%m-%d}"

    if not formulario.is_valid():
        messages.error(request, "Escribe el diagnóstico antes de guardar.")
        return redirect(destino)

    try:
        cita.registrar_diagnostico(
            formulario.cleaned_data["diagnostico"], request.user
        )
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect(destino)

    messages.success(
        request,
        f"Diagnóstico registrado. La cita de {cita.mascota.nombre} quedó atendida.",
    )
    return redirect(destino)


# ==================================================================
# RF-16 Gestión de servicios (Administrador)
# ==================================================================

@rol_requerido(Usuario.Rol.ADMINISTRADOR)
def servicios(request):
    """P-16 Servicios veterinarios: listado para el Administrador."""
    contexto = {
        "servicios": ServicioVeterinario.objects.all(),
        "activos": ServicioVeterinario.objects.filter(activo=True).count(),
    }
    return render(request, "veterinaria/servicios.html", contexto)


@rol_requerido(Usuario.Rol.ADMINISTRADOR)
def servicio_nuevo(request):
    """RF-16: alta de un servicio veterinario."""
    if request.method == "POST":
        formulario = ServicioForm(request.POST)
        if formulario.is_valid():
            servicio = formulario.save()
            messages.success(request, f'El servicio "{servicio.nombre}" se dio de alta.')
            return redirect("veterinaria:servicios")
        messages.error(request, "Faltan datos o hay errores: revisa el formulario.")
    else:
        formulario = ServicioForm()

    contexto = {"formulario": formulario, "titulo": "Nuevo servicio"}
    return render(request, "veterinaria/servicio_form.html", contexto)


@rol_requerido(Usuario.Rol.ADMINISTRADOR)
def servicio_editar(request, pk):
    """RF-16: modificación de un servicio veterinario."""
    servicio = get_object_or_404(ServicioVeterinario, pk=pk)

    if request.method == "POST":
        formulario = ServicioForm(request.POST, instance=servicio)
        if formulario.is_valid():
            formulario.save()
            messages.success(request, f'El servicio "{servicio.nombre}" se actualizó.')
            return redirect("veterinaria:servicios")
        messages.error(request, "Faltan datos o hay errores: revisa el formulario.")
    else:
        formulario = ServicioForm(instance=servicio)

    contexto = {
        "formulario": formulario,
        "titulo": f"Editar: {servicio.nombre}",
        "servicio": servicio,
    }
    return render(request, "veterinaria/servicio_form.html", contexto)


@require_POST
@rol_requerido(Usuario.Rol.ADMINISTRADOR)
def servicio_cambiar_estado(request, pk):
    """
    RF-16: da de baja o reactiva un servicio.

    No se borra, porque puede estar en citas anteriores; solo deja de
    ofrecerse al agendar.
    """
    servicio = get_object_or_404(ServicioVeterinario, pk=pk)

    servicio.activo = not servicio.activo
    servicio.save(update_fields=["activo"])

    if servicio.activo:
        messages.success(request, f'"{servicio.nombre}" vuelve a ofrecerse.')
    else:
        messages.warning(
            request, f'"{servicio.nombre}" se dio de baja y ya no aparece al agendar.'
        )
    return redirect("veterinaria:servicios")
