"""
Configuración del proyecto PetShop.

E-commerce de artículos para mascotas con venta de medicamentos
y servicio veterinario.

Materia: Análisis y Diseño de Software
Equipo:  Estrella De la Rosa Galicia y Aldo Ugalde Mendoza

Arquitectura: cliente-servidor en tres capas con el patron MVT de Django.
Una aplicación de Django por cada módulo del sistema (RNF-05 Mantenibilidad).
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Carpeta raiz del proyecto (donde vive manage.py)
BASE_DIR = Path(__file__).resolve().parent.parent

# Carga las variables del archivo .env (credenciales y llaves secretas)
load_dotenv(BASE_DIR / ".env")


def env_bool(nombre, valor_por_defecto=False):
    """Lee una variable de entorno y la convierte a booleano."""
    valor = os.getenv(nombre)
    if valor is None:
        return valor_por_defecto
    return valor.strip().lower() in ("1", "true", "yes", "si", "on")


# ------------------------------------------------------------------
# Seguridad (RNF-03)
# ------------------------------------------------------------------

# La llave secreta NUNCA se escribe en el código: se lee del archivo .env
SECRET_KEY = os.getenv("SECRET_KEY", "llave-insegura-solo-para-desarrollo")

DEBUG = env_bool("DEBUG", True)

ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]


# ------------------------------------------------------------------
# Aplicaciones instaladas
# ------------------------------------------------------------------

INSTALLED_APPS = [
    # Aplicaciones propias: una por cada módulo del sistema
    "usuarios",     # RF-01 a RF-04: registro, sesiones, perfil, cuentas y roles
    "catalogo",     # RF-05 a RF-08: artículos, categorías, stock y búsqueda
    "pedidos",      # RF-09 a RF-13: carrito, pago, pedidos y entregas
    "soporte",      # RF-14: tickets de ayuda y devoluciones
    "reportes",     # RF-15: reportes administrativos
    "veterinaria",  # RF-16: mascotas, servicios, citas y diagnósticos
    # Aplicaciones de Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",  # Proteccion CSRF (RNF-03)
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "petshop.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Plantillas compartidas (base.html, 403.html) en la raiz del proyecto
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                # Datos del menú según el rol del usuario conectado
                "usuarios.context_processors.menu_por_rol",
            ],
        },
    },
]

WSGI_APPLICATION = "petshop.wsgi.application"


# ------------------------------------------------------------------
# Base de datos: MariaDB (las credenciales vienen del archivo .env)
# ------------------------------------------------------------------

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.getenv("DB_NAME", "petshop_db"),
        "USER": os.getenv("DB_USER", "root"),
        "PASSWORD": os.getenv("DB_PASSWORD", ""),
        "HOST": os.getenv("DB_HOST", "localhost"),
        "PORT": os.getenv("DB_PORT", "3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
            # Modo estricto: MariaDB rechaza datos invalidos en lugar de truncarlos
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        },
        "TEST": {
            "CHARSET": "utf8mb4",
            "COLLATION": "utf8mb4_unicode_ci",
        },
    }
}


# ------------------------------------------------------------------
# Autenticación (RF-02) - modelo de usuario personalizado con roles
# ------------------------------------------------------------------

AUTH_USER_MODEL = "usuarios.Usuario"

# El inicio de sesión se hace con el correo electrónico, no con un nombre de usuario
AUTHENTICATION_BACKENDS = ["usuarios.backends.CorreoBackend"]

LOGIN_URL = "usuarios:login"
LOGIN_REDIRECT_URL = "usuarios:inicio"
LOGOUT_REDIRECT_URL = "usuarios:login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# La sesión caduca tras 2 horas de inactividad (RNF-03)
SESSION_COOKIE_AGE = 60 * 60 * 2
SESSION_SAVE_EVERY_REQUEST = True


# ------------------------------------------------------------------
# Internacionalización (interfaz en español de México)
# ------------------------------------------------------------------

LANGUAGE_CODE = "es-mx"
TIME_ZONE = "America/Mexico_City"
USE_I18N = True
USE_TZ = True


# ------------------------------------------------------------------
# Archivos estaticos (CSS/JS propios) y archivos subidos
# ------------------------------------------------------------------

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# media/ guarda las imagenes de los productos y las recetas médicas
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Tamano máximo de los archivos adjuntos: 5 MB (RF-10, receta médica)
TAMANO_MAXIMO_RECETA_MB = 5

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ------------------------------------------------------------------
# Mensajes: clases de Bootstrap 5 para cada tipo de aviso
# ------------------------------------------------------------------

from django.contrib.messages import constants as messages  # noqa: E402

MESSAGE_TAGS = {
    messages.DEBUG: "secondary",
    messages.INFO: "info",
    messages.SUCCESS: "success",
    messages.WARNING: "warning",
    messages.ERROR: "danger",
}
