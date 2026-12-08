"""
Formularios del módulo de soporte (RF-14).

El cliente levanta su ticket y, tanto él como Soporte, escriben mensajes
en la conversación.
"""

from django import forms

from pedidos.models import Pedido
from usuarios.forms import MixinEstiloBootstrap

from .models import RespuestaTicket, Ticket


class TicketForm(MixinEstiloBootstrap, forms.ModelForm):
    """
    P-09: el cliente crea una solicitud de ayuda.

    La lista de pedidos solo muestra los suyos, para que nadie pueda abrir
    un ticket sobre el pedido de otra persona.
    """

    class Meta:
        model = Ticket
        fields = ("tipo", "pedido", "asunto", "descripcion")
        labels = {
            "tipo": "¿Qué necesitas?",
            "pedido": "Pedido relacionado (opcional)",
            "asunto": "Asunto",
            "descripcion": "Cuéntanos con detalle",
        }
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 4}),
            "asunto": forms.TextInput(
                attrs={"placeholder": "Resume tu solicitud en una línea"}
            ),
        }

    def __init__(self, *args, cliente=None, **kwargs):
        super().__init__(*args, **kwargs)

        if cliente is not None:
            self.fields["pedido"].queryset = Pedido.objects.filter(
                cliente=cliente
            ).order_by("-fecha")
        else:
            self.fields["pedido"].queryset = Pedido.objects.none()

        self.fields["pedido"].required = False
        self.fields["pedido"].empty_label = "No es sobre un pedido"
        self.aplicar_estilos()

    def clean(self):
        """Una devolución siempre tiene que decir de qué pedido se trata."""
        datos = super().clean()
        if datos.get("tipo") == Ticket.Tipo.DEVOLUCION and not datos.get("pedido"):
            self.add_error(
                "pedido",
                "Para pedir una devolución tienes que elegir el pedido que quieres devolver.",
            )
        return datos


class RespuestaForm(MixinEstiloBootstrap, forms.ModelForm):
    """Mensaje nuevo dentro de la conversación de un ticket (RF-14)."""

    class Meta:
        model = RespuestaTicket
        fields = ("mensaje",)
        labels = {"mensaje": "Mensaje"}
        widgets = {
            "mensaje": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Escribe tu respuesta"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.aplicar_estilos()
