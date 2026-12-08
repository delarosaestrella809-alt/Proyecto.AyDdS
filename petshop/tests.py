"""
Pruebas de las páginas informativas del sitio.

Comprueban que «Sobre PetShop» sea pública de verdad: que se abra sin
iniciar sesión, que traiga la misión y la visión, y que el enlace del pie
de página esté a la vista de los visitantes desde el catálogo.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from usuarios.models import Usuario

UsuarioModelo = get_user_model()


class SobrePetShopTests(TestCase):
    """Página pública «Sobre PetShop»."""

    def test_se_abre_sin_iniciar_sesion(self):
        """Un visitante sin cuenta puede entrar directamente."""
        respuesta = self.client.get(reverse("sobre"))

        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "sobre.html")
        self.assertContains(respuesta, "Sobre PetShop")

    def test_muestra_la_mision_y_la_vision(self):
        """Las dos secciones aparecen con sus textos."""
        respuesta = self.client.get(reverse("sobre"))

        self.assertContains(respuesta, "Misión")
        self.assertContains(respuesta, "Visión")
        self.assertContains(
            respuesta,
            "Proveer artículos de calidad y servicios veterinarios integrales",
        )
        self.assertContains(
            respuesta,
            "Consolidarnos como la tienda y clínica veterinaria de referencia",
        )

    def test_el_catalogo_enlaza_a_la_pagina_sin_sesion(self):
        """Desde el catálogo, un visitante ve el enlace en el pie de página."""
        respuesta = self.client.get(reverse("catalogo:lista"))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, reverse("sobre"))
        self.assertContains(respuesta, "Sobre PetShop")

    def test_tambien_la_ven_los_usuarios_con_sesion(self):
        """El enlace no se esconde al iniciar sesión."""
        cliente = UsuarioModelo.objects.create_user(
            correo="visitante@prueba.com",
            password="Mascota2026",
            first_name="Ana",
            last_name="De Prueba",
            telefono="7221234567",
            rol=Usuario.Rol.CLIENTE,
        )
        self.client.force_login(cliente)

        respuesta = self.client.get(reverse("catalogo:lista"))
        self.assertContains(respuesta, reverse("sobre"))

        pagina = self.client.get(reverse("sobre"))
        self.assertEqual(pagina.status_code, 200)

    def test_abre_con_la_bienvenida(self):
        """El visitante entra y lo primero que ve es la bienvenida."""
        respuesta = self.client.get(reverse("sobre"))
        self.assertContains(respuesta, "Bienvenidos a PetShop")

    def test_dice_que_servicios_hay_y_el_horario(self):
        """Los cuatro servicios y el horario de atención están a la vista."""
        respuesta = self.client.get(reverse("sobre"))

        self.assertContains(respuesta, "Alimento y accesorios")
        self.assertContains(respuesta, "Farmacia veterinaria")
        self.assertContains(respuesta, "Consulta veterinaria")
        self.assertContains(respuesta, "Entrega a domicilio")
        self.assertContains(respuesta, "7:00 a.m. a 8:00 p.m.")

    def test_trae_el_whatsapp_de_la_tienda(self):
        """El botón de WhatsApp abre la conversación con el número correcto."""
        respuesta = self.client.get(reverse("sobre"))

        self.assertContains(respuesta, "bi-whatsapp")
        self.assertContains(respuesta, "https://wa.me/525522416587")
        self.assertContains(respuesta, "55 2241 6587")

    def test_trae_la_direccion_de_la_tienda(self):
        """La ubicación aparece con su calle, colonia y código postal."""
        respuesta = self.client.get(reverse("sobre"))

        self.assertContains(respuesta, "Av. Universidad 1200")
        self.assertContains(respuesta, "Benito Juárez")
        self.assertContains(respuesta, "Ciudad de México")

    def test_la_mision_y_la_vision_van_sobre_la_fotografia(self):
        """La sección de misión y visión usa la imagen de fondo."""
        respuesta = self.client.get(reverse("sobre"))

        self.assertContains(respuesta, "seccion-con-fondo")
        self.assertContains(respuesta, "img/fondo-petshop.jpg")
