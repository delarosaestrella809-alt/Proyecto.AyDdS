"""
Filtro de plantilla para mostrar cantidades en pesos mexicanos.

Se escribe así en cualquier plantilla del proyecto:

    {% load formato_moneda %}
    {{ producto.precio|pesos }}      ->  $1,150.00

Hace falta porque el formato regional de Django para español usa la coma
como separador decimal ($1.150,00), y en México se escribe al revés:
punto para los decimales y coma para los miles.
"""

from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def pesos(valor):
    """Devuelve la cantidad con el formato $1,150.00."""
    if valor is None or valor == "":
        return "$0.00"
    try:
        cantidad = Decimal(valor)
    except (InvalidOperation, TypeError, ValueError):
        return valor
    return f"${cantidad:,.2f}"
