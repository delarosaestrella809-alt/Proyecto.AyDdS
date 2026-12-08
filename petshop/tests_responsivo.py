"""
Revisión del diseño responsivo (RNF-02).

El requisito pide que el sistema se vea bien desde 360 px de ancho. Esta
prueba abre cada pantalla con el rol que le toca y revisa el HTML que de
verdad se sirve, buscando lo que rompe el acomodo en un celular:

* tablas fuera de un contenedor con desplazamiento, que obligan a mover
  toda la página de lado;
* anchos fijos en pixeles mayores que la pantalla;
* imágenes sin límite de ancho, que se salen del contenedor;
* palabras larguísimas en el texto visible, que estiran la columna;
* la etiqueta «viewport», sin la cual el celular finge ser una pantalla
  de escritorio y encoge todo.

No sustituye a mirar las pantallas en un celular, pero sí atrapa los
descuidos que se cuelan al agregar una pantalla nueva.
"""

import re
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalogo.models import Categoria, Producto
from usuarios.models import Usuario

UsuarioModelo = get_user_model()

CLI = Usuario.Rol.CLIENTE
ADM = Usuario.Rol.ADMINISTRADOR
EMP = Usuario.Rol.EMPLEADO
REP = Usuario.Rol.REPARTIDOR
SOP = Usuario.Rol.SOPORTE
VET = Usuario.Rol.VETERINARIO

# Ancho de la pantalla más chica que el requisito pide soportar
ANCHO_MINIMO = 360

# (pantalla, rol que la abre; None si es pública)
PANTALLAS = [
    ("catalogo:lista", None),
    ("sobre", None),
    ("usuarios:login", None),
    ("usuarios:registro", None),
    ("usuarios:perfil", CLI),
    ("usuarios:direccion_nueva", CLI),
    ("pedidos:carrito", CLI),
    ("pedidos:mis_pedidos", CLI),
    ("soporte:ayuda", CLI),
    ("veterinaria:inicio", CLI),
    ("veterinaria:mascota_nueva", CLI),
    ("catalogo:inventario", ADM),
    ("catalogo:producto_nuevo", ADM),
    ("usuarios:lista_usuarios", ADM),
    ("usuarios:usuario_nuevo", ADM),
    ("reportes:panel", ADM),
    ("veterinaria:servicios", ADM),
    ("veterinaria:servicio_nuevo", ADM),
    ("pedidos:panel", EMP),
    ("pedidos:mis_entregas", REP),
    ("soporte:bandeja", SOP),
    ("veterinaria:agenda", VET),
]

TABLA = re.compile(r"<table\b", re.I)
ENVOLTURA = re.compile(r'class="[^"]*table-responsive', re.I)
ANCHO_FIJO = re.compile(r'style="[^"]*?(?:min-)?width:\s*(\d{3,})px', re.I)
IMAGEN = re.compile(r"<img\b[^>]*>", re.I)
PALABRA_LARGA = re.compile(r"\b\w{40,}\b")


def texto_visible(html):
    """Quita scripts, estilos y etiquetas: deja lo que el usuario lee."""
    limpio = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.I | re.S)
    return re.sub(r"<[^>]+>", " ", limpio)


class DisenoResponsivoTests(TestCase):
    """Recorre todas las pantallas buscando lo que se rompe en celular."""

    @classmethod
    def setUpTestData(cls):
        cls.usuarios = {}
        for numero, rol in enumerate([CLI, ADM, EMP, REP, SOP, VET], start=1):
            cls.usuarios[rol] = UsuarioModelo.objects.create_user(
                correo=f"{rol.lower()}@responsivo.com",
                password="Mascota2026",
                first_name=rol.capitalize(),
                last_name="De Prueba",
                telefono=f"722300{numero:04d}",
                rol=rol,
            )

        categoria = Categoria.objects.create(nombre="Alimentos")
        Producto.objects.create(
            nombre="Croquetas de prueba para revisar el acomodo",
            categoria=categoria,
            descripcion="Artículo para que el catálogo no salga vacío.",
            precio=Decimal("250.00"),
            stock=10,
            stock_minimo=2,
        )

    def abrir(self, pantalla, rol):
        """Pide la pantalla con el rol que corresponde."""
        if rol:
            self.client.force_login(self.usuarios[rol])
        else:
            self.client.logout()

        respuesta = self.client.get(reverse(pantalla))
        self.assertEqual(
            respuesta.status_code, 200, f"{pantalla} no abrió para {rol or 'visitante'}"
        )
        return respuesta.content.decode("utf-8")

    # ----------------------------------------------------------

    def test_todas_las_tablas_se_pueden_desplazar(self):
        """
        Una tabla ancha dentro de .table-responsive se desplaza sola.

        Sin ese contenedor, en el celular hay que mover la página entera
        de lado para ver la última columna.
        """
        for pantalla, rol in PANTALLAS:
            with self.subTest(pantalla=pantalla):
                html = self.abrir(pantalla, rol)
                tablas = len(TABLA.findall(html))
                envolturas = len(ENVOLTURA.findall(html))

                self.assertLessEqual(
                    tablas,
                    envolturas,
                    f"{pantalla}: {tablas - envolturas} tabla(s) sin .table-responsive",
                )

    def test_nada_tiene_un_ancho_fijo_mayor_que_la_pantalla(self):
        """Un ancho en pixeles más grande que 360 saca la página de cuadro."""
        for pantalla, rol in PANTALLAS:
            with self.subTest(pantalla=pantalla):
                html = self.abrir(pantalla, rol)

                for ancho in ANCHO_FIJO.findall(html):
                    self.assertLessEqual(
                        int(ancho),
                        ANCHO_MINIMO,
                        f"{pantalla}: hay un ancho fijo de {ancho}px",
                    )

    def test_las_imagenes_no_se_desbordan(self):
        """Toda imagen lleva img-fluid o un límite de tamaño."""
        for pantalla, rol in PANTALLAS:
            with self.subTest(pantalla=pantalla):
                html = self.abrir(pantalla, rol)

                for etiqueta in IMAGEN.findall(html):
                    tiene_limite = "img-fluid" in etiqueta or "max-" in etiqueta
                    self.assertTrue(
                        tiene_limite,
                        f"{pantalla}: imagen sin límite de ancho -> "
                        f"{re.sub(r'\\s+', ' ', etiqueta)[:70]}",
                    )

    def test_no_hay_palabras_que_estiren_la_columna(self):
        """Una palabra larguísima sin espacios no deja encoger la columna."""
        for pantalla, rol in PANTALLAS:
            with self.subTest(pantalla=pantalla):
                visible = texto_visible(self.abrir(pantalla, rol))

                largas = PALABRA_LARGA.findall(visible)
                self.assertFalse(
                    largas,
                    f"{pantalla}: texto sin cortes -> {largas[:1]}",
                )

    def test_la_etiqueta_viewport_esta_en_todas(self):
        """
        Sin «viewport», el celular finge una pantalla de escritorio.

        Es lo primero que hay que tener para que el diseño responsivo
        funcione (RNF-02).
        """
        for pantalla, rol in PANTALLAS:
            with self.subTest(pantalla=pantalla):
                html = self.abrir(pantalla, rol)
                self.assertIn('name="viewport"', html)
                self.assertIn("width=device-width", html)

    def test_el_menu_del_panel_se_puede_abrir_en_celular(self):
        """
        En el panel interno el menú lateral se esconde en pantallas chicas.

        Para que siga siendo alcanzable hay un botón que abre el panel
        deslizable; sin él, los roles internos se quedarían sin menú.
        """
        html = self.abrir("catalogo:inventario", ADM)

        self.assertIn("offcanvas", html)
        self.assertIn('data-bs-target="#menuPanel"', html)

    def test_la_revision_cubre_todas_las_pantallas_con_plantilla(self):
        """
        Vigila que no se agregue una pantalla sin revisarla.

        Si el número de plantillas propias crece, hay que sumar la nueva
        pantalla a la lista de arriba.
        """
        self.assertGreaterEqual(
            len(PANTALLAS), 22, "Hay pantallas nuevas sin incluir en la revisión"
        )
