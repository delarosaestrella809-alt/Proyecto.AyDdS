"""
Comando: python manage.py importar_imagenes <carpeta>

Toma las fotos de una carpeta y se las asigna a los artículos del
catálogo. Sirve para sustituir las imágenes dibujadas por fotografías
reales.

Cómo se decide a qué artículo va cada archivo, en este orden:

1. Si el nombre del archivo es el número del artículo (12.jpg).
2. Si coincide con el nombre del artículo (croquetas-adulto-...jpg).
3. Si se parece al nombre del artículo (se comparan las palabras).
4. Si es el nombre de una categoría (alimentos.jpg), se usa para todos
   los artículos de esa categoría que todavía no tengan foto.

Para saber qué nombre ponerle a cada archivo:

    python manage.py importar_imagenes --listar

Todas las fotos se vuelven a guardar con Pillow, con el mismo tamaño y
sobre fondo blanco, para que el catálogo se vea parejo.
"""

import difflib
import re
import unicodedata
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils.text import slugify
from PIL import Image, ImageOps

from catalogo.models import Categoria, Producto

# Mismo tamaño que las imágenes dibujadas, para que todo combine
ANCHO, ALTO = 800, 640

CARPETA = "productos"

EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".avif", ".gif"}

# Debajo de este parecido ya no se considera que el archivo sea del artículo
PARECIDO_MINIMO = 0.45

# Palabras que no ayudan a distinguir un artículo de otro
VACIAS = {
    "de", "la", "el", "los", "las", "para", "con", "y", "a", "en", "del",
    "al", "por", "un", "una", "kg", "g", "ml", "cm", "mg", "piezas", "pzas",
    "talla", "m", "l", "s", "xl",
}


def separar_pegadas(texto):
    """
    Separa las palabras que vienen pegadas en el nombre del archivo.

    «CroquetasGatoAdultoSalmon3Kg» se convierte en
    «Croquetas Gato Adulto Salmon 3 Kg», que ya se puede comparar con el
    nombre del artículo.
    """
    texto = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", texto)
    texto = re.sub(r"(?<=[A-Za-z])(?=\d)", " ", texto)
    texto = re.sub(r"(?<=\d)(?=[A-Za-z])", " ", texto)
    return texto


def normalizar(texto):
    """Pasa el texto a minúsculas, sin acentos, sin signos y sin pegotes."""
    limpio = unicodedata.normalize("NFKD", separar_pegadas(texto))
    limpio = "".join(c for c in limpio if not unicodedata.combining(c))
    return slugify(limpio).replace("-", " ")


def palabras_utiles(texto):
    """Conjunto de palabras del texto que sirven para comparar."""
    return {p for p in normalizar(texto).split() if p not in VACIAS and len(p) > 2}


def parecido(nombre_archivo, nombre_producto):
    """
    Qué tanto se parecen dos nombres, de 0 a 1.

    Se mezclan dos medidas, porque los nombres de archivo suelen venir
    abreviados y a veces con erratas:

    * cuántas palabras del archivo aparecen en el nombre del artículo;
    * qué tan parecidas son las dos cadenas letra por letra, que es lo
      que rescata «Creoquetas» frente a «Croquetas».
    """
    archivo = normalizar(nombre_archivo)
    producto = normalizar(nombre_producto)
    if not archivo or not producto:
        return 0.0

    del_archivo = palabras_utiles(nombre_archivo)
    del_producto = palabras_utiles(nombre_producto)
    por_palabras = (
        len(del_archivo & del_producto) / len(del_archivo) if del_archivo else 0.0
    )

    letra_a_letra = difflib.SequenceMatcher(None, archivo, producto).ratio()
    return max(por_palabras, letra_a_letra)


def preparar(ruta):
    """
    Abre la foto, la valida y la deja del tamaño del catálogo.

    Se vuelve a codificar con Pillow, así que el archivo que acaba en el
    proyecto lo genera Pillow y no se copia tal cual el que venía de
    fuera. La foto se encaja en el lienzo sin deformarse y lo que sobra
    se rellena de blanco.
    """
    with Image.open(ruta) as original:
        original.load()
        foto = ImageOps.exif_transpose(original).convert("RGB")

    # Se ajusta al lienzo. Las fotos chicas también se agrandan, pero no
    # más de dos veces y media, para que no se vean borrosas.
    cabe_ancho = (ANCHO - 40) / foto.width
    cabe_alto = (ALTO - 40) / foto.height
    escala = min(cabe_ancho, cabe_alto, 2.5)
    if escala != 1:
        foto = foto.resize(
            (max(1, round(foto.width * escala)), max(1, round(foto.height * escala))),
            Image.LANCZOS,
        )

    lienzo = Image.new("RGB", (ANCHO, ALTO), (255, 255, 255))
    lienzo.paste(
        foto, ((ANCHO - foto.width) // 2, (ALTO - foto.height) // 2)
    )

    buffer = BytesIO()
    lienzo.save(buffer, format="JPEG", quality=88, optimize=True)
    return buffer.getvalue()


class Command(BaseCommand):
    """Importa fotografías reales para los artículos del catálogo."""

    help = "Asigna a cada artículo del catálogo una foto tomada de una carpeta."

    def add_arguments(self, parser):
        parser.add_argument(
            "carpeta",
            nargs="?",
            help="Carpeta donde están las fotos.",
        )
        parser.add_argument(
            "--listar",
            action="store_true",
            help="Solo enseña qué nombre debe llevar el archivo de cada artículo.",
        )
        parser.add_argument(
            "--forzar",
            action="store_true",
            help="Sustituye también las fotos de los artículos que ya tienen una.",
        )

    def handle(self, *args, **opciones):
        if opciones["listar"]:
            self.listar_nombres()
            return

        if not opciones["carpeta"]:
            raise CommandError(
                "Indica la carpeta con las fotos, por ejemplo:\n"
                "  python manage.py importar_imagenes fotos\n"
                "O usa --listar para ver qué nombre debe llevar cada archivo."
            )

        origen = Path(opciones["carpeta"]).expanduser()
        if not origen.is_dir():
            raise CommandError(f"No encontré la carpeta «{origen}».")

        archivos = sorted(
            r for r in origen.iterdir()
            if r.is_file() and r.suffix.lower() in EXTENSIONES
        )
        if not archivos:
            raise CommandError(
                f"En «{origen}» no hay imágenes. Se aceptan: "
                + ", ".join(sorted(EXTENSIONES))
            )

        destino = Path(settings.MEDIA_ROOT) / CARPETA
        destino.mkdir(parents=True, exist_ok=True)

        productos = list(Producto.objects.select_related("categoria"))
        categorias = {normalizar(c.nombre): c for c in Categoria.objects.all()}

        asignadas = 0
        sin_usar = []

        for archivo in archivos:
            objetivos = self.buscar_destino(
                archivo, productos, categorias, opciones["forzar"]
            )
            if not objetivos:
                sin_usar.append(archivo.name)
                continue

            try:
                contenido = preparar(archivo)
            except Exception as error:  # noqa: BLE001
                self.stdout.write(
                    self.style.ERROR(f"  [FALLA] {archivo.name}: no es una imagen válida ({error})")
                )
                continue

            for producto in objetivos:
                nombre = f"{slugify(producto.nombre)}.jpg"
                (destino / nombre).write_bytes(contenido)
                producto.imagen = f"{CARPETA}/{nombre}"
                producto.save(update_fields=["imagen"])
                asignadas += 1
                self.stdout.write(f"  {archivo.name:<40} -> {producto.nombre}")

        self.resumen(asignadas, sin_usar)

    # --------------------------------------------------------------

    def buscar_destino(self, archivo, productos, categorias, forzar):
        """Decide a qué artículos les toca esta foto."""
        base = archivo.stem

        def disponible(producto):
            return forzar or not producto.imagen

        # 1. El nombre del archivo es el número del artículo
        if base.isdigit():
            elegido = next((p for p in productos if p.pk == int(base)), None)
            return [elegido] if elegido and disponible(elegido) else []

        # 2. Coincide exactamente con el nombre del artículo
        exacto = next(
            (p for p in productos if slugify(p.nombre) == slugify(base)), None
        )
        if exacto:
            return [exacto] if disponible(exacto) else []

        # 3. Es el nombre de una categoría: vale para todos sus artículos
        categoria = categorias.get(normalizar(base))
        if categoria:
            return [
                p for p in productos
                if p.categoria_id == categoria.pk and disponible(p)
            ]

        # 4. Se parece al nombre de algún artículo
        candidatos = [
            (parecido(base, p.nombre), p) for p in productos if disponible(p)
        ]
        candidatos = [(puntos, p) for puntos, p in candidatos if puntos >= PARECIDO_MINIMO]
        if not candidatos:
            return []

        candidatos.sort(key=lambda par: par[0], reverse=True)
        return [candidatos[0][1]]

    def listar_nombres(self):
        """Enseña el nombre de archivo que espera cada artículo."""
        self.stdout.write("")
        self.stdout.write("Nombre que debe llevar el archivo de cada artículo:")
        self.stdout.write("")

        categoria_actual = None
        for producto in Producto.objects.select_related("categoria").order_by(
            "categoria__nombre", "nombre"
        ):
            if producto.categoria.nombre != categoria_actual:
                categoria_actual = producto.categoria.nombre
                self.stdout.write("")
                self.stdout.write(self.style.MIGRATE_HEADING(f"  {categoria_actual}"))
            self.stdout.write(f"    {slugify(producto.nombre)}.jpg")

        self.stdout.write("")
        self.stdout.write(
            "También puedes usar el nombre de la categoría (alimentos.jpg,"
        )
        self.stdout.write(
            "juguetes.jpg...) y esa foto se asigna a todos sus artículos."
        )
        self.stdout.write("")

    def resumen(self, asignadas, sin_usar):
        """Cierra con lo que se hizo y lo que quedó pendiente."""
        self.stdout.write("")
        if asignadas:
            self.stdout.write(
                self.style.SUCCESS(f"Se asignaron {asignadas} imágenes.")
            )
        else:
            self.stdout.write(
                self.style.WARNING("No se asignó ninguna imagen.")
            )

        if sin_usar:
            self.stdout.write("")
            self.stdout.write("Archivos que no supe a qué artículo poner:")
            for nombre in sin_usar:
                self.stdout.write(f"  - {nombre}")
            self.stdout.write(
                "  Renómbralos como indica «--listar», o usa --forzar si el"
            )
            self.stdout.write("  artículo ya tenía foto.")

        total = Producto.objects.count()
        con_foto = Producto.objects.exclude(imagen="").count()
        self.stdout.write("")
        self.stdout.write(f"Artículos con imagen: {con_foto} de {total}.")
