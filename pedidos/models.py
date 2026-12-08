"""
Modelos del módulo de pedidos.

Cubre los requisitos RF-09 (carrito), RF-10 (pago y orden de compra),
RF-11 (gestión de pedidos), RF-12 (entregas) y RF-13 (seguimiento).

Entidades: Carrito, ItemCarrito, Pedido, DetallePedido, Pago e
HistorialEstado.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils import timezone

from catalogo.models import Producto
from usuarios.models import Direccion, Usuario


# ==================================================================
# RF-09 Carrito de compras
# ==================================================================

class Carrito(models.Model):
    """
    Carrito de un cliente (RF-09).

    Cada cliente tiene un solo carrito, guardado en la base de datos, así
    que sus artículos siguen ahí mientras no confirme la compra.
    """

    cliente = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        related_name="carrito",
        verbose_name="cliente",
    )

    class Meta:
        db_table = "carrito"
        verbose_name = "carrito"
        verbose_name_plural = "carritos"

    def __str__(self):
        return f"Carrito de {self.cliente.nombre_completo}"

    @property
    def total(self):
        """Suma de todos los subtotales del carrito."""
        return sum((item.subtotal for item in self.items.all()), Decimal("0.00"))

    @property
    def total_articulos(self):
        """Cuántas unidades hay en total (para el contador de la barra)."""
        return sum(item.cantidad for item in self.items.all())

    @property
    def requiere_receta(self):
        """True si algún artículo del carrito es un medicamento controlado."""
        return self.items.filter(producto__requiere_receta=True).exists()

    def vaciar(self):
        """Borra todos los artículos del carrito (tras confirmar la compra)."""
        self.items.all().delete()


class ItemCarrito(models.Model):
    """Un artículo con su cantidad dentro del carrito (RF-09)."""

    carrito = models.ForeignKey(
        Carrito,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="carrito",
    )
    producto = models.ForeignKey(
        Producto,
        on_delete=models.CASCADE,
        related_name="items_carrito",
        verbose_name="producto",
    )
    cantidad = models.PositiveIntegerField(
        "cantidad",
        default=1,
        validators=[MinValueValidator(1, "La cantidad mínima es 1.")],
    )

    class Meta:
        db_table = "item_carrito"
        verbose_name = "artículo del carrito"
        verbose_name_plural = "artículos del carrito"
        ordering = ["id"]
        constraints = [
            # Un mismo artículo no se repite: se suma a la cantidad
            models.UniqueConstraint(
                fields=["carrito", "producto"], name="item_unico_por_carrito"
            ),
        ]

    def __str__(self):
        return f"{self.cantidad} x {self.producto.nombre}"

    @property
    def subtotal(self):
        """Precio del artículo por la cantidad pedida."""
        return self.producto.precio * self.cantidad


# ==================================================================
# RF-10 a RF-13 Pedido
# ==================================================================

class Pedido(models.Model):
    """
    Orden de compra de un cliente (RF-10).

    El folio tiene el formato PED-AAAAMMDD-0001 y es único. El estado solo
    puede avanzar por las transiciones permitidas, que valida el método
    cambiar_estado().
    """

    class Estado(models.TextChoices):
        """Estados por los que pasa un pedido."""

        EN_PREPARACION = "EN_PREPARACION", "En preparación"
        EN_CAMINO = "EN_CAMINO", "En camino"
        ENTREGADO = "ENTREGADO", "Entregado"
        EN_DEVOLUCION = "EN_DEVOLUCION", "En devolución"
        DEVUELTO = "DEVUELTO", "Devuelto"
        CANCELADO = "CANCELADO", "Cancelado"

    # Transiciones permitidas: de cada estado, a cuáles se puede pasar
    TRANSICIONES = {
        Estado.EN_PREPARACION: {Estado.EN_CAMINO, Estado.CANCELADO},
        Estado.EN_CAMINO: {Estado.ENTREGADO},
        Estado.ENTREGADO: {Estado.EN_DEVOLUCION},
        Estado.EN_DEVOLUCION: {Estado.DEVUELTO},
        Estado.DEVUELTO: set(),
        Estado.CANCELADO: set(),
    }

    folio = models.CharField("folio", max_length=20, unique=True, db_index=True)
    cliente = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        related_name="pedidos",
        verbose_name="cliente",
    )
    direccion = models.ForeignKey(
        Direccion,
        on_delete=models.PROTECT,
        related_name="pedidos",
        verbose_name="dirección de envío",
    )
    repartidor = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="entregas",
        verbose_name="repartidor",
    )
    estado = models.CharField(
        "estado",
        max_length=20,
        choices=Estado.choices,
        default=Estado.EN_PREPARACION,
        db_index=True,
    )
    total = models.DecimalField("total", max_digits=10, decimal_places=2)
    receta_adjunta = models.FileField(
        "receta médica",
        upload_to="recetas/",
        blank=True,
        null=True,
        help_text="Obligatoria cuando el pedido lleva medicamentos controlados.",
    )
    fecha = models.DateTimeField("fecha", default=timezone.now, db_index=True)

    class Meta:
        db_table = "pedido"
        verbose_name = "pedido"
        verbose_name_plural = "pedidos"
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.folio} ({self.get_estado_display()})"

    # ----------------------------------------------------------
    # Folio
    # ----------------------------------------------------------

    @classmethod
    def generar_folio(cls):
        """
        Devuelve el siguiente folio del día: PED-AAAAMMDD-0001.

        Se llama dentro de la transacción que crea el pedido, para que dos
        compras seguidas no reciban el mismo número.
        """
        prefijo = f"PED-{timezone.localdate():%Y%m%d}-"
        ultimo = (
            cls.objects.filter(folio__startswith=prefijo)
            .order_by("-folio")
            .values_list("folio", flat=True)
            .first()
        )
        consecutivo = int(ultimo.split("-")[-1]) + 1 if ultimo else 1
        return f"{prefijo}{consecutivo:04d}"

    # ----------------------------------------------------------
    # Estados (RF-11, RF-12, RF-13 y RF-14)
    # ----------------------------------------------------------

    def transiciones_posibles(self):
        """Lista de estados a los que puede pasar este pedido ahora mismo."""
        return sorted(self.TRANSICIONES.get(self.estado, set()))

    def puede_pasar_a(self, nuevo_estado):
        """Indica si la transición al estado indicado está permitida."""
        return nuevo_estado in self.TRANSICIONES.get(self.estado, set())

    @transaction.atomic
    def cambiar_estado(self, nuevo_estado, usuario):
        """
        Cambia el estado del pedido y lo registra en el historial.

        Valida que la transición exista en TRANSICIONES; si no, lanza
        ValidationError y no cambia nada. Al cancelar repone el stock de
        todos los artículos del pedido.
        """
        if not self.puede_pasar_a(nuevo_estado):
            raise ValidationError(
                f"No se puede pasar de «{self.get_estado_display()}» a "
                f"«{self.Estado(nuevo_estado).label}»."
            )

        if nuevo_estado == self.Estado.CANCELADO:
            self._reponer_stock()

        self.estado = nuevo_estado
        self.save(update_fields=["estado"])

        HistorialEstado.objects.create(
            pedido=self, usuario=usuario, estado=nuevo_estado
        )
        return self

    def _reponer_stock(self):
        """Devuelve al inventario las unidades de un pedido cancelado."""
        for detalle in self.detalles.select_related("producto"):
            Producto.objects.filter(pk=detalle.producto_id).update(
                stock=models.F("stock") + detalle.cantidad
            )

    # ----------------------------------------------------------
    # Propiedades de apoyo
    # ----------------------------------------------------------

    @property
    def total_articulos(self):
        """Unidades que lleva el pedido en total."""
        return sum(detalle.cantidad for detalle in self.detalles.all())

    @property
    def se_puede_cancelar(self):
        """El cliente solo cancela mientras el pedido está en preparación."""
        return self.estado == self.Estado.EN_PREPARACION

    @property
    def esta_entregado(self):
        return self.estado == self.Estado.ENTREGADO


class DetallePedido(models.Model):
    """
    Renglón de un pedido (RF-10).

    Guarda el precio_unitario que tenía el artículo en el momento de la
    compra, para que un cambio de precio posterior no altere los pedidos
    que ya se hicieron.
    """

    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.CASCADE,
        related_name="detalles",
        verbose_name="pedido",
    )
    producto = models.ForeignKey(
        Producto,
        on_delete=models.PROTECT,  # Un artículo vendido nunca se borra
        related_name="detalles_pedido",
        verbose_name="producto",
    )
    cantidad = models.PositiveIntegerField("cantidad")
    precio_unitario = models.DecimalField(
        "precio unitario", max_digits=10, decimal_places=2
    )

    class Meta:
        db_table = "detalle_pedido"
        verbose_name = "detalle del pedido"
        verbose_name_plural = "detalles del pedido"
        ordering = ["id"]

    def __str__(self):
        return f"{self.cantidad} x {self.producto.nombre} ({self.pedido.folio})"

    @property
    def subtotal(self):
        """Cantidad por el precio que tenía el artículo al comprarlo."""
        return self.precio_unitario * self.cantidad


class Pago(models.Model):
    """
    Pago de un pedido (RF-10).

    El cobro es simulado: no hay pasarela real. Con tarjeta o transferencia
    el pago queda como PAGADO; contra entrega queda PENDIENTE hasta que el
    repartidor entrega.
    """

    class Metodo(models.TextChoices):
        TARJETA = "TARJETA", "Tarjeta"
        TRANSFERENCIA = "TRANSFERENCIA", "Transferencia"
        CONTRA_ENTREGA = "CONTRA_ENTREGA", "Pago contra entrega"

    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        PAGADO = "PAGADO", "Pagado"
        REEMBOLSADO = "REEMBOLSADO", "Reembolsado"

    pedido = models.OneToOneField(
        Pedido,
        on_delete=models.CASCADE,
        related_name="pago",
        verbose_name="pedido",
    )
    metodo = models.CharField("método de pago", max_length=20, choices=Metodo.choices)
    monto = models.DecimalField("monto", max_digits=10, decimal_places=2)
    estado = models.CharField(
        "estado del pago",
        max_length=15,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
    )
    fecha = models.DateTimeField("fecha", default=timezone.now)

    class Meta:
        db_table = "pago"
        verbose_name = "pago"
        verbose_name_plural = "pagos"
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.get_metodo_display()} de {self.pedido.folio}"


class HistorialEstado(models.Model):
    """
    Registro de cada cambio de estado de un pedido (RF-11 y RF-13).

    Guarda quién hizo el cambio y a qué hora, para que el cliente pueda
    seguir su pedido y el equipo sepa quién movió cada cosa.
    """

    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.CASCADE,
        related_name="historial",
        verbose_name="pedido",
    )
    usuario = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        related_name="cambios_de_estado",
        verbose_name="lo cambió",
    )
    estado = models.CharField("estado", max_length=20, choices=Pedido.Estado.choices)
    fecha_hora = models.DateTimeField("fecha y hora", default=timezone.now)

    class Meta:
        db_table = "historial_estado"
        verbose_name = "cambio de estado"
        verbose_name_plural = "historial de estados"
        ordering = ["fecha_hora", "id"]

    def __str__(self):
        return f"{self.pedido.folio}: {self.get_estado_display()}"
