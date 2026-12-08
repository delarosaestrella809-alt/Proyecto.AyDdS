"""
Modelos del módulo de soporte.

Cubre el requisito RF-14 (tickets de ayuda, respuestas y devoluciones).

Entidades: Ticket y RespuestaTicket.
"""

from django.db import models
from django.utils import timezone

from pedidos.models import Pedido
from usuarios.models import Usuario


class Ticket(models.Model):
    """
    Solicitud de ayuda que levanta un cliente (RF-14).

    Puede ir ligada a uno de sus pedidos, por ejemplo cuando pide una
    devolución. Soporte lo atiende, lo responde y lo cierra.
    """

    class Tipo(models.TextChoices):
        DUDA = "DUDA", "Duda"
        DEVOLUCION = "DEVOLUCION", "Devolución"
        OTRO = "OTRO", "Otro"

    class Estado(models.TextChoices):
        ABIERTO = "ABIERTO", "Abierto"
        EN_ATENCION = "EN_ATENCION", "En atención"
        CERRADO = "CERRADO", "Cerrado"

    cliente = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        related_name="tickets",
        verbose_name="cliente",
    )
    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tickets",
        verbose_name="pedido relacionado",
        help_text="Opcional: solo si tu solicitud es sobre un pedido.",
    )
    tipo = models.CharField(
        "tipo de solicitud",
        max_length=15,
        choices=Tipo.choices,
        default=Tipo.DUDA,
        db_index=True,
    )
    asunto = models.CharField("asunto", max_length=150)
    descripcion = models.TextField("descripción", max_length=1000)
    estado = models.CharField(
        "estado",
        max_length=15,
        choices=Estado.choices,
        default=Estado.ABIERTO,
        db_index=True,
    )
    fecha = models.DateTimeField("fecha", default=timezone.now, db_index=True)

    class Meta:
        db_table = "ticket"
        verbose_name = "ticket"
        verbose_name_plural = "tickets"
        ordering = ["-fecha"]

    def __str__(self):
        return f"#{self.pk} {self.asunto} ({self.get_estado_display()})"

    # ----------------------------------------------------------
    # Reglas del ticket
    # ----------------------------------------------------------

    @property
    def esta_cerrado(self):
        """True si el ticket ya se cerró y no admite más respuestas."""
        return self.estado == self.Estado.CERRADO

    @property
    def es_devolucion(self):
        """True si el cliente está pidiendo devolver un pedido."""
        return self.tipo == self.Tipo.DEVOLUCION

    @property
    def puede_aprobar_devolucion(self):
        """
        True cuando Soporte puede autorizar la devolución.

        Hacen falta tres cosas: que el ticket sea de tipo devolución, que
        traiga un pedido ligado y que ese pedido esté entregado, porque la
        única transición permitida es Entregado -> En devolución.
        """
        return (
            self.es_devolucion
            and self.pedido is not None
            and self.pedido.estado == Pedido.Estado.ENTREGADO
        )

    @property
    def total_respuestas(self):
        """Cuántos mensajes lleva la conversación."""
        return self.respuestas.count()


class RespuestaTicket(models.Model):
    """
    Cada mensaje de la conversación de un ticket (RF-14).

    El autor puede ser el cliente que preguntó o la persona de Soporte que
    lo atiende; por eso se guarda quién escribió cada mensaje.
    """

    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="respuestas",
        verbose_name="ticket",
    )
    autor = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        related_name="respuestas_ticket",
        verbose_name="autor",
    )
    mensaje = models.TextField("mensaje", max_length=1000)
    fecha = models.DateTimeField("fecha", default=timezone.now)

    class Meta:
        db_table = "respuesta_ticket"
        verbose_name = "respuesta del ticket"
        verbose_name_plural = "respuestas del ticket"
        ordering = ["fecha", "id"]

    def __str__(self):
        return f"Respuesta de {self.autor.nombre_completo} en el ticket #{self.ticket_id}"

    @property
    def es_de_soporte(self):
        """True si el mensaje lo escribió el personal, no el cliente."""
        return self.autor.rol != Usuario.Rol.CLIENTE
