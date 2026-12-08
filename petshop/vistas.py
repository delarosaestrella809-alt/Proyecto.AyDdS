"""
Páginas informativas del sitio.

No pertenecen a ninguno de los seis módulos del sistema (son páginas
institucionales de la tienda, no funciones del negocio), por eso viven en
la configuración del proyecto y no dentro de una app.

Son públicas: cualquier visitante las abre sin iniciar sesión.
"""

from django.shortcuts import render


def sobre_petshop(request):
    """
    Página «Sobre PetShop» con la misión y la visión de la tienda.

    Se llega a ella desde el enlace del pie de página, sin necesidad de
    tener cuenta ni sesión iniciada.
    """
    return render(request, "sobre.html")
