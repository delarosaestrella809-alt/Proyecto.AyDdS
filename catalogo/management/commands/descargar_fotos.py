"""
Comando: python manage.py descargar_fotos

Descarga de Pexels una fotografía para cada artículo del catálogo.

Pexels es un banco de imágenes gratuitas cuya licencia permite usarlas sin
pedir permiso ni dar crédito, también en trabajos escolares. Hace falta
una clave gratuita, que se saca en https://www.pexels.com/api/ y se
guarda en el archivo .env:

    PEXELS_API_KEY=la-clave-que-te-dieron

Las fotos se descargan a una carpeta aparte para poder revisarlas antes de
meterlas al catálogo. Para asignarlas se usa el otro comando:

    python manage.py importar_imagenes fotos --forzar

Con --revisar no descarga nada: solo enseña qué foto saldría para cada
artículo, con su autor.
"""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils.text import slugify

from catalogo.models import Producto

API = "https://api.pexels.com/v1/search"
AGENTE = "PetShopSchoolProject/1.0"

# Qué buscar para cada artículo. La clave es el nombre del artículo tal
# como está en la base; el valor, los términos en inglés que mejor
# describen la fotografía que queremos.
BUSQUEDAS = {
    "Croquetas Adulto Razas Pequeñas 2 kg": "dog food bowl kibble",
    "Croquetas Cachorro Pollo y Arroz 4 kg": "puppy food bowl",
    "Alimento Húmedo para Gato Atún 85 g": "cat food can",
    "Croquetas Gato Adulto Salmón 3 kg": "cat food bowl",
    "Alimento para Conejo Pellets 1 kg": "rabbit food pellets",
    "Premios Masticables para Perro 250 g": "dog treats biscuits",
    "Alimento para Peces en Hojuelas 50 g": "fish food aquarium",
    "Croquetas Senior Razas Grandes 10 kg": "dog food bag",
    "Collar Ajustable de Nylon Mediano": "dog collar",
    "Correa Retráctil 5 metros": "dog leash",
    "Plato Doble de Acero Inoxidable": "pet food bowl",
    "Cama Acolchada para Perro Mediano": "dog bed",
    "Transportadora Rígida Talla M": "pet carrier",
    "Arnés Antijalones Talla L": "dog harness",
    "Rascador para Gato 60 cm": "cat scratching post",
    "Pelota de Hule Resistente": "dog ball toy",
    "Hueso de Nylon Sabor Tocino": "dog chew toy",
    "Ratón de Peluche con Catnip": "cat toy",
    "Cuerda Trenzada para Morder": "dog rope toy",
    "Varita con Plumas para Gato": "cat feather toy",
    "Dispensador de Premios Interactivo": "dog puzzle toy",
    "Desparasitante Interno para Perro (tabletas)": "pills tablets",
    "Antipulgas Pipeta para Perro 10-25 kg": "veterinary medicine dog",
    "Antipulgas Pipeta para Gato": "veterinary medicine cat",
    "Amoxicilina Veterinaria 500 mg": "antibiotic capsules",
    "Meloxicam Veterinario Antiinflamatorio": "medicine tablets",
    "Suplemento Multivitamínico": "vitamin supplement",
    "Gotas Óticas Antibióticas": "medicine dropper bottle",
    "Suero Oral Veterinario 500 ml": "medicine bottle liquid",
    "Shampoo Antipulgas 500 ml": "pet shampoo bottle",
    "Shampoo Hipoalergénico 500 ml": "shampoo bottle",
    "Arena Aglutinante para Gato 5 kg": "cat litter",
    "Toallitas Húmedas para Mascota 100 piezas": "wet wipes",
    "Cepillo Quitapelo Doble Cara": "pet grooming brush",
    "Cortaúñas para Mascota": "pet nail clipper grooming",
    "Pañales Desechables Talla M 12 piezas": "pet diaper",
}

# Si el nombre del artículo no está en la lista, se busca por su categoría
POR_CATEGORIA = {
    "Alimentos": "pet food",
    "Accesorios": "pet accessories",
    "Juguetes": "pet toy",
    "Medicamentos": "veterinary medicine",
    "Higiene": "pet grooming",
}


class Command(BaseCommand):
    """Descarga de Pexels las fotos de los artículos del catálogo."""

    help = "Descarga una fotografía por artículo desde Pexels (necesita PEXELS_API_KEY)."

    def add_arguments(self, parser):
        parser.add_argument(
            "carpeta",
            nargs="?",
            default="fotos",
            help="Carpeta donde se guardan las fotos (por omisión: fotos).",
        )
        parser.add_argument(
            "--revisar",
            action="store_true",
            help="No descarga: solo enseña qué foto saldría para cada artículo.",
        )

    def handle(self, *args, **opciones):
        clave = (os.getenv("PEXELS_API_KEY") or "").strip()
        if not clave:
            raise CommandError(
                "Falta la clave de Pexels.\n"
                "  1. Sácala gratis en https://www.pexels.com/api/\n"
                "  2. Escríbela en el archivo .env:  PEXELS_API_KEY=tu-clave\n"
                "  3. Vuelve a ejecutar este comando."
            )

        self.clave = clave
        destino = Path(opciones["carpeta"])
        if not opciones["revisar"]:
            destino.mkdir(parents=True, exist_ok=True)

        productos = Producto.objects.select_related("categoria").order_by(
            "categoria__nombre", "nombre"
        )

        encontradas = 0
        sin_foto = []

        for producto in productos:
            busqueda = BUSQUEDAS.get(
                producto.nombre,
                POR_CATEGORIA.get(producto.categoria.nombre, "pet shop"),
            )

            try:
                foto = self.buscar(busqueda)
            except Exception as error:  # noqa: BLE001
                self.stdout.write(self.style.ERROR(f"  [FALLA] {producto.nombre}: {error}"))
                sin_foto.append(producto.nombre)
                continue

            if not foto:
                self.stdout.write(
                    self.style.WARNING(f"  [VACÍO] {producto.nombre} («{busqueda}»)")
                )
                sin_foto.append(producto.nombre)
                continue

            etiqueta = f"{producto.nombre[:38]:<38}"
            if opciones["revisar"]:
                self.stdout.write(f"  {etiqueta} {foto['autor']} — {busqueda}")
                encontradas += 1
            else:
                archivo = destino / f"{slugify(producto.nombre)}.jpg"
                try:
                    archivo.write_bytes(self.bajar(foto["url"]))
                except Exception as error:  # noqa: BLE001
                    self.stdout.write(self.style.ERROR(f"  [FALLA] {producto.nombre}: {error}"))
                    sin_foto.append(producto.nombre)
                    continue
                self.stdout.write(f"  {etiqueta} {foto['autor']}")
                encontradas += 1

            time.sleep(0.4)

        self.resumen(encontradas, sin_foto, destino, opciones["revisar"])

    # --------------------------------------------------------------

    def buscar(self, terminos):
        """Pide a Pexels la mejor foto para esos términos."""
        url = API + "?" + urllib.parse.urlencode(
            {"query": terminos, "per_page": 1, "orientation": "landscape"}
        )
        peticion = urllib.request.Request(
            url, headers={"Authorization": self.clave, "User-Agent": AGENTE}
        )

        try:
            with urllib.request.urlopen(peticion, timeout=40) as respuesta:
                datos = json.loads(respuesta.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise CommandError(
                    "Pexels rechazó la clave. Revisa que la copiaste completa en el .env."
                ) from error
            raise

        fotos = datos.get("photos") or []
        if not fotos:
            return None

        foto = fotos[0]
        fuentes = foto.get("src") or {}
        return {
            "url": fuentes.get("large") or fuentes.get("original"),
            "autor": foto.get("photographer") or "(sin autor)",
            "pagina": foto.get("url") or "",
        }

    def bajar(self, url):
        """Descarga el archivo de la foto."""
        peticion = urllib.request.Request(url, headers={"User-Agent": AGENTE})
        with urllib.request.urlopen(peticion, timeout=90) as respuesta:
            return respuesta.read()

    def resumen(self, encontradas, sin_foto, destino, solo_revisar):
        """Cierra diciendo qué sigue."""
        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                f"{encontradas} fotos {'encontradas' if solo_revisar else 'descargadas'}."
            )
        )

        if sin_foto:
            self.stdout.write("")
            self.stdout.write("Sin foto:")
            for nombre in sin_foto:
                self.stdout.write(f"  - {nombre}")

        if not solo_revisar and encontradas:
            self.stdout.write("")
            self.stdout.write("Revísalas y, cuando te gusten, asígnalas con:")
            self.stdout.write(f"  python manage.py importar_imagenes {destino} --forzar")
