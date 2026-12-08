"""
Comando: python manage.py cargar_datos_iniciales

Deja la base de datos lista para probar el sistema (RF-06):

* las 5 categorías (Alimentos, Accesorios, Juguetes, Medicamentos, Higiene);
* 36 artículos realistas de tienda de mascotas, entre ellos 8 medicamentos
  y 3 que exigen receta médica;
* los 4 servicios veterinarios (consulta general, vacunación,
  desparasitación y estética);
* un usuario de prueba por cada uno de los 6 roles.

Se puede ejecutar varias veces sin duplicar nada. Con la opción
--reiniciar borra primero los artículos, las categorías y los servicios.
"""

from decimal import Decimal

from io import StringIO
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models.deletion import ProtectedError

from catalogo.models import Categoria, Producto
from usuarios.models import Usuario
from veterinaria.models import ServicioVeterinario

# Contraseña única de todas las cuentas de prueba (se documenta en el README)
PASSWORD_DE_PRUEBA = "Mascota2026"

# Carpeta con las fotografías de los productos, si el equipo las tiene
CARPETA_DE_FOTOS = "ImagenesProyecto"

CATEGORIAS = ["Alimentos", "Accesorios", "Juguetes", "Medicamentos", "Higiene"]

# (nombre, categoría, descripción, precio, stock, stock_minimo, requiere_receta)
PRODUCTOS = [
    # ---------------------------- Alimentos ----------------------------
    ("Croquetas Adulto Razas Pequeñas 2 kg", "Alimentos",
     "Alimento balanceado para perros adultos de razas pequeñas, sabor pollo.",
     "285.00", 40, 8, False),
    ("Croquetas Cachorro Pollo y Arroz 4 kg", "Alimentos",
     "Fórmula para cachorros en crecimiento, con DHA para el desarrollo cerebral.",
     "520.00", 30, 6, False),
    ("Alimento Húmedo para Gato Atún 85 g", "Alimentos",
     "Sobre de alimento húmedo con trozos de atun en salsa.",
     "28.50", 120, 20, False),
    ("Croquetas Gato Adulto Salmón 3 kg", "Alimentos",
     "Alimento seco para gatos adultos con salmon, ayuda al control de bolas de pelo.",
     "410.00", 25, 5, False),
    ("Alimento para Conejo Pellets 1 kg", "Alimentos",
     "Pellets de alfalfa y cereales para conejos domesticos.",
     "95.00", 18, 5, False),
    ("Premios Masticables para Perro 250 g", "Alimentos",
     "Snacks suaves de carne para premiar y entrenar.",
     "79.00", 60, 10, False),
    ("Alimento para Peces en Hojuelas 50 g", "Alimentos",
     "Hojuelas para peces tropicales de agua dulce.",
     "65.00", 22, 5, False),
    ("Croquetas Senior Razas Grandes 10 kg", "Alimentos",
     "Alimento para perros mayores de 7 años, con condroitina y glucosamina.",
     "1150.00", 12, 3, False),

    # ---------------------------- Accesorios ----------------------------
    ("Collar Ajustable de Nylon Mediano", "Accesorios",
     "Collar resistente con hebilla de seguridad y placa para identificación.",
     "120.00", 35, 8, False),
    ("Correa Retractil 5 metros", "Accesorios",
     "Correa extensible con freno y bloqueo, para perros de hasta 25 kg.",
     "349.00", 20, 5, False),
    ("Plato Doble de Acero Inoxidable", "Accesorios",
     "Comedero y bebedero en una base antiderrapante.",
     "189.00", 28, 6, False),
    ("Cama Acolchada para Perro Mediano", "Accesorios",
     "Cama lavable con relleno de fibra y funda removible.",
     "649.00", 10, 3, False),
    ("Transportadora Rígida Talla M", "Accesorios",
     "Transportadora con ventilacion y puerta metalica, apta para viajes.",
     "890.00", 2, 3, False),
    ("Arnes Antijalones Talla L", "Accesorios",
     "Arnes acolchado con tiras reflejantes para paseos nocturnos.",
     "399.00", 15, 4, False),
    ("Rascador para Gato 60 cm", "Accesorios",
     "Poste forrado de sisal con plataforma superior y juguete colgante.",
     "575.00", 9, 3, False),

    # ---------------------------- Juguetes ----------------------------
    ("Pelota de Hule Resistente", "Juguetes",
     "Pelota rebotable de hule natural, resiste mordidas fuertes.",
     "89.00", 50, 10, False),
    ("Hueso de Nylon Sabor Tocino", "Juguetes",
     "Hueso masticable que ayuda a limpiar los dientes.",
     "115.00", 32, 8, False),
    ("Ratón de Peluche con Catnip", "Juguetes",
     "Juguete de felpa relleno de hierba gatera.",
     "59.00", 45, 10, False),
    ("Cuerda Trenzada para Morder", "Juguetes",
     "Cuerda de algodon para juegos de jalar y cuidado dental.",
     "99.00", 38, 8, False),
    ("Varita con Plumas para Gato", "Juguetes",
     "Caña de juego con plumas naturales y cascabel.",
     "75.00", 40, 10, False),
    ("Dispensador de Premios Interactivo", "Juguetes",
     "Juguete que libera croquetas poco a poco y estimula la mente del perro.",
     "259.00", 14, 4, False),

    # ---------------------------- Medicamentos ----------------------------
    ("Desparasitante Interno para Perro (tabletas)", "Medicamentos",
     "Tabletas de amplio espectro contra parásitos intestinales. Caja con 4 piezas.",
     "145.00", 30, 8, False),
    ("Antipulgas Pipeta para Perro 10-25 kg", "Medicamentos",
     "Pipeta de aplicación tópica con proteccion de hasta 30 días.",
     "230.00", 25, 6, False),
    ("Antipulgas Pipeta para Gato", "Medicamentos",
     "Pipeta tópica contra pulgas y garrapatas para gatos adultos.",
     "198.00", 22, 6, False),
    ("Amoxicilina Veterinaria 500 mg", "Medicamentos",
     "Antibiotico de amplio espectro. Venta exclusiva con receta del médico veterinario.",
     "320.00", 12, 4, True),
    ("Meloxicam Veterinario Antiinflamatorio", "Medicamentos",
     "Antiinflamatorio no esteroideo. Venta exclusiva con receta del médico veterinario.",
     "275.00", 10, 4, True),
    ("Suplemento Multivitamínico", "Medicamentos",
     "Vitaminas y minerales en tabletas para perros y gatos de todas las edades.",
     "180.00", 20, 5, False),
    ("Gotas Óticas Antibioticas", "Medicamentos",
     "Tratamiento de otitis externa. Venta exclusiva con receta del médico veterinario.",
     "165.00", 3, 4, True),
    ("Suero Oral Veterinario 500 ml", "Medicamentos",
     "Solución rehidratante para episodios de diarrea o vómito.",
     "85.00", 26, 6, False),

    # ---------------------------- Higiene ----------------------------
    ("Shampoo Antipulgas 500 ml", "Higiene",
     "Shampoo medicado que elimina pulgas y deja el pelo suave.",
     "135.00", 30, 8, False),
    ("Shampoo Hipoalergénico 500 ml", "Higiene",
     "Fórmula suave para mascotas con piel sensible.",
     "155.00", 24, 6, False),
    ("Arena Aglutinante para Gato 5 kg", "Higiene",
     "Arena de bentonita con control de olores por 15 días.",
     "189.00", 35, 8, False),
    ("Toallitas Humedas para Mascota 100 piezas", "Higiene",
     "Toallitas sin alcohol para limpiar patas, cara y pelaje.",
     "89.00", 40, 10, False),
    ("Cepillo Quitapelo Doble Cara", "Higiene",
     "Cepillo con cerdas finas y pines de acero para desenredar.",
     "145.00", 18, 5, False),
    ("Cortauñas para Mascota", "Higiene",
     "Cortauñas con tope de seguridad y mango antiderrapante.",
     "99.00", 20, 5, False),
    ("Pañales Desechables Talla M 12 piezas", "Higiene",
     "Pañales absorbentes para mascotas en recuperacion o adultos mayores.",
     "175.00", 16, 4, False),
]

# (nombre, descripción, duracion_min, precio)
SERVICIOS = [
    ("Consulta general",
     "Revisión clínica completa: peso, temperatura, piel, oídos, ojos y dentadura.",
     30, "350.00"),
    ("Vacunación",
     "Aplicación de vacunas según el esquema y la edad de la mascota.",
     30, "420.00"),
    ("Desparasitación",
     "Tratamiento interno y externo contra parásitos, con control de peso.",
     30, "280.00"),
    ("Estética",
     "Baño, corte de pelo, corte de unas y limpieza de oídos.",
     60, "450.00"),
]

# (correo, nombre, apellido, teléfono, rol)
USUARIOS = [
    ("cliente@petshop.com", "Laura", "Mendoza", "7221110001", Usuario.Rol.CLIENTE),
    ("admin@petshop.com", "Estrella", "De la Rosa", "7221110002", Usuario.Rol.ADMINISTRADOR),
    ("empleado@petshop.com", "Aldo", "Ugalde", "7221110003", Usuario.Rol.EMPLEADO),
    ("repartidor@petshop.com", "Miguel", "Torres", "7221110004", Usuario.Rol.REPARTIDOR),
    ("soporte@petshop.com", "Karla", "Jiménez", "7221110005", Usuario.Rol.SOPORTE),
    ("veterinario@petshop.com", "Ricardo", "Salas", "7221110006", Usuario.Rol.VETERINARIO),
]


class Command(BaseCommand):
    """Carga las categorías, los artículos, los servicios y los usuarios de prueba."""

    help = "Carga los datos iniciales de PetShop (categorías, artículos, servicios y usuarios)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reiniciar",
            action="store_true",
            help="Borra los artículos, las categorías y los servicios antes de cargarlos.",
        )
        parser.add_argument(
            "--sin-imagenes",
            action="store_true",
            dest="sin_imagenes",
            help="No dibuja las imágenes de los artículos.",
        )

    @transaction.atomic
    def handle(self, *args, **opciones):
        if opciones["reiniciar"]:
            self.stdout.write("Borrando los datos anteriores...")
            try:
                Producto.objects.all().delete()
                Categoria.objects.all().delete()
                ServicioVeterinario.objects.all().delete()
            except ProtectedError as error:
                # Pasa cuando ya se hicieron compras: los artículos
                # vendidos no se borran a propósito, para no dejar los
                # pedidos anteriores sin su contenido.
                raise CommandError(
                    "No se puede reiniciar: ya hay pedidos o citas que usan "
                    "estos artículos o servicios, y borrarlos dejaría esos "
                    "registros incompletos.\n"
                    "  - Para volver a cargar sin borrar, ejecuta el comando "
                    "sin --reiniciar.\n"
                    "  - Para empezar de cero de verdad, vacía la base de datos "
                    "y vuelve a ejecutar migrate."
                ) from error

        categorias = self._cargar_categorias()
        self._cargar_productos(categorias)
        self._cargar_servicios()
        self._cargar_usuarios()

        if not opciones["sin_imagenes"]:
            self._cargar_imagenes(opciones["reiniciar"])

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Datos iniciales cargados correctamente."))
        self.stdout.write(
            f"  Categorías: {Categoria.objects.count()}  |  "
            f"Artículos: {Producto.objects.count()}  |  "
            f"Servicios: {ServicioVeterinario.objects.count()}  |  "
            f"Usuarios: {Usuario.objects.count()}"
        )
        self.stdout.write("")
        self.stdout.write("  Todas las cuentas de prueba usan la contraseña: " + PASSWORD_DE_PRUEBA)

    # --------------------------------------------------------------
    # Pasos de la carga
    # --------------------------------------------------------------

    def _cargar_imagenes(self, rehacer):
        """
        Pone la imagen de cada artículo.

        Si la carpeta con las fotografías del equipo está en su sitio, se
        usan esas. Si no está, se dibujan con figuras y colores, para que
        el catálogo nunca se quede sin imágenes.
        """
        salida = StringIO()
        carpeta = Path(settings.BASE_DIR) / CARPETA_DE_FOTOS

        if carpeta.is_dir() and any(carpeta.iterdir()):
            call_command(
                "importar_imagenes", str(carpeta), forzar=rehacer, stdout=salida
            )
            origen = f"fotografías de {CARPETA_DE_FOTOS}/"
        else:
            call_command("generar_imagenes", rehacer=rehacer, stdout=salida)
            origen = "dibujos generados"

        con_imagen = Producto.objects.exclude(imagen="").count()
        self.stdout.write(
            f"Imágenes de los artículos: {con_imagen} de {Producto.objects.count()} "
            f"({origen})."
        )

    def _cargar_categorias(self):
        """Crea las 5 categorías del sistema y devuelve un diccionario."""
        categorias = {}
        nuevas = 0
        for nombre in CATEGORIAS:
            categoria, creada = Categoria.objects.get_or_create(nombre=nombre)
            categorias[nombre] = categoria
            nuevas += 1 if creada else 0
        self.stdout.write(f"Categorías: {nuevas} nuevas, {len(CATEGORIAS) - nuevas} ya existían.")
        return categorias

    def _cargar_productos(self, categorias):
        """Crea los artículos de la tienda sin duplicar los que ya están."""
        nuevos = 0
        for nombre, categoria, descripcion, precio, stock, minimo, receta in PRODUCTOS:
            _, creado = Producto.objects.get_or_create(
                nombre=nombre,
                defaults={
                    "categoria": categorias[categoria],
                    "descripcion": descripcion,
                    "precio": Decimal(precio),
                    "stock": stock,
                    "stock_minimo": minimo,
                    "requiere_receta": receta,
                    "activo": True,
                },
            )
            nuevos += 1 if creado else 0

        con_receta = Producto.objects.filter(requiere_receta=True).count()
        medicamentos = Producto.objects.filter(categoria__nombre="Medicamentos").count()
        self.stdout.write(
            f"Artículos: {nuevos} nuevos, {len(PRODUCTOS) - nuevos} ya existían "
            f"({medicamentos} medicamentos, {con_receta} exigen receta)."
        )

    def _cargar_servicios(self):
        """Crea los 4 servicios que ofrece la veterinaria."""
        nuevos = 0
        for nombre, descripcion, duracion, precio in SERVICIOS:
            _, creado = ServicioVeterinario.objects.get_or_create(
                nombre=nombre,
                defaults={
                    "descripcion": descripcion,
                    "duracion_min": duracion,
                    "precio": Decimal(precio),
                    "activo": True,
                },
            )
            nuevos += 1 if creado else 0
        self.stdout.write(
            f"Servicios veterinarios: {nuevos} nuevos, {len(SERVICIOS) - nuevos} ya existían."
        )

    def _cargar_usuarios(self):
        """Crea un usuario de prueba por cada uno de los 6 roles."""
        nuevos = 0
        for correo, nombre, apellido, telefono, rol in USUARIOS:
            if Usuario.objects.filter(correo=correo).exists():
                continue
            Usuario.objects.create_user(
                correo=correo,
                password=PASSWORD_DE_PRUEBA,
                first_name=nombre,
                last_name=apellido,
                telefono=telefono,
                rol=rol,
            )
            nuevos += 1
        self.stdout.write(
            f"Usuarios de prueba: {nuevos} nuevos, {len(USUARIOS) - nuevos} ya existían."
        )
