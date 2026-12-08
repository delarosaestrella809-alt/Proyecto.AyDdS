"""
Modelos del módulo de usuarios.

Cubre los requisitos RF-01 (registro de clientes), RF-02 (inicio y cierre de
sesión), RF-03 (perfil y direcciones) y RF-04 (cuentas y roles).

Entidades: Usuario y Dirección.
"""

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models


class UsuarioManager(BaseUserManager):
    """
    Administrador del modelo Usuario.

    Se necesita uno propio porque el usuario se identifica con su correo
    electrónico y no con el campo 'username' que trae Django por omision.
    """

    use_in_migrations = True

    def _crear_usuario(self, correo, password, **campos_extra):
        """Crea y guarda un usuario con la contraseña cifrada (hash)."""
        if not correo:
            raise ValueError("El correo electrónico es obligatorio.")
        correo = self.normalize_email(correo)
        usuario = self.model(correo=correo, **campos_extra)
        # set_password aplica el hash de Django: la contraseña nunca se
        # guarda en texto plano (RNF-03 Seguridad).
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_user(self, correo, password=None, **campos_extra):
        """Crea un usuario normal (por omision, con rol CLIENTE)."""
        campos_extra.setdefault("is_staff", False)
        campos_extra.setdefault("is_superuser", False)
        return self._crear_usuario(correo, password, **campos_extra)

    def create_superuser(self, correo, password=None, **campos_extra):
        """Crea un superusuario para el admin de Django (rol ADMINISTRADOR)."""
        campos_extra.setdefault("is_staff", True)
        campos_extra.setdefault("is_superuser", True)
        campos_extra.setdefault("rol", Usuario.Rol.ADMINISTRADOR)

        if campos_extra.get("is_staff") is not True:
            raise ValueError("El superusuario debe tener is_staff=True.")
        if campos_extra.get("is_superuser") is not True:
            raise ValueError("El superusuario debe tener is_superuser=True.")

        return self._crear_usuario(correo, password, **campos_extra)


class Usuario(AbstractUser):
    """
    Usuario del sistema. Modelo personalizado (AUTH_USER_MODEL).

    El inicio de sesión se hace con el correo electrónico, que es único.
    El campo 'rol' determina que opciones del menú y que pantallas puede
    usar la persona (RF-04 y matriz de acceso por rol).
    """

    class Rol(models.TextChoices):
        """Los seis actores del sistema."""

        CLIENTE = "CLIENTE", "Cliente"
        ADMINISTRADOR = "ADMINISTRADOR", "Administrador"
        EMPLEADO = "EMPLEADO", "Empleado"
        REPARTIDOR = "REPARTIDOR", "Repartidor"
        SOPORTE = "SOPORTE", "Soporte"
        VETERINARIO = "VETERINARIO", "Veterinario"

    # Se desactivan los campos de AbstractUser que no se usan: la identidad
    # es el correo y el nombre se guarda en first_name / last_name.
    username = None
    email = None

    correo = models.EmailField(
        "correo electrónico",
        unique=True,
        db_index=True,  # Indice para acelerar el login (RNF-04)
        error_messages={"unique": "Ya existe una cuenta registrada con este correo."},
    )
    telefono = models.CharField(
        "teléfono",
        max_length=15,
        validators=[
            RegexValidator(
                regex=r"^\d{10,15}$",
                message="El teléfono debe tener entre 10 y 15 dígitos, sin espacios.",
            )
        ],
    )
    rol = models.CharField(
        "rol",
        max_length=20,
        choices=Rol.choices,
        default=Rol.CLIENTE,
        db_index=True,
    )

    # El correo sustituye al nombre de usuario al autenticarse
    USERNAME_FIELD = "correo"
    REQUIRED_FIELDS = ["first_name", "last_name", "telefono"]

    objects = UsuarioManager()

    class Meta:
        db_table = "usuario"
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        ordering = ["first_name", "last_name"]

    def __str__(self):
        return f"{self.nombre_completo} ({self.get_rol_display()})"

    # ----------------------------------------------------------
    # Propiedades de apoyo
    # ----------------------------------------------------------

    @property
    def nombre_completo(self):
        """Nombre y apellido juntos; si no hay nombre, devuelve el correo."""
        nombre = f"{self.first_name} {self.last_name}".strip()
        return nombre or self.correo

    @property
    def es_cliente(self):
        return self.rol == self.Rol.CLIENTE

    @property
    def es_administrador(self):
        return self.rol == self.Rol.ADMINISTRADOR

    @property
    def es_empleado(self):
        return self.rol == self.Rol.EMPLEADO

    @property
    def es_repartidor(self):
        return self.rol == self.Rol.REPARTIDOR

    @property
    def es_soporte(self):
        return self.rol == self.Rol.SOPORTE

    @property
    def es_veterinario(self):
        return self.rol == self.Rol.VETERINARIO

    @property
    def es_personal_interno(self):
        """True para cualquier rol distinto de CLIENTE (usa el panel interno)."""
        return self.rol != self.Rol.CLIENTE


class Direccion(models.Model):
    """
    Dirección de envío de un cliente (RF-03).

    No se borra fisicamente: al "eliminar" se marca activa=False para que los
    pedidos ya realizados conserven la dirección a la que fueron enviados,
    y deja de aparecer al elegir el envío.
    """

    usuario = models.ForeignKey(
        Usuario,
        on_delete=models.CASCADE,
        related_name="direcciones",
        verbose_name="usuario",
    )
    calle_numero = models.CharField("calle y número", max_length=150)
    colonia = models.CharField("colonia", max_length=100)
    ciudad = models.CharField("ciudad", max_length=100)
    codigo_postal = models.CharField(
        "código postal",
        max_length=5,
        validators=[
            RegexValidator(
                regex=r"^\d{5}$",
                message="El código postal debe tener 5 dígitos.",
            )
        ],
    )
    referencias = models.CharField(
        "referencias",
        max_length=200,
        blank=True,
        help_text="Datos opcionales para ubicar el domicilio.",
    )
    activa = models.BooleanField("activa", default=True)

    class Meta:
        db_table = "direccion"
        verbose_name = "dirección"
        verbose_name_plural = "direcciones"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.calle_numero}, {self.colonia}, {self.ciudad}"

    @property
    def completa(self):
        """Dirección en una sola línea, lista para mostrar o imprimir."""
        partes = [self.calle_numero, self.colonia, self.ciudad, f"C.P. {self.codigo_postal}"]
        return ", ".join(partes)
