"""
Comando: python manage.py generar_imagenes

Dibuja una imagen para cada artículo del catálogo y se la asigna.

Las imágenes se generan aquí mismo con Pillow, a partir de figuras
sencillas y de los colores de cada categoría. No se descarga nada de
internet: así el proyecto no depende de archivos ajenos ni de fotografías
con derechos de autor de terceros, y cualquiera puede volver a generarlas
con un solo comando.

Con --rehacer vuelve a dibujar también las que ya tenían imagen.
"""

from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils.text import slugify
from PIL import Image, ImageDraw, ImageFont

from catalogo.models import Producto

# Tamaño de cada imagen, en pixeles
ANCHO, ALTO = 800, 640

# Carpeta dentro de media/ donde se guardan
CARPETA = "productos"

# Colores de cada categoría: (fondo, figura, acento)
PALETA = {
    "Alimentos": ((255, 243, 224), (245, 158, 11), (180, 83, 9)),
    "Accesorios": ((224, 242, 254), (14, 165, 233), (3, 105, 161)),
    "Juguetes": ((220, 252, 231), (34, 197, 94), (21, 128, 61)),
    "Medicamentos": ((254, 226, 226), (239, 68, 68), (153, 27, 27)),
    "Higiene": ((224, 247, 250), (6, 182, 212), (14, 116, 144)),
}
PALETA_POR_OMISION = ((243, 244, 246), (107, 114, 128), (55, 65, 81))

# Fuentes de Windows; si no están, Pillow usa la suya
FUENTES = [
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def cargar_fuente(tamano):
    """Devuelve una fuente del sistema, o la de Pillow si no hay ninguna."""
    for ruta in FUENTES:
        if Path(ruta).exists():
            return ImageFont.truetype(ruta, tamano)
    return ImageFont.load_default(tamano)


# ==================================================================
# Figuras, una por categoría
# ==================================================================

def dibujar_plato(lienzo, cx, cy, color, acento):
    """Un plato de comida con croquetas: categoría Alimentos."""
    lienzo.ellipse([cx - 150, cy + 10, cx + 150, cy + 110], fill=acento)
    lienzo.ellipse([cx - 150, cy - 40, cx + 150, cy + 70], fill=color)
    lienzo.ellipse([cx - 110, cy - 20, cx + 110, cy + 45], fill=(255, 255, 255))
    for posicion in (-70, -25, 20, 65):
        lienzo.ellipse(
            [cx + posicion - 18, cy - 10, cx + posicion + 18, cy + 26], fill=acento
        )


def dibujar_collar(lienzo, cx, cy, color, acento):
    """Un collar con su placa: categoría Accesorios."""
    lienzo.ellipse([cx - 120, cy - 120, cx + 120, cy + 120], outline=color, width=34)
    lienzo.ellipse([cx - 28, cy + 92, cx + 28, cy + 150], fill=acento)
    lienzo.ellipse([cx - 10, cy + 76, cx + 10, cy + 100], fill=color)


def dibujar_pelota(lienzo, cx, cy, color, acento):
    """Una pelota a rayas: categoría Juguetes."""
    lienzo.ellipse([cx - 130, cy - 130, cx + 130, cy + 130], fill=color)
    lienzo.chord([cx - 130, cy - 130, cx + 130, cy + 130], 200, 340, fill=acento)
    lienzo.ellipse([cx - 60, cy - 100, cx - 10, cy - 50], fill=(255, 255, 255))


def dibujar_medicamento(lienzo, cx, cy, color, acento):
    """Un frasco con una cruz: categoría Medicamentos."""
    lienzo.rounded_rectangle(
        [cx - 85, cy - 110, cx + 85, cy + 130], radius=26, fill=color
    )
    lienzo.rounded_rectangle(
        [cx - 50, cy - 150, cx + 50, cy - 100], radius=14, fill=acento
    )
    lienzo.rectangle([cx - 18, cy - 40, cx + 18, cy + 70], fill=(255, 255, 255))
    lienzo.rectangle([cx - 55, cy - 3, cx + 55, cy + 33], fill=(255, 255, 255))


def dibujar_gota(lienzo, cx, cy, color, acento):
    """Una gota con burbujas: categoría Higiene."""
    lienzo.ellipse([cx - 110, cy - 50, cx + 110, cy + 140], fill=color)
    lienzo.polygon([(cx, cy - 160), (cx - 95, cy + 20), (cx + 95, cy + 20)], fill=color)
    lienzo.ellipse([cx - 60, cy - 10, cx - 10, cy + 40], fill=(255, 255, 255))
    lienzo.ellipse([cx + 90, cy - 120, cx + 140, cy - 70], fill=acento)
    lienzo.ellipse([cx - 150, cy - 90, cx - 115, cy - 55], fill=acento)


FIGURAS = {
    "Alimentos": dibujar_plato,
    "Accesorios": dibujar_collar,
    "Juguetes": dibujar_pelota,
    "Medicamentos": dibujar_medicamento,
    "Higiene": dibujar_gota,
}


def dibujar_huella(lienzo, cx, cy, color):
    """Una huella de mascota, que se usa cuando la categoría no tiene figura."""
    lienzo.ellipse([cx - 55, cy - 20, cx + 55, cy + 80], fill=color)
    for posicion, altura in ((-70, -70), (-25, -95), (25, -95), (70, -70)):
        lienzo.ellipse(
            [cx + posicion - 22, cy + altura - 22, cx + posicion + 22, cy + altura + 22],
            fill=color,
        )


# ==================================================================
# Armado de la imagen
# ==================================================================

def tamano_del_nombre(texto):
    """Elige el tamaño de letra según lo largo que sea el nombre."""
    if len(texto) <= 22:
        return 46
    if len(texto) <= 40:
        return 38
    return 32


def partir_en_renglones(texto, fuente, ancho_maximo, lienzo):
    """Corta el texto en renglones que quepan en el ancho indicado."""
    palabras = texto.split()
    renglones = []
    actual = ""

    for palabra in palabras:
        prueba = f"{actual} {palabra}".strip()
        if lienzo.textlength(prueba, font=fuente) <= ancho_maximo:
            actual = prueba
        else:
            if actual:
                renglones.append(actual)
            actual = palabra
    if actual:
        renglones.append(actual)

    return renglones[:3]


def dibujar_producto(producto):
    """Devuelve la imagen del artículo, lista para guardarse."""
    categoria = producto.categoria.nombre
    fondo, color, acento = PALETA.get(categoria, PALETA_POR_OMISION)

    imagen = Image.new("RGB", (ANCHO, ALTO), fondo)
    lienzo = ImageDraw.Draw(imagen)

    # Tarjeta blanca de fondo, para que la figura resalte
    lienzo.rounded_rectangle([40, 40, ANCHO - 40, ALTO - 40], radius=40, fill=(255, 255, 255))

    # Marca de la tienda, discreta, arriba a la izquierda
    fuente_marca = cargar_fuente(24)
    lienzo.text((72, 70), "PetShop", font=fuente_marca, fill=color)

    # Etiqueta de la categoría, arriba al centro
    fuente_categoria = cargar_fuente(28)
    ancho_etiqueta = lienzo.textlength(categoria.upper(), font=fuente_categoria)
    lienzo.rounded_rectangle(
        [
            (ANCHO - ancho_etiqueta) / 2 - 22,
            58,
            (ANCHO + ancho_etiqueta) / 2 + 22,
            108,
        ],
        radius=25,
        fill=fondo,
    )
    lienzo.text(
        ((ANCHO - ancho_etiqueta) / 2, 70),
        categoria.upper(),
        font=fuente_categoria,
        fill=acento,
    )

    # La figura de la categoría, al centro
    figura = FIGURAS.get(categoria)
    if figura:
        figura(lienzo, ANCHO // 2, 270, color, acento)
    else:
        dibujar_huella(lienzo, ANCHO // 2, 270, color)

    # Nombre del artículo, pegado abajo y en hasta tres renglones
    fuente_nombre = cargar_fuente(tamano_del_nombre(producto.nombre))
    renglones = partir_en_renglones(producto.nombre, fuente_nombre, ANCHO - 160, lienzo)

    alto_renglon = fuente_nombre.size + 12
    inicio = ALTO - 85 - (len(renglones) - 1) * alto_renglon
    for numero, renglon in enumerate(renglones):
        ancho_renglon = lienzo.textlength(renglon, font=fuente_nombre)
        lienzo.text(
            ((ANCHO - ancho_renglon) / 2, inicio + numero * alto_renglon),
            renglon,
            font=fuente_nombre,
            fill=(31, 41, 55),
        )

    return imagen


class Command(BaseCommand):
    """Genera las imágenes de los artículos del catálogo."""

    help = "Dibuja y asigna una imagen a cada artículo del catálogo."

    def add_arguments(self, parser):
        parser.add_argument(
            "--rehacer",
            action="store_true",
            help="Vuelve a dibujar también los artículos que ya tienen imagen.",
        )

    def handle(self, *args, **opciones):
        destino = Path(settings.MEDIA_ROOT) / CARPETA
        destino.mkdir(parents=True, exist_ok=True)

        productos = Producto.objects.select_related("categoria").all()
        if not opciones["rehacer"]:
            productos = productos.filter(imagen="")

        if not productos:
            self.stdout.write(
                self.style.WARNING(
                    "Todos los artículos ya tienen imagen. Usa --rehacer para dibujarlas otra vez."
                )
            )
            return

        generadas = 0
        for producto in productos:
            imagen = dibujar_producto(producto)

            nombre = f"{slugify(producto.nombre)}.png"
            buffer = BytesIO()
            imagen.save(buffer, format="PNG", optimize=True)
            (destino / nombre).write_bytes(buffer.getvalue())

            producto.imagen = f"{CARPETA}/{nombre}"
            producto.save(update_fields=["imagen"])
            generadas += 1

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(f"Se generaron {generadas} imágenes en media/{CARPETA}/.")
        )
        self.stdout.write(
            f"  Artículos con imagen: {Producto.objects.exclude(imagen='').count()} "
            f"de {Producto.objects.count()}"
        )
