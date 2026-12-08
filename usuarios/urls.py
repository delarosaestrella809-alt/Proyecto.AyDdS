"""Rutas del módulo de usuarios (RF-01 a RF-04)."""

from django.urls import path

from . import views

app_name = "usuarios"

urlpatterns = [
    # RF-01 / RF-02: registro, inicio y cierre de sesión (P-01)
    path("cuenta/registro/", views.registro, name="registro"),
    path("cuenta/entrar/", views.InicioSesionView.as_view(), name="login"),
    path("cuenta/salir/", views.CierreSesionView.as_view(), name="logout"),
    # Reenvío a la pantalla principal de cada rol
    path("cuenta/inicio/", views.inicio, name="inicio"),
    # RF-03: perfil y direcciones (P-02)
    path("mi-cuenta/", views.perfil, name="perfil"),
    path("mi-cuenta/direcciones/nueva/", views.direccion_nueva, name="direccion_nueva"),
    path(
        "mi-cuenta/direcciones/<int:pk>/editar/",
        views.direccion_editar,
        name="direccion_editar",
    ),
    path(
        "mi-cuenta/direcciones/<int:pk>/eliminar/",
        views.direccion_eliminar,
        name="direccion_eliminar",
    ),
    # RF-04: usuarios y roles (P-14), solo Administrador
    path("panel/usuarios/", views.lista_usuarios, name="lista_usuarios"),
    path("panel/usuarios/nuevo/", views.usuario_nuevo, name="usuario_nuevo"),
    path(
        "panel/usuarios/<int:pk>/estado/",
        views.usuario_cambiar_estado,
        name="usuario_cambiar_estado",
    ),
]
