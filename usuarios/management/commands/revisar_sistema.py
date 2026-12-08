"""
Comando: python manage.py revisar_sistema

Revisa de una sola pasada que el sistema esté listo para usarse o para
presentarse: el entorno, la conexión con MariaDB, los datos cargados, que
cada pantalla responda y que el control de acceso por rol funcione.

Solo hace consultas de lectura: no crea, no modifica y no borra nada.

Termina con código de salida 1 si algo falló, por si se quiere encadenar
con otro comando.
"""

import sys
from pathlib import Path

import django
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.migrations.executor import MigrationExecutor
from django.test import Client
from django.urls import reverse

from catalogo.models import Categoria, Producto
from pedidos.models import Pedido
from soporte.models import Ticket
from usuarios.decoradores import PANTALLA_INICIO_POR_ROL
from usuarios.models import Usuario
from veterinaria.models import ServicioVeterinario

LINEA = "=" * 64


class Command(BaseCommand):
    """Revisión completa del estado del sistema."""

    help = "Comprueba que el sistema esté listo: entorno, datos, pantallas y accesos."

    def add_arguments(self, parser):
        parser.add_argument(
            "--breve",
            action="store_true",
            help="Muestra solo el resultado final, sin el detalle.",
        )

    def handle(self, *args, **opciones):
        self.breve = opciones["breve"]
        self.correctas = 0
        self.fallos = []
        self.avisos = []

        self.stdout.write("")
        self.stdout.write(LINEA)
        self.stdout.write("  REVISIÓN DEL SISTEMA PETSHOP")
        self.stdout.write(LINEA)

        self.revisar_entorno()
        self.revisar_base_de_datos()
        self.revisar_datos()
        self.revisar_pantallas()
        self.revisar_accesos()
        self.revisar_archivos()

        self.resumen()

    # --------------------------------------------------------------
    # Utilidades de impresión
    # --------------------------------------------------------------

    def seccion(self, titulo):
        if not self.breve:
            self.stdout.write("")
            self.stdout.write(self.style.MIGRATE_HEADING(titulo))

    def bien(self, texto):
        self.correctas += 1
        if not self.breve:
            self.stdout.write(self.style.SUCCESS(f"   [ OK ] {texto}"))

    def mal(self, texto, como_arreglarlo=""):
        self.fallos.append((texto, como_arreglarlo))
        if not self.breve:
            self.stdout.write(self.style.ERROR(f"   [FALLA] {texto}"))

    def aviso(self, texto):
        self.avisos.append(texto)
        if not self.breve:
            self.stdout.write(self.style.WARNING(f"   [AVISO] {texto}"))

    def comprobar(self, condicion, texto_bien, texto_mal, como_arreglarlo=""):
        """Registra una comprobación según se cumpla o no la condición."""
        if condicion:
            self.bien(texto_bien)
        else:
            self.mal(texto_mal, como_arreglarlo)
        return condicion

    def navegador(self, usuario=None):
        """
        Crea un navegador de prueba que pide las páginas como "localhost".

        Hace falta indicar el host porque ALLOWED_HOSTS no incluye el
        "testserver" que este cliente usa por omisión, y todas las
        peticiones se rechazarían con el código 400.
        """
        cliente = Client(SERVER_NAME="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        return cliente

    # --------------------------------------------------------------
    # 1. Entorno
    # --------------------------------------------------------------

    def revisar_entorno(self):
        self.seccion("1. Entorno")

        version = ".".join(str(n) for n in sys.version_info[:3])
        self.bien(f"Python {version}")
        self.bien(f"Django {django.get_version()}")

        self.comprobar(
            (Path(settings.BASE_DIR) / ".env").exists(),
            "Archivo .env encontrado",
            "Falta el archivo .env con las credenciales",
            "Copia .env.example como .env y escribe tu contraseña de MariaDB.",
        )

        if settings.DEBUG:
            self.bien("DEBUG = True (modo desarrollo, correcto para la demostración)")
        else:
            self.aviso("DEBUG = False: los errores no mostrarán detalle")

        self.comprobar(
            settings.LANGUAGE_CODE == "es-mx",
            f"Idioma {settings.LANGUAGE_CODE} y zona {settings.TIME_ZONE}",
            f"El idioma debería ser es-mx y es {settings.LANGUAGE_CODE}",
        )

    # --------------------------------------------------------------
    # 2. Base de datos
    # --------------------------------------------------------------

    def revisar_base_de_datos(self):
        self.seccion("2. Base de datos")

        conexion = connections[DEFAULT_DB_ALIAS]
        try:
            with conexion.cursor() as cursor:
                cursor.execute("SELECT VERSION()")
                version = cursor.fetchone()[0]
            self.bien(f"Conexión con MariaDB {version} ({settings.DATABASES['default']['NAME']})")
        except Exception as error:
            self.mal(
                f"No se pudo conectar con la base de datos: {error}",
                "Revisa que MariaDB esté encendido y que la contraseña del .env sea la correcta.",
            )
            return

        with conexion.cursor() as cursor:
            cursor.execute(
                "SELECT default_character_set_name FROM information_schema.SCHEMATA "
                "WHERE schema_name = %s",
                [settings.DATABASES["default"]["NAME"]],
            )
            fila = cursor.fetchone()

        self.comprobar(
            fila and fila[0] == "utf8mb4",
            "Codificación utf8mb4 (acentos y eñes correctos)",
            f"La base no está en utf8mb4, sino en {fila[0] if fila else 'desconocida'}",
            "Vuelve a crear la base con CHARACTER SET utf8mb4.",
        )

        tablas = conexion.introspection.table_names()
        propias = [
            t for t in tablas if not t.startswith(("auth_", "django_"))
        ]
        self.comprobar(
            len(propias) >= 15,
            f"{len(propias)} tablas del sistema creadas",
            f"Solo hay {len(propias)} tablas; faltan por crear",
            "Ejecuta: python manage.py migrate",
        )

        ejecutor = MigrationExecutor(conexion)
        pendientes = ejecutor.migration_plan(ejecutor.loader.graph.leaf_nodes())
        self.comprobar(
            not pendientes,
            "Sin migraciones pendientes",
            f"Hay {len(pendientes)} migraciones sin aplicar",
            "Ejecuta: python manage.py migrate",
        )

    # --------------------------------------------------------------
    # 3. Datos cargados
    # --------------------------------------------------------------

    def revisar_datos(self):
        self.seccion("3. Datos cargados")

        categorias = Categoria.objects.count()
        self.comprobar(
            categorias == 5,
            f"{categorias} categorías",
            f"Hay {categorias} categorías y deberían ser 5",
            "Ejecuta: python manage.py cargar_datos_iniciales",
        )

        productos = Producto.objects.filter(activo=True).count()
        medicamentos = Producto.objects.filter(categoria__nombre="Medicamentos").count()
        con_receta = Producto.objects.filter(requiere_receta=True).count()
        self.comprobar(
            productos >= 30,
            f"{productos} artículos a la venta ({medicamentos} medicamentos, "
            f"{con_receta} exigen receta)",
            f"Solo hay {productos} artículos y el requisito pide 30 o más",
            "Ejecuta: python manage.py cargar_datos_iniciales",
        )

        servicios = ServicioVeterinario.objects.count()
        self.comprobar(
            servicios >= 4,
            f"{servicios} servicios veterinarios",
            f"Hay {servicios} servicios y deberían ser 4",
            "Ejecuta: python manage.py cargar_datos_iniciales",
        )

        faltantes = [
            etiqueta
            for valor, etiqueta in Usuario.Rol.choices
            if not Usuario.objects.filter(rol=valor, is_active=True).exists()
        ]
        self.comprobar(
            not faltantes,
            f"{Usuario.objects.count()} usuarios, con una cuenta activa por cada rol",
            f"No hay cuenta activa para: {', '.join(faltantes)}",
            "Ejecuta: python manage.py cargar_datos_iniciales",
        )

        # Estos no son errores: solo ayudan a saber qué se puede demostrar
        en_alerta = [p for p in Producto.objects.filter(activo=True) if p.stock_bajo]
        if en_alerta:
            self.bien(
                f"{len(en_alerta)} artículos en stock mínimo "
                "(la alerta del inventario se verá)"
            )
        else:
            self.aviso(
                "Ningún artículo está en stock mínimo: la alerta roja del "
                "inventario aparecerá vacía"
            )

        pedidos = Pedido.objects.count()
        entregados = Pedido.objects.filter(estado=Pedido.Estado.ENTREGADO).count()
        if pedidos:
            palabra = "pedido registrado" if pedidos == 1 else "pedidos registrados"
            self.bien(f"{pedidos} {palabra}, {entregados} entregado"
                      f"{'' if entregados == 1 else 's'}")
        else:
            self.aviso(
                "No hay pedidos todavía: haz una compra de prueba antes de "
                "enseñar el panel de pedidos y los reportes"
            )

        tickets = Ticket.objects.count()
        if tickets:
            self.bien(f"{tickets} tickets de ayuda registrados")
        else:
            self.aviso(
                "No hay tickets todavía: levanta uno antes de enseñar la "
                "bandeja de Soporte"
            )

    # --------------------------------------------------------------
    # 4. Pantallas
    # --------------------------------------------------------------

    def revisar_pantallas(self):
        self.seccion("4. Pantallas")

        navegador = self.navegador()

        publicas = [
            ("Catálogo", "catalogo:lista"),
            ("Inicio de sesión", "usuarios:login"),
            ("Registro", "usuarios:registro"),
        ]
        for nombre, ruta in publicas:
            try:
                respuesta = navegador.get(reverse(ruta))
                self.comprobar(
                    respuesta.status_code == 200,
                    f"{nombre} responde correctamente",
                    f"{nombre} devolvió el código {respuesta.status_code}",
                )
            except Exception as error:
                self.mal(f"{nombre} lanzó un error: {error}")

        # La pantalla principal de cada rol, entrando con su cuenta
        for valor, etiqueta in Usuario.Rol.choices:
            usuario = Usuario.objects.filter(rol=valor, is_active=True).first()
            if usuario is None:
                continue

            navegador_rol = self.navegador(usuario)
            try:
                respuesta = navegador_rol.get(reverse(PANTALLA_INICIO_POR_ROL[valor]))
                self.comprobar(
                    respuesta.status_code == 200,
                    f"{etiqueta} entra a su pantalla principal",
                    f"{etiqueta} recibió el código {respuesta.status_code} "
                    "en su pantalla principal",
                )
            except Exception as error:
                self.mal(f"La pantalla de {etiqueta} lanzó un error: {error}")

    # --------------------------------------------------------------
    # 5. Control de acceso por rol
    # --------------------------------------------------------------

    def revisar_accesos(self):
        self.seccion("5. Control de acceso por rol (RNF-03)")

        # Pantallas que cada rol NO debe poder abrir
        prohibidas = {
            Usuario.Rol.CLIENTE: ["catalogo:inventario", "reportes:panel",
                                  "pedidos:panel", "soporte:bandeja"],
            Usuario.Rol.EMPLEADO: ["reportes:panel", "usuarios:lista_usuarios",
                                   "soporte:bandeja"],
            Usuario.Rol.REPARTIDOR: ["reportes:panel", "catalogo:inventario",
                                     "pedidos:panel"],
            Usuario.Rol.SOPORTE: ["reportes:panel", "catalogo:inventario"],
            Usuario.Rol.VETERINARIO: ["reportes:panel", "pedidos:panel"],
        }

        for rol, rutas in prohibidas.items():
            usuario = Usuario.objects.filter(rol=rol, is_active=True).first()
            if usuario is None:
                continue

            navegador = self.navegador(usuario)

            negadas = 0
            for ruta in rutas:
                respuesta = navegador.get(reverse(ruta))
                if respuesta.status_code == 403:
                    negadas += 1
                else:
                    self.mal(
                        f"{usuario.get_rol_display()} pudo abrir {ruta} "
                        f"(código {respuesta.status_code}, debería ser 403)"
                    )

            if negadas == len(rutas):
                self.bien(
                    f"{usuario.get_rol_display()}: se le niegan correctamente "
                    f"las {negadas} pantallas de otros roles"
                )

        # Un visitante sin sesión no entra a lo privado
        navegador = self.navegador()
        respuesta = navegador.get(reverse("catalogo:inventario"))
        self.comprobar(
            respuesta.status_code == 302,
            "Un visitante sin sesión es enviado al inicio de sesión",
            f"El visitante recibió el código {respuesta.status_code} "
            "en vez de ser redirigido",
        )

    # --------------------------------------------------------------
    # 6. Archivos
    # --------------------------------------------------------------

    def revisar_archivos(self):
        self.seccion("6. Archivos")

        raiz = Path(settings.BASE_DIR)
        archivos = [
            ("Hoja de estilos propia", raiz / "static" / "css" / "petshop.css"),
            ("JavaScript del carrito", raiz / "static" / "js" / "carrito.js"),
            ("Plantilla base", raiz / "templates" / "base.html"),
            ("Página de acceso denegado", raiz / "templates" / "403.html"),
        ]
        for nombre, ruta in archivos:
            self.comprobar(
                ruta.exists(), f"{nombre}", f"Falta el archivo {ruta.name}"
            )

        self.comprobar(
            Path(settings.MEDIA_ROOT).exists(),
            "Carpeta media/ para imágenes y recetas",
            "Falta la carpeta media/",
            "Créala con: mkdir media",
        )

    # --------------------------------------------------------------
    # Resumen final
    # --------------------------------------------------------------

    def resumen(self):
        total = self.correctas + len(self.fallos)

        self.stdout.write("")
        self.stdout.write(LINEA)

        if self.fallos:
            self.stdout.write(
                self.style.ERROR(
                    f"  RESULTADO: {self.correctas} de {total} comprobaciones "
                    f"correctas, {len(self.fallos)} con problemas"
                )
            )
            self.stdout.write("")
            self.stdout.write("  Lo que hay que arreglar:")
            for texto, arreglo in self.fallos:
                self.stdout.write(f"    - {texto}")
                if arreglo:
                    self.stdout.write(f"      {arreglo}")
        else:
            self.stdout.write(
                self.style.SUCCESS(
                    f"  RESULTADO: {self.correctas} de {total} comprobaciones "
                    "correctas"
                )
            )
            self.stdout.write(
                self.style.SUCCESS("  El sistema está listo para la demostración.")
            )

        if self.avisos:
            self.stdout.write("")
            self.stdout.write("  Avisos (no impiden presentar):")
            for texto in self.avisos:
                self.stdout.write(f"    - {texto}")

        self.stdout.write(LINEA)
        self.stdout.write("")

        if self.fallos:
            sys.exit(1)
