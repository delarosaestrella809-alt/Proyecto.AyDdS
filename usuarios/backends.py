"""
Backend de autenticación por correo electrónico (RF-02).

Django autentica por 'username' de manera predeterminada. Como en PetShop la
identidad del usuario es su correo, este backend busca la cuenta por correo
sin distinguir mayusculas y verifica la contraseña contra su hash.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class CorreoBackend(ModelBackend):
    """Autentica al usuario con su correo electrónico y su contraseña."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        """
        Devuelve el usuario si el correo existe, la contraseña es correcta y
        la cuenta está activa; en cualquier otro caso devuelve None.
        """
        Usuario = get_user_model()
        # El correo puede llegar como 'correo' (formularios propios) o como
        # 'username' (vistas y comandos estandar de Django).
        correo = kwargs.get("correo") or username

        if correo is None or password is None:
            return None

        try:
            usuario = Usuario.objects.get(correo__iexact=correo.strip())
        except Usuario.DoesNotExist:
            # Se calcula un hash de todas formas para que el tiempo de
            # respuesta no revele si el correo existe o no.
            Usuario().set_password(password)
            return None

        if usuario.check_password(password) and self.user_can_authenticate(usuario):
            return usuario
        return None
