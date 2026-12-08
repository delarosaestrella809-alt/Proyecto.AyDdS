"""
Páginas de error personalizadas del proyecto.

RNF-03: si un usuario intenta abrir una función de otro rol debe ver una
página "Acceso denegado" (403) y no un error tecnico del servidor.
"""

from django.shortcuts import render


def acceso_denegado(request, exception=None):
    """Página 403 "Acceso denegado" (se usa como handler403)."""
    contexto = {"detalle": str(exception) if exception else ""}
    return render(request, "403.html", contexto, status=403)


def no_encontrado(request, exception=None):
    """Página 404 "Página no encontrada" (se usa como handler404)."""
    return render(request, "404.html", status=404)
