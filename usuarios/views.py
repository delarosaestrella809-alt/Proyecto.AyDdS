"""
Vistas del módulo de usuarios.

RF-01 Registro de clientes      -> registro
RF-02 Inicio y cierre de sesión -> InicioSesionView, CierreSesionView, inicio
RF-03 Perfil y direcciones      -> perfil, direccion_nueva/editar/eliminar
RF-04 Cuentas y roles           -> se completa en la Etapa 2
"""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .decoradores import rol_requerido, url_inicio_por_rol
from .forms import (
    CuentaInternaForm,
    DireccionForm,
    InicioSesionForm,
    PerfilForm,
    RegistroClienteForm,
)
from .models import Direccion, Usuario


# ------------------------------------------------------------------
# RF-01 Registro de clientes
# ------------------------------------------------------------------

def registro(request):
    """
    P-01: formulario de registro público.

    Con datos validos y correo nuevo crea la cuenta (rol CLIENTE), inicia la
    sesión y muestra el mensaje de confirmación. Con datos invalidos o correo
    duplicado vuelve a mostrar el formulario con los mensajes de error.
    """
    if request.user.is_authenticated:
        return redirect("usuarios:inicio")

    if request.method == "POST":
        formulario = RegistroClienteForm(request.POST)
        if formulario.is_valid():
            usuario = formulario.save()
            login(request, usuario)
            messages.success(
                request,
                f"Cuenta creada correctamente. Bienvenido(a), {usuario.first_name}.",
            )
            return redirect("usuarios:inicio")
        messages.error(request, "Revisa los datos marcados: no se pudo crear la cuenta.")
    else:
        formulario = RegistroClienteForm()

    return render(request, "usuarios/registro.html", {"formulario": formulario})


# ------------------------------------------------------------------
# RF-02 Inicio y cierre de sesión
# ------------------------------------------------------------------

class InicioSesionView(LoginView):
    """
    P-01: inicio de sesión con correo y contraseña.

    Al entrar, el usuario se manda a 'usuarios:inicio', que lo reenvia a la
    pantalla principal de su rol.
    """

    template_name = "usuarios/login.html"
    authentication_form = InicioSesionForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        messages.success(
            self.request, f"Hola, {form.get_user().nombre_completo}."
        )
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(self.request, "El correo o la contraseña son incorrectos.")
        return super().form_invalid(form)


class CierreSesionView(LogoutView):
    """Cierra la sesión (por POST) y la deja invalidada."""

    next_page = "usuarios:login"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            messages.info(request, "Cerraste sesión correctamente.")
        return super().dispatch(request, *args, **kwargs)


@login_required
def inicio(request):
    """Reenvia a cada usuario a la pantalla principal que le toca por su rol."""
    return redirect(url_inicio_por_rol(request.user))


# ------------------------------------------------------------------
# RF-03 Perfil y direcciones
# ------------------------------------------------------------------

@login_required
def perfil(request):
    """
    P-02 Mi cuenta: datos personales y lista de direcciones de envío.

    Las direcciones solo se muestran a los clientes, que son quiénes compran.
    """
    if request.method == "POST":
        formulario = PerfilForm(request.POST, instance=request.user)
        if formulario.is_valid():
            formulario.save()
            messages.success(request, "Tus datos se actualizaron correctamente.")
            return redirect("usuarios:perfil")
        messages.error(request, "No se pudieron guardar los cambios. Revisa los datos.")
    else:
        formulario = PerfilForm(instance=request.user)

    direcciones = (
        request.user.direcciones.filter(activa=True)
        if request.user.es_cliente
        else Direccion.objects.none()
    )

    contexto = {"formulario": formulario, "direcciones": direcciones}
    return render(request, "usuarios/perfil.html", contexto)


@rol_requerido(Usuario.Rol.CLIENTE)
def direccion_nueva(request):
    """RF-03: agrega una dirección de envío al cliente conectado."""
    if request.method == "POST":
        formulario = DireccionForm(request.POST)
        if formulario.is_valid():
            direccion = formulario.save(commit=False)
            direccion.usuario = request.user
            direccion.save()
            messages.success(request, "Dirección agregada correctamente.")
            return redirect("usuarios:perfil")
        messages.error(request, "Revisa los datos de la dirección.")
    else:
        formulario = DireccionForm()

    contexto = {"formulario": formulario, "titulo": "Agregar dirección"}
    return render(request, "usuarios/direccion_form.html", contexto)


@rol_requerido(Usuario.Rol.CLIENTE)
def direccion_editar(request, pk):
    """RF-03: modifica una dirección propia (nunca la de otro usuario)."""
    direccion = get_object_or_404(Direccion, pk=pk, usuario=request.user, activa=True)

    if request.method == "POST":
        formulario = DireccionForm(request.POST, instance=direccion)
        if formulario.is_valid():
            formulario.save()
            messages.success(request, "Dirección actualizada correctamente.")
            return redirect("usuarios:perfil")
        messages.error(request, "Revisa los datos de la dirección.")
    else:
        formulario = DireccionForm(instance=direccion)

    contexto = {"formulario": formulario, "titulo": "Editar dirección"}
    return render(request, "usuarios/direccion_form.html", contexto)


@rol_requerido(Usuario.Rol.CLIENTE)
def direccion_eliminar(request, pk):
    """
    RF-03: elimina una dirección propia.

    Es un borrado logico (activa=False): la dirección deja de aparecer al
    elegir el envío, pero los pedidos anteriores conservan su domicilio.
    """
    direccion = get_object_or_404(Direccion, pk=pk, usuario=request.user, activa=True)

    if request.method == "POST":
        direccion.activa = False
        direccion.save(update_fields=["activa"])
        messages.success(request, "Dirección eliminada.")
        return redirect("usuarios:perfil")

    contexto = {"direccion": direccion}
    return render(request, "usuarios/direccion_eliminar.html", contexto)


# ------------------------------------------------------------------
# RF-04 Cuentas y roles (solo Administrador)
# ------------------------------------------------------------------

@rol_requerido(Usuario.Rol.ADMINISTRADOR)
def lista_usuarios(request):
    """
    P-14 Usuarios y roles.

    Muestra todas las cuentas del sistema con su rol y su estado, con
    buscador por nombre o correo y filtros por rol y por estado.
    """
    usuarios = Usuario.objects.all()

    busqueda = request.GET.get("q", "").strip()
    if busqueda:
        usuarios = usuarios.filter(
            Q(first_name__icontains=busqueda)
            | Q(last_name__icontains=busqueda)
            | Q(correo__icontains=busqueda)
        )

    rol = request.GET.get("rol", "").strip()
    if rol in Usuario.Rol.values:
        usuarios = usuarios.filter(rol=rol)

    estado = request.GET.get("estado", "").strip()
    if estado == "activos":
        usuarios = usuarios.filter(is_active=True)
    elif estado == "inactivos":
        usuarios = usuarios.filter(is_active=False)

    contexto = {
        "usuarios": usuarios,
        "roles": Usuario.Rol.choices,
        "busqueda": busqueda,
        "rol_elegido": rol,
        "estado": estado,
        "total": usuarios.count(),
    }
    return render(request, "usuarios/lista_usuarios.html", contexto)


@rol_requerido(Usuario.Rol.ADMINISTRADOR)
def usuario_nuevo(request):
    """
    RF-04: el Administrador crea cuentas de Empleado, Repartidor, Soporte,
    Veterinario y Administrador. Los clientes se registran ellos mismos.
    """
    if request.method == "POST":
        formulario = CuentaInternaForm(request.POST)
        if formulario.is_valid():
            usuario = formulario.save()
            messages.success(
                request,
                f"Cuenta de {usuario.get_rol_display()} creada para {usuario.nombre_completo}.",
            )
            return redirect("usuarios:lista_usuarios")
        messages.error(request, "Revisa los datos: no se pudo crear la cuenta.")
    else:
        formulario = CuentaInternaForm()

    contexto = {"formulario": formulario, "titulo": "Nueva cuenta de personal"}
    return render(request, "usuarios/usuario_form.html", contexto)


@rol_requerido(Usuario.Rol.ADMINISTRADOR)
def usuario_cambiar_estado(request, pk):
    """
    RF-04: activa o desactiva una cuenta.

    Una cuenta desactivada ya no puede iniciar sesión. El Administrador no
    puede desactivar su propia cuenta para no quedarse fuera del sistema.
    """
    usuario = get_object_or_404(Usuario, pk=pk)

    if usuario == request.user:
        messages.error(request, "No puedes desactivar tu propia cuenta.")
        return redirect("usuarios:lista_usuarios")

    if request.method == "POST":
        usuario.is_active = not usuario.is_active
        usuario.save(update_fields=["is_active"])
        if usuario.is_active:
            messages.success(request, f"La cuenta de {usuario.nombre_completo} está activa.")
        else:
            messages.warning(
                request, f"La cuenta de {usuario.nombre_completo} quedó desactivada."
            )
        return redirect("usuarios:lista_usuarios")

    contexto = {"usuario_objetivo": usuario}
    return render(request, "usuarios/usuario_estado.html", contexto)
