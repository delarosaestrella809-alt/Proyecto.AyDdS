"""
Rutas principales del proyecto PetShop.

Cada módulo (app) aporta sus propias rutas; aquí solo se incluyen. Las
pantallas de la tienda viven en la raiz (/) y las del panel interno bajo
/panel/, tal como se definio en la sección 7 del diseño.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from . import vistas

urlpatterns = [
    # Admin de Django: apoyo para el equipo, no sustituye a las pantallas
    path("admin/", admin.site.urls),
    # Página informativa pública, abierta a cualquier visitante
    path("sobre/", vistas.sobre_petshop, name="sobre"),
    # Módulos del sistema
    path("", include("usuarios.urls")),
    path("", include("pedidos.urls")),
    path("", include("soporte.urls")),
    path("", include("reportes.urls")),
    path("", include("veterinaria.urls")),
    # El catálogo va al final porque ocupa la raiz del sitio ("")
    path("", include("catalogo.urls")),
]

# Páginas de error personalizadas (RNF-03)
handler403 = "petshop.vistas_error.acceso_denegado"
handler404 = "petshop.vistas_error.no_encontrado"

# En desarrollo, Django sirve las imagenes y recetas subidas a media/
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
