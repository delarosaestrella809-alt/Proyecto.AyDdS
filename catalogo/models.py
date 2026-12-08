"""
Modelos del módulo de catálogo.

Cubre los requisitos RF-05 (alta, modificación y baja de artículos),
RF-06 (categorización), RF-07 (stock en tiempo real) y RF-08 (búsqueda y
filtros del catálogo).

Entidades: Categoría y Producto.
"""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models


class Categoria(models.Model):
    """
    Categoría de los artículos de la tienda (RF-06).

    Las cinco categorías del sistema son: Alimentos, Accesorios, Juguetes,
    Medicamentos e Higiene.
    """

    nombre = models.CharField("nombre", max_length=50, unique=True)

    class Meta:
        db_table = "categoria"
        verbose_name = "categoría"
        verbose_name_plural = "categorías"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

    @property
    def total_productos_activos(self):
        """Cuántos artículos a la venta tiene la categoría."""
        return self.productos.filter(activo=True).count()


class Producto(models.Model):
    """
    Artículo que se vende en la tienda (RF-05).

    Los productos que ya tienen ventas no se borran: "dar de baja" pone
    activo=False y el artículo deja de mostrarse a los clientes, pero sigue
    en los pedidos anteriores.
    """

    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.PROTECT,  # Una categoría con artículos no se borra
        related_name="productos",
        verbose_name="categoría",
    )
    nombre = models.CharField("nombre", max_length=150, db_index=True)
    descripcion = models.TextField("descripción", max_length=1000)
    precio = models.DecimalField(
        "precio",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"), "El precio debe ser mayor que cero.")],
    )
    imagen = models.ImageField(
        "imagen",
        upload_to="productos/",
        blank=True,
        null=True,
        help_text="Opcional. Si no se sube ninguna, se muestra un icono.",
    )
    stock = models.PositiveIntegerField(
        "stock",
        default=0,
        help_text="Unidades disponibles. Nunca puede quedar en negativo.",
    )
    stock_minimo = models.PositiveIntegerField(
        "stock mínimo",
        default=5,
        help_text="Cuando el stock llega a este número aparece una alerta.",
    )
    requiere_receta = models.BooleanField(
        "requiere receta médica",
        default=False,
        help_text="Marca esta casilla en los medicamentos controlados.",
    )
    activo = models.BooleanField(
        "activo",
        default=True,
        db_index=True,
        help_text="Si se desmarca, el artículo deja de mostrarse en la tienda.",
    )

    class Meta:
        db_table = "producto"
        verbose_name = "producto"
        verbose_name_plural = "productos"
        ordering = ["nombre"]
        indexes = [
            # Acelera el catálogo, que siempre filtra por categoría y activo (RNF-04)
            models.Index(fields=["categoria", "activo"], name="idx_producto_cat_activo"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(precio__gt=0),
                name="producto_precio_positivo",
            ),
        ]

    def __str__(self):
        return self.nombre

    # ----------------------------------------------------------
    # Reglas de stock (RF-07)
    # ----------------------------------------------------------

    @property
    def agotado(self):
        """True cuando ya no hay unidades disponibles."""
        return self.stock == 0

    @property
    def stock_bajo(self):
        """True cuando el stock llegó al mínimo y hay que resurtir."""
        return self.stock <= self.stock_minimo

    @property
    def disponible(self):
        """True si el cliente puede comprarlo: está activo y hay unidades."""
        return self.activo and self.stock > 0

    def hay_stock(self, cantidad):
        """Indica si alcanzan las unidades para la cantidad pedida."""
        return cantidad > 0 and self.stock >= cantidad
