"""
Formularios del módulo de veterinaria (RF-16).

El cliente registra sus mascotas y agenda citas; el veterinario escribe el
diagnóstico; el administrador gestiona los servicios.
"""

from django import forms
from django.utils import timezone

from usuarios.forms import MixinEstiloBootstrap

from .models import Cita, Mascota, ServicioVeterinario


class MascotaForm(MixinEstiloBootstrap, forms.ModelForm):
    """RF-16: alta y edición de las mascotas del cliente."""

    class Meta:
        model = Mascota
        fields = ("nombre", "especie", "raza", "fecha_nacimiento", "peso")
        labels = {
            "nombre": "Nombre de tu mascota",
            "especie": "Especie",
            "raza": "Raza (opcional)",
            "fecha_nacimiento": "Fecha de nacimiento (opcional)",
            "peso": "Peso en kilos (opcional)",
        }
        widgets = {
            "fecha_nacimiento": forms.DateInput(
                attrs={"type": "date"}, format="%Y-%m-%d"
            ),
            "peso": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
            "raza": forms.TextInput(attrs={"placeholder": "Por ejemplo: Labrador"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["raza"].required = False
        self.fields["fecha_nacimiento"].required = False
        self.fields["peso"].required = False
        self.aplicar_estilos()

    def clean_fecha_nacimiento(self):
        """La fecha de nacimiento no puede estar en el futuro."""
        fecha = self.cleaned_data.get("fecha_nacimiento")
        if fecha and fecha > timezone.localdate():
            raise forms.ValidationError(
                "La fecha de nacimiento no puede ser posterior a hoy."
            )
        return fecha


class BuscarHorarioForm(MixinEstiloBootstrap, forms.Form):
    """
    Primer paso de la cita: para qué mascota, qué servicio y qué día.

    Con estos datos se dibuja la cuadrícula de horarios disponibles.
    """

    mascota = forms.ModelChoiceField(
        queryset=Mascota.objects.none(),
        label="Mascota",
        empty_label="Elige una mascota",
        error_messages={"required": "Elige para cuál de tus mascotas es la cita."},
    )
    servicio = forms.ModelChoiceField(
        queryset=ServicioVeterinario.objects.none(),
        label="Servicio",
        empty_label="Elige un servicio",
        error_messages={"required": "Elige el servicio que necesitas."},
    )
    fecha = forms.DateField(
        label="Día de la cita",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"required": "Elige el día de la cita."},
    )

    def __init__(self, *args, cliente=None, **kwargs):
        super().__init__(*args, **kwargs)

        if cliente is not None:
            self.fields["mascota"].queryset = cliente.mascotas.filter(activa=True)
        self.fields["servicio"].queryset = ServicioVeterinario.objects.filter(
            activo=True
        )
        self.aplicar_estilos()

    def clean_fecha(self):
        """No se agendan citas en días que ya pasaron."""
        fecha = self.cleaned_data["fecha"]
        if fecha < timezone.localdate():
            raise forms.ValidationError("Esa fecha ya pasó. Elige un día de hoy en adelante.")
        return fecha


class ConfirmarCitaForm(BuscarHorarioForm):
    """
    Segundo paso: el horario elegido de la cuadrícula y el motivo.

    Hereda los tres campos del paso anterior, que viajan ocultos para no
    perderlos entre una pantalla y otra.
    """

    hora = forms.TimeField(
        error_messages={"required": "Elige uno de los horarios disponibles."}
    )
    motivo = forms.CharField(
        label="Motivo de la consulta",
        max_length=500,
        widget=forms.Textarea(
            attrs={"rows": 3, "placeholder": "Cuéntanos qué le pasa a tu mascota"}
        ),
        error_messages={"required": "Escribe el motivo de la consulta."},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Los tres primeros campos se mandan ocultos desde la cuadrícula
        for nombre in ("mascota", "servicio", "fecha"):
            self.fields[nombre].widget = forms.HiddenInput()
        self.fields["hora"].widget = forms.HiddenInput()


class DiagnosticoForm(MixinEstiloBootstrap, forms.Form):
    """RF-16: el veterinario registra lo que encontró en la consulta."""

    diagnostico = forms.CharField(
        label="Diagnóstico",
        max_length=1000,
        widget=forms.Textarea(
            attrs={"rows": 3, "placeholder": "Hallazgos, tratamiento e indicaciones"}
        ),
        error_messages={"required": "Escribe el diagnóstico antes de guardar."},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.aplicar_estilos()


class ServicioForm(MixinEstiloBootstrap, forms.ModelForm):
    """RF-16: el Administrador da de alta y edita los servicios."""

    class Meta:
        model = ServicioVeterinario
        fields = ("nombre", "descripcion", "duracion_min", "precio", "activo")
        labels = {
            "nombre": "Nombre del servicio",
            "descripcion": "Descripción",
            "duracion_min": "Duración en minutos",
            "precio": "Precio (pesos)",
            "activo": "Se ofrece a los clientes",
        }
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 3}),
            "precio": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
            "duracion_min": forms.NumberInput(attrs={"min": "15", "step": "15"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.aplicar_estilos()

    def clean_nombre(self):
        """No se repiten los nombres de servicio."""
        nombre = self.cleaned_data["nombre"].strip()
        repetido = (
            ServicioVeterinario.objects.filter(nombre__iexact=nombre)
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if repetido:
            raise forms.ValidationError("Ya existe otro servicio con este nombre.")
        return nombre
