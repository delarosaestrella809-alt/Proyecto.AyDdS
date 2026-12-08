"""
Formularios del módulo de pedidos.

RF-10: al confirmar la compra el cliente elige dirección y método de pago,
y adjunta la receta médica cuando el carrito lleva medicamentos
controlados.
"""

from pathlib import Path

from django import forms
from django.conf import settings

from usuarios.forms import MixinEstiloBootstrap
from usuarios.models import Direccion

from .models import Pago

# Formatos aceptados para la receta médica (RF-10)
EXTENSIONES_RECETA = (".pdf", ".jpg", ".jpeg", ".png")


class ConfirmarCompraForm(MixinEstiloBootstrap, forms.Form):
    """
    P-06 Confirmar compra.

    Se construye con el cliente que compra y con el dato de si el carrito
    lleva algún medicamento que exija receta.
    """

    direccion = forms.ModelChoiceField(
        queryset=Direccion.objects.none(),
        label="Dirección de envío",
        empty_label=None,
        widget=forms.RadioSelect,
        error_messages={"required": "Elige la dirección a la que enviamos el pedido."},
    )
    metodo_pago = forms.ChoiceField(
        choices=Pago.Metodo.choices,
        label="Método de pago",
        widget=forms.RadioSelect,
        error_messages={"required": "Elige cómo quieres pagar."},
    )
    receta_adjunta = forms.FileField(
        label="Receta médica",
        required=False,
        help_text=(
            f"Formatos PDF, JPG o PNG, de máximo "
            f"{settings.TAMANO_MAXIMO_RECETA_MB} MB."
        ),
    )

    def __init__(self, *args, cliente=None, requiere_receta=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.requiere_receta = requiere_receta

        if cliente is not None:
            self.fields["direccion"].queryset = cliente.direcciones.filter(activa=True)

            # Vienen marcadas la primera dirección y el pago con tarjeta,
            # para que la compra se cierre en menos pasos (RNF-01).
            primera = self.fields["direccion"].queryset.first()
            if primera is not None:
                self.initial.setdefault("direccion", primera.pk)
            self.initial.setdefault("metodo_pago", Pago.Metodo.TARJETA)

        # El campo se declara opcional para que la validación la haga
        # clean_receta_adjunta() y el cliente lea un mensaje claro cuando
        # su pedido lleva medicamentos controlados (RF-10).
        self.aplicar_estilos()
        # Los grupos de opciones no llevan la clase form-control
        self.fields["direccion"].widget.attrs.pop("class", None)
        self.fields["direccion"].widget.attrs.pop("required", None)
        self.fields["metodo_pago"].widget.attrs.pop("class", None)
        self.fields["metodo_pago"].widget.attrs.pop("required", None)

    def clean_receta_adjunta(self):
        """Comprueba que la receta sea un PDF o una imagen de 5 MB o menos."""
        archivo = self.cleaned_data.get("receta_adjunta")

        if not archivo:
            if self.requiere_receta:
                raise forms.ValidationError(
                    "Tu pedido lleva medicamentos que necesitan receta médica: "
                    "adjunta la receta para continuar."
                )
            return archivo

        extension = Path(archivo.name).suffix.lower()
        if extension not in EXTENSIONES_RECETA:
            raise forms.ValidationError(
                "La receta debe ser un archivo PDF, JPG o PNG."
            )

        limite = settings.TAMANO_MAXIMO_RECETA_MB * 1024 * 1024
        if archivo.size > limite:
            raise forms.ValidationError(
                f"La receta pesa más de {settings.TAMANO_MAXIMO_RECETA_MB} MB. "
                "Sube un archivo más ligero."
            )

        return archivo


class AsignarRepartidorForm(MixinEstiloBootstrap, forms.Form):
    """
    RF-11: el Empleado elige al repartidor que llevará el pedido.

    Al asignarlo, el pedido pasa de «En preparación» a «En camino».
    """

    repartidor = forms.ModelChoiceField(
        queryset=None,
        label="Repartidor",
        empty_label="Elige un repartidor",
        error_messages={"required": "Elige al repartidor que hará la entrega."},
    )

    def __init__(self, *args, **kwargs):
        from usuarios.models import Usuario

        super().__init__(*args, **kwargs)
        self.fields["repartidor"].queryset = Usuario.objects.filter(
            rol=Usuario.Rol.REPARTIDOR, is_active=True
        )
        self.aplicar_estilos()
