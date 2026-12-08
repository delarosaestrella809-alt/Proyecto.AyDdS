"""
Pruebas del módulo de catálogo.

Cubren los casos del plan de validación de la Fase 2 que corresponden a
esta parte del sistema:

* alta de artículo con datos incompletos (RF-05);
* un producto dado de baja no aparece en el catálogo (RF-05);
* búsqueda y filtros del catálogo (RF-08);
* paginación de 12 artículos (RF-08);
* alerta de stock mínimo (RF-07);
* el comando de datos iniciales (RF-06).
"""

import shutil
import tempfile
from decimal import Decimal
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from usuarios.models import Usuario
from veterinaria.models import ServicioVeterinario

from .models import Categoria, Producto

UsuarioModelo = get_user_model()
PASSWORD = "Mascota2026"


def crear_usuario(correo, rol=Usuario.Rol.CLIENTE):
    """Ayuda: crea un usuario de prueba con el rol indicado."""
    return UsuarioModelo.objects.create_user(
        correo=correo,
        password=PASSWORD,
        first_name="Persona",
        last_name="De Prueba",
        telefono="7221234567",
        rol=rol,
    )


def crear_producto(nombre, categoria, precio="100.00", stock=10, minimo=3,
                   activo=True, receta=False):
    """Ayuda: crea un artículo de prueba."""
    return Producto.objects.create(
        nombre=nombre,
        categoria=categoria,
        descripcion=f"Descripción de {nombre}.",
        precio=Decimal(precio),
        stock=stock,
        stock_minimo=minimo,
        activo=activo,
        requiere_receta=receta,
    )


# ==================================================================
# RF-05 Alta, modificación y baja de artículos
# ==================================================================

class AltaArticuloTests(TestCase):
    """RF-05: solo el Administrador da de alta, y los datos son obligatorios."""

    def setUp(self):
        self.categoria = Categoria.objects.create(nombre="Alimentos")
        self.administrador = crear_usuario("admin@prueba.com", Usuario.Rol.ADMINISTRADOR)
        self.empleado = crear_usuario("empleado@prueba.com", Usuario.Rol.EMPLEADO)

    def test_alta_con_datos_completos_crea_el_articulo(self):
        """Con todos los datos, el artículo queda registrado."""
        self.client.force_login(self.administrador)
        self.client.post(
            reverse("catalogo:producto_nuevo"),
            {
                "nombre": "Croquetas Premium 2 kg",
                "categoria": self.categoria.pk,
                "descripcion": "Alimento balanceado para perro adulto.",
                "precio": "285.00",
                "stock": "20",
                "stock_minimo": "5",
                "activo": "on",
            },
        )

        producto = Producto.objects.get(nombre="Croquetas Premium 2 kg")
        self.assertEqual(producto.precio, Decimal("285.00"))
        self.assertTrue(producto.activo)

    def test_alta_con_datos_incompletos_muestra_error(self):
        """Sin precio ni categoría el formulario regresa y no se guarda nada."""
        self.client.force_login(self.administrador)
        respuesta = self.client.post(
            reverse("catalogo:producto_nuevo"),
            {"nombre": "Artículo sin datos", "descripcion": "", "stock": "5"},
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Producto.objects.filter(nombre="Artículo sin datos").exists())
        self.assertContains(respuesta, "Faltan datos")

    def test_alta_con_precio_cero_se_rechaza(self):
        """El precio tiene que ser mayor que cero."""
        self.client.force_login(self.administrador)
        self.client.post(
            reverse("catalogo:producto_nuevo"),
            {
                "nombre": "Artículo gratis",
                "categoria": self.categoria.pk,
                "descripcion": "Prueba de precio invalido.",
                "precio": "0",
                "stock": "5",
                "stock_minimo": "1",
            },
        )
        self.assertFalse(Producto.objects.filter(nombre="Artículo gratis").exists())

    def test_el_empleado_no_puede_dar_de_alta_articulos(self):
        """El alta de artículos es exclusiva del Administrador (RF-05)."""
        self.client.force_login(self.empleado)
        respuesta = self.client.get(reverse("catalogo:producto_nuevo"))
        self.assertEqual(respuesta.status_code, 403)

    def test_dar_de_baja_no_borra_el_articulo(self):
        """La baja solo cambia activo=False; el registro sigue en la base."""
        producto = crear_producto("Collar de prueba", self.categoria)
        self.client.force_login(self.administrador)

        self.client.post(reverse("catalogo:producto_cambiar_estado", args=[producto.pk]))

        producto.refresh_from_db()
        self.assertFalse(producto.activo)
        self.assertTrue(Producto.objects.filter(pk=producto.pk).exists())


# ==================================================================
# RF-08 Catálogo: búsqueda, filtros y paginación
# ==================================================================

class CatalogoTests(TestCase):
    """RF-08: el catálogo busca por nombre y filtra por categoría y precio."""

    def setUp(self):
        self.alimentos = Categoria.objects.create(nombre="Alimentos")
        self.juguetes = Categoria.objects.create(nombre="Juguetes")

        crear_producto("Croquetas para Cachorro", self.alimentos, "250.00")
        crear_producto("Croquetas para Gato Adulto", self.alimentos, "410.00")
        crear_producto("Pelota de Hule", self.juguetes, "89.00")
        crear_producto("Hueso de Nylon", self.juguetes, "115.00")

    def test_un_producto_dado_de_baja_no_aparece_en_el_catalogo(self):
        """RF-05: el artículo inactivo desaparece de la vista del cliente."""
        oculto = crear_producto("Artículo Descontinuado", self.alimentos, activo=False)

        respuesta = self.client.get(reverse("catalogo:lista"))

        self.assertNotContains(respuesta, "Artículo Descontinuado")
        self.assertContains(respuesta, "Pelota de Hule")

        # Tampoco se puede abrir su ficha directamente
        detalle = self.client.get(reverse("catalogo:detalle", args=[oculto.pk]))
        self.assertEqual(detalle.status_code, 404)

    def test_busqueda_por_nombre_sin_distinguir_mayusculas(self):
        """La búsqueda es parcial y no distingue mayusculas de minusculas."""
        respuesta = self.client.get(reverse("catalogo:lista"), {"q": "CROQUETAS"})

        self.assertContains(respuesta, "Croquetas para Cachorro")
        self.assertContains(respuesta, "Croquetas para Gato Adulto")
        self.assertNotContains(respuesta, "Pelota de Hule")

    def test_filtro_por_categoria(self):
        """El filtro por categoría deja solo los artículos de esa categoría."""
        respuesta = self.client.get(
            reverse("catalogo:lista"), {"categoria": self.juguetes.pk}
        )

        self.assertContains(respuesta, "Pelota de Hule")
        self.assertNotContains(respuesta, "Croquetas para Cachorro")

    def test_filtro_por_rango_de_precio(self):
        """El rango de precio deja fuera lo que cuesta mas o menos."""
        respuesta = self.client.get(
            reverse("catalogo:lista"), {"precio_min": "100", "precio_max": "300"}
        )

        self.assertContains(respuesta, "Croquetas para Cachorro")  # 250
        self.assertContains(respuesta, "Hueso de Nylon")           # 115
        self.assertNotContains(respuesta, "Pelota de Hule")        # 89
        self.assertNotContains(respuesta, "Croquetas para Gato")   # 410

    def test_el_catalogo_pagina_de_doce_en_doce(self):
        """RF-08: cada página muestra como máximo 12 artículos."""
        for numero in range(20):
            crear_producto(f"Artículo de relleno {numero}", self.juguetes)

        respuesta = self.client.get(reverse("catalogo:lista"))
        pagina = respuesta.context["pagina"]

        self.assertEqual(len(pagina.object_list), 12)
        self.assertEqual(pagina.paginator.count, 24)  # 4 del setUp + 20
        self.assertEqual(pagina.paginator.num_pages, 2)

    def test_la_etiqueta_de_receta_se_muestra_en_el_catalogo(self):
        """RF-10: los medicamentos controlados se marcan en el catálogo."""
        medicamentos = Categoria.objects.create(nombre="Medicamentos")
        crear_producto("Amoxicilina Veterinaria", medicamentos, receta=True)

        respuesta = self.client.get(reverse("catalogo:lista"), {"q": "Amoxicilina"})
        self.assertContains(respuesta, "Requiere receta")


# ==================================================================
# RF-07 Inventario y alertas de stock
# ==================================================================

class InventarioTests(TestCase):
    """RF-07: el inventario avisa cuando un artículo llega al stock mínimo."""

    def setUp(self):
        self.categoria = Categoria.objects.create(nombre="Medicamentos")
        self.administrador = crear_usuario("admin2@prueba.com", Usuario.Rol.ADMINISTRADOR)
        self.empleado = crear_usuario("empleado2@prueba.com", Usuario.Rol.EMPLEADO)
        self.cliente = crear_usuario("cliente2@prueba.com")

    def test_la_alerta_aparece_cuando_el_stock_llega_al_minimo(self):
        """Un artículo con stock <= stock_minimo sale en la alerta roja."""
        crear_producto("Gotas Óticas", self.categoria, stock=3, minimo=4)
        crear_producto("Suero Oral", self.categoria, stock=50, minimo=5)

        self.client.force_login(self.administrador)
        respuesta = self.client.get(reverse("catalogo:inventario"))

        self.assertEqual(respuesta.context["total_alertas"], 1)
        self.assertContains(respuesta, "llegó al stock mínimo")
        self.assertContains(respuesta, "Gotas Óticas")

    def test_el_empleado_tambien_ve_las_alertas(self):
        """La consulta de inventario y alertas es del Administrador y del Empleado."""
        crear_producto("Antipulgas", self.categoria, stock=1, minimo=5)

        self.client.force_login(self.empleado)
        respuesta = self.client.get(reverse("catalogo:inventario"))

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["total_alertas"], 1)
        # El Empleado no puede editar: no debe ver el botón de alta
        self.assertFalse(respuesta.context["puede_editar"])

    def test_el_cliente_no_entra_al_inventario(self):
        """El inventario no está en la matriz de acceso del Cliente."""
        self.client.force_login(self.cliente)
        respuesta = self.client.get(reverse("catalogo:inventario"))
        self.assertEqual(respuesta.status_code, 403)

    def test_un_articulo_de_baja_no_genera_alerta(self):
        """Los artículos dados de baja ya no se resurten."""
        crear_producto("Producto Retirado", self.categoria, stock=0, minimo=5, activo=False)

        self.client.force_login(self.administrador)
        respuesta = self.client.get(reverse("catalogo:inventario"))

        self.assertEqual(respuesta.context["total_alertas"], 0)


# ==================================================================
# RF-06 Comando de datos iniciales
# ==================================================================

class DatosInicialesTests(TestCase):
    """RF-06: el comando deja el sistema listo para probarse."""

    def test_el_comando_carga_todo_lo_pedido(self):
        """5 categorías, 30+ artículos, 4 servicios y un usuario por rol."""
        salida = StringIO()
        call_command("cargar_datos_iniciales", stdout=salida)

        self.assertEqual(Categoria.objects.count(), 5)
        self.assertGreaterEqual(Producto.objects.count(), 30)
        self.assertEqual(ServicioVeterinario.objects.count(), 4)

        # Al menos 6 medicamentos y 2 de ellos con receta
        medicamentos = Producto.objects.filter(categoria__nombre="Medicamentos")
        self.assertGreaterEqual(medicamentos.count(), 6)
        self.assertGreaterEqual(medicamentos.filter(requiere_receta=True).count(), 2)

        # Un usuario de prueba por cada uno de los 6 roles
        for valor, _ in Usuario.Rol.choices:
            self.assertTrue(
                UsuarioModelo.objects.filter(rol=valor).exists(),
                f"Falta el usuario de prueba del rol {valor}",
            )

    def test_el_comando_se_puede_repetir_sin_duplicar(self):
        """Ejecutarlo dos veces no crea registros repetidos."""
        call_command("cargar_datos_iniciales", stdout=StringIO())
        productos_primera_vez = Producto.objects.count()

        call_command("cargar_datos_iniciales", stdout=StringIO())

        self.assertEqual(Producto.objects.count(), productos_primera_vez)
        self.assertEqual(Categoria.objects.count(), 5)


# ==================================================================
# Imágenes de los artículos
# ==================================================================

CARPETA_IMAGENES = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=CARPETA_IMAGENES)
class ImagenesTests(TestCase):
    """El comando dibuja y asigna la imagen de cada artículo."""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(CARPETA_IMAGENES, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.alimentos = Categoria.objects.create(nombre="Alimentos")
        self.medicamentos = Categoria.objects.create(nombre="Medicamentos")
        self.croquetas = crear_producto("Croquetas de prueba", self.alimentos)
        self.jarabe = crear_producto("Jarabe de prueba", self.medicamentos)

    def test_el_comando_dibuja_una_imagen_por_articulo(self):
        """Cada artículo queda con su archivo de imagen."""
        call_command("generar_imagenes", stdout=StringIO())

        self.croquetas.refresh_from_db()
        self.jarabe.refresh_from_db()

        self.assertTrue(self.croquetas.imagen)
        self.assertTrue(self.jarabe.imagen)
        self.assertTrue(Path(self.croquetas.imagen.path).exists())

    def test_la_imagen_es_un_png_valido(self):
        """El archivo se abre como imagen de verdad, no es un archivo vacío."""
        call_command("generar_imagenes", stdout=StringIO())
        self.croquetas.refresh_from_db()

        with Image.open(self.croquetas.imagen.path) as imagen:
            self.assertEqual(imagen.format, "PNG")
            self.assertEqual(imagen.size, (800, 640))

    def test_no_rehace_las_imagenes_que_ya_existen(self):
        """Sin --rehacer, los artículos que ya tienen imagen se dejan igual."""
        call_command("generar_imagenes", stdout=StringIO())
        self.croquetas.refresh_from_db()
        antes = Path(self.croquetas.imagen.path).stat().st_mtime_ns

        call_command("generar_imagenes", stdout=StringIO())
        self.croquetas.refresh_from_db()

        self.assertEqual(Path(self.croquetas.imagen.path).stat().st_mtime_ns, antes)

    def test_el_catalogo_muestra_la_imagen(self):
        """RF-08: la tarjeta del catálogo enseña la foto del artículo."""
        call_command("generar_imagenes", stdout=StringIO())
        self.croquetas.refresh_from_db()

        respuesta = self.client.get(reverse("catalogo:lista"))

        self.assertContains(respuesta, self.croquetas.imagen.url)
        self.assertContains(respuesta, f'alt="{self.croquetas.nombre}"')


@override_settings(MEDIA_ROOT=CARPETA_IMAGENES)
class ImportarImagenesTests(TestCase):
    """El comando que trae fotografías reales desde una carpeta."""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(CARPETA_IMAGENES, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.alimentos = Categoria.objects.create(nombre="Alimentos")
        self.juguetes = Categoria.objects.create(nombre="Juguetes")
        self.croquetas = crear_producto("Croquetas Adulto 2 kg", self.alimentos)
        self.premios = crear_producto("Premios Masticables 250 g", self.alimentos)
        self.pelota = crear_producto("Pelota de Hule", self.juguetes)

        self.carpeta = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def foto(self, nombre, color=(200, 120, 60)):
        """Ayuda: deja una imagen de prueba en la carpeta de origen."""
        ruta = self.carpeta / nombre
        Image.new("RGB", (1200, 900), color).save(ruta)
        return ruta

    def test_asigna_por_el_nombre_exacto(self):
        """Un archivo con el nombre del artículo va a ese artículo."""
        self.foto("croquetas-adulto-2-kg.jpg")
        call_command("importar_imagenes", str(self.carpeta), stdout=StringIO())

        self.croquetas.refresh_from_db()
        self.assertTrue(self.croquetas.imagen)
        self.assertIn("croquetas-adulto-2-kg", self.croquetas.imagen.name)

    def test_asigna_aunque_el_nombre_no_sea_exacto(self):
        """«premios masticables.jpg» encuentra su artículo."""
        self.foto("premios masticables.jpg")
        call_command("importar_imagenes", str(self.carpeta), stdout=StringIO())

        self.premios.refresh_from_db()
        self.assertTrue(self.premios.imagen)

    def test_una_foto_de_categoria_cubre_a_todos_sus_articulos(self):
        """«alimentos.jpg» se asigna a los artículos de Alimentos."""
        self.foto("alimentos.jpg")
        call_command("importar_imagenes", str(self.carpeta), stdout=StringIO())

        self.croquetas.refresh_from_db()
        self.premios.refresh_from_db()
        self.pelota.refresh_from_db()

        self.assertTrue(self.croquetas.imagen)
        self.assertTrue(self.premios.imagen)
        self.assertFalse(self.pelota.imagen)  # Es de otra categoría

    def test_la_foto_queda_del_tamano_del_catalogo(self):
        """Se reescala a 800x640 sobre fondo blanco, sin deformarse."""
        self.foto("pelota-de-hule.jpg")
        call_command("importar_imagenes", str(self.carpeta), stdout=StringIO())

        self.pelota.refresh_from_db()
        with Image.open(self.pelota.imagen.path) as imagen:
            self.assertEqual(imagen.size, (800, 640))
            self.assertEqual(imagen.format, "JPEG")

    def test_avisa_de_los_archivos_que_no_pudo_colocar(self):
        """Un archivo con un nombre sin relación se reporta y no se usa."""
        self.foto("DSC_0042.jpg")
        salida = StringIO()
        call_command("importar_imagenes", str(self.carpeta), stdout=salida)

        self.assertIn("DSC_0042.jpg", salida.getvalue())
        self.croquetas.refresh_from_db()
        self.assertFalse(self.croquetas.imagen)

    def test_no_sustituye_una_foto_existente_sin_forzar(self):
        """Sin --forzar se respetan los artículos que ya tienen imagen."""
        self.foto("croquetas-adulto-2-kg.jpg")
        call_command("importar_imagenes", str(self.carpeta), stdout=StringIO())
        self.croquetas.refresh_from_db()
        primera = self.croquetas.imagen.name

        self.foto("croquetas-adulto-2-kg.jpg", color=(20, 90, 200))
        salida = StringIO()
        call_command("importar_imagenes", str(self.carpeta), stdout=salida)

        self.croquetas.refresh_from_db()
        self.assertEqual(self.croquetas.imagen.name, primera)
        self.assertIn("no supe a qué artículo poner", salida.getvalue())

    def test_un_archivo_que_no_es_imagen_se_reporta(self):
        """Un archivo dañado no tumba el comando."""
        (self.carpeta / "croquetas-adulto-2-kg.jpg").write_text("esto no es una foto")

        salida = StringIO()
        call_command("importar_imagenes", str(self.carpeta), stdout=salida)

        self.croquetas.refresh_from_db()
        self.assertFalse(self.croquetas.imagen)
