"""
Formularios del módulo de usuarios.

RF-01 Registro de clientes, RF-02 Inicio de sesión, RF-03 Perfil y
direcciones, RF-04 Cuentas y roles.
"""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, BaseUserCreationForm

from .models import Direccion, Usuario


class MixinEstiloBootstrap:
    """
    Agrega las clases de Bootstrap 5 a todos los campos del formulario.

    Evita repetir widget=forms.TextInput(attrs={'class': 'form-control'})
    en cada campo de cada formulario del proyecto.
    """

    def aplicar_estilos(self):
        for nombre, campo in self.fields.items():
            widget = campo.widget
            if isinstance(widget, (forms.CheckboxInput,)):
                widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                widget.attrs.setdefault("class", "form-select")
            else:
                widget.attrs.setdefault("class", "form-control")
            # El asterisco de obligatorio lo dibuja la plantilla
            if campo.required:
                widget.attrs.setdefault("required", "required")


class RegistroClienteForm(MixinEstiloBootstrap, BaseUserCreationForm):
    """
    RF-01: registro público de clientes.

    Pide nombre, correo, teléfono y contraseña (dos veces). El rol siempre
    queda como CLIENTE: nadie puede autoasignarse un rol interno.
    """

    class Meta:
        model = Usuario
        fields = ("first_name", "last_name", "correo", "telefono")
        labels = {
            "first_name": "Nombre",
            "last_name": "Apellidos",
            "correo": "Correo electrónico",
            "telefono": "Teléfono (10 dígitos)",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Los tres datos de identidad son obligatorios en el registro
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self.fields["password1"].label = "Contraseña"
        self.fields["password2"].label = "Confirmar contraseña"
        self.fields["password1"].help_text = "Mínimo 8 caracteres; no puede ser solo números."
        self.aplicar_estilos()

    def clean_correo(self):
        """Normaliza el correo y verifica que no exista otra cuenta con el."""
        correo = self.cleaned_data["correo"].strip().lower()
        if Usuario.objects.filter(correo__iexact=correo).exists():
            raise forms.ValidationError("Ya existe una cuenta registrada con este correo.")
        return correo

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.rol = Usuario.Rol.CLIENTE
        if commit:
            usuario.save()
        return usuario


class InicioSesionForm(MixinEstiloBootstrap, AuthenticationForm):
    """
    RF-02: inicio de sesión con correo y contraseña.

    Hereda de AuthenticationForm para reutilizar su manejo de errores y la
    verificacion de cuentas desactivadas, pero el campo de identidad es el
    correo electrónico.
    """

    username = forms.EmailField(
        label="Correo electrónico",
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}),
    )

    error_messages = {
        "invalid_login": "El correo o la contraseña son incorrectos.",
        "inactive": "Esta cuenta está desactivada. Contacta al administrador.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password"].label = "Contraseña"
        self.aplicar_estilos()


class PerfilForm(MixinEstiloBootstrap, forms.ModelForm):
    """RF-03: edición de los datos personales del usuario conectado."""

    class Meta:
        model = Usuario
        fields = ("first_name", "last_name", "correo", "telefono")
        labels = {
            "first_name": "Nombre",
            "last_name": "Apellidos",
            "correo": "Correo electrónico",
            "telefono": "Teléfono",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self.aplicar_estilos()

    def clean_correo(self):
        """El correo nuevo no puede estar ocupado por otra cuenta."""
        correo = self.cleaned_data["correo"].strip().lower()
        ocupado = (
            Usuario.objects.filter(correo__iexact=correo)
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if ocupado:
            raise forms.ValidationError("Ya existe otra cuenta registrada con este correo.")
        return correo


class DireccionForm(MixinEstiloBootstrap, forms.ModelForm):
    """RF-03: alta y modificación de direcciones de envío."""

    class Meta:
        model = Direccion
        fields = ("calle_numero", "colonia", "ciudad", "codigo_postal", "referencias")
        labels = {
            "calle_numero": "Calle y número",
            "colonia": "Colonia",
            "ciudad": "Ciudad",
            "codigo_postal": "Código postal",
            "referencias": "Referencias (opcional)",
        }
        widgets = {
            "referencias": forms.TextInput(
                attrs={"placeholder": "Entre que calles, color de la casa, etc."}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["referencias"].required = False
        self.aplicar_estilos()


class CuentaInternaForm(MixinEstiloBootstrap, BaseUserCreationForm):
    """
    RF-04: el Administrador crea cuentas de Empleado, Repartidor, Soporte
    y Veterinario. El rol CLIENTE no aparece porque los clientes se
    registran ellos mismos (RF-01).
    """

    ROLES_INTERNOS = [
        (Usuario.Rol.EMPLEADO, "Empleado"),
        (Usuario.Rol.REPARTIDOR, "Repartidor"),
        (Usuario.Rol.SOPORTE, "Soporte"),
        (Usuario.Rol.VETERINARIO, "Veterinario"),
        (Usuario.Rol.ADMINISTRADOR, "Administrador"),
    ]

    rol = forms.ChoiceField(choices=ROLES_INTERNOS, label="Rol")

    class Meta:
        model = Usuario
        fields = ("first_name", "last_name", "correo", "telefono", "rol")
        labels = {
            "first_name": "Nombre",
            "last_name": "Apellidos",
            "correo": "Correo electrónico",
            "telefono": "Teléfono",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self.fields["password1"].label = "Contraseña"
        self.fields["password2"].label = "Confirmar contraseña"
        self.aplicar_estilos()

    def clean_correo(self):
        correo = self.cleaned_data["correo"].strip().lower()
        if Usuario.objects.filter(correo__iexact=correo).exists():
            raise forms.ValidationError("Ya existe una cuenta registrada con este correo.")
        return correo
