"""
Pruebas del módulo de soporte (RF-14).

Cubren los casos del plan de validación de la Fase 2 que corresponden a
esta parte: ticket creado y respondido, la devolución que Soporte aprueba
y el acceso de cada rol.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalogo.models import Categoria, Producto
from pedidos.models import Pedido
from usuarios.models import Direccion, Usuario

from .models import RespuestaTicket, Ticket

UsuarioModelo = get_user_model()
PASSWORD = "Mascota2026"


def crear_usuario(correo, rol=Usuario.Rol.CLIENTE, nombre="Persona"):
    """Ayuda: crea un usuario de prueba con el rol indicado."""
    return UsuarioModelo.objects.create_user(
        correo=correo,
        password=PASSWORD,
        first_name=nombre,
        last_name="De Prueba",
        telefono="7221234567",
        rol=rol,
    )


def crear_pedido(cliente, folio, estado=Pedido.Estado.ENTREGADO):
    """Ayuda: crea un pedido del cliente en el estado indicado."""
    categoria, _ = Categoria.objects.get_or_create(nombre="Higiene")
    producto, _ = Producto.objects.get_or_create(
        nombre="Shampoo de prueba",
        defaults={
            "categoria": categoria,
            "descripcion": "Artículo de prueba.",
            "precio": Decimal("135.00"),
            "stock": 10,
            "stock_minimo": 2,
        },
    )
    direccion = Direccion.objects.create(
        usuario=cliente,
        calle_numero="Calle 1",
        colonia="Centro",
        ciudad="Toluca",
        codigo_postal="50000",
    )
    pedido = Pedido.objects.create(
        folio=folio,
        cliente=cliente,
        direccion=direccion,
        total=Decimal("135.00"),
        estado=estado,
    )
    pedido.detalles.create(
        producto=producto, cantidad=1, precio_unitario=Decimal("135.00")
    )
    return pedido


# ==================================================================
# RF-14 Lado del cliente
# ==================================================================

class TicketClienteTests(TestCase):
    """El cliente levanta solicitudes y sigue la conversación."""

    def setUp(self):
        self.cliente = crear_usuario("cliente@prueba.com", nombre="Ana")
        self.otro = crear_usuario("otro@prueba.com", nombre="Luis")
        self.client.force_login(self.cliente)

    def test_el_cliente_crea_un_ticket(self):
        """Con los datos completos el ticket queda abierto y es suyo."""
        self.client.post(
            reverse("soporte:ayuda"),
            {
                "tipo": Ticket.Tipo.DUDA,
                "asunto": "¿Cuándo llega mi pedido?",
                "descripcion": "Hice un pedido ayer y quiero saber cuándo llega.",
            },
        )

        ticket = Ticket.objects.get()
        self.assertEqual(ticket.cliente, self.cliente)
        self.assertEqual(ticket.estado, Ticket.Estado.ABIERTO)
        self.assertIsNone(ticket.pedido)

    def test_la_devolucion_exige_elegir_el_pedido(self):
        """Un ticket de devolución sin pedido ligado no se guarda."""
        respuesta = self.client.post(
            reverse("soporte:ayuda"),
            {
                "tipo": Ticket.Tipo.DEVOLUCION,
                "asunto": "Quiero devolver",
                "descripcion": "El artículo llegó dañado.",
            },
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Ticket.objects.exists())
        self.assertContains(respuesta, "tienes que elegir el pedido")

    def test_el_cliente_solo_ve_sus_tickets(self):
        """La lista de Ayuda no muestra solicitudes de otros clientes."""
        Ticket.objects.create(
            cliente=self.cliente, asunto="Mi solicitud", descripcion="Texto."
        )
        Ticket.objects.create(
            cliente=self.otro, asunto="Solicitud ajena", descripcion="Texto."
        )

        respuesta = self.client.get(reverse("soporte:ayuda"))

        self.assertContains(respuesta, "Mi solicitud")
        self.assertNotContains(respuesta, "Solicitud ajena")

    def test_el_cliente_no_abre_el_ticket_de_otro(self):
        """Entrar al ticket de otra persona devuelve 404."""
        ajeno = Ticket.objects.create(
            cliente=self.otro, asunto="Solicitud ajena", descripcion="Texto."
        )

        respuesta = self.client.get(reverse("soporte:mi_ticket", args=[ajeno.pk]))
        self.assertEqual(respuesta.status_code, 404)

    def test_el_cliente_no_entra_a_la_bandeja_de_soporte(self):
        """La bandeja es exclusiva del rol Soporte."""
        respuesta = self.client.get(reverse("soporte:bandeja"))
        self.assertEqual(respuesta.status_code, 403)


# ==================================================================
# RF-14 Lado de Soporte
# ==================================================================

class TicketSoporteTests(TestCase):
    """Soporte responde, autoriza devoluciones y cierra los tickets."""

    def setUp(self):
        self.cliente = crear_usuario("cliente2@prueba.com", nombre="Ana")
        self.soporte = crear_usuario(
            "soporte@prueba.com", Usuario.Rol.SOPORTE, nombre="Karla"
        )
        self.ticket = Ticket.objects.create(
            cliente=self.cliente,
            asunto="No me llegó completo",
            descripcion="Falta un artículo.",
        )

    def test_soporte_responde_y_el_ticket_pasa_a_en_atencion(self):
        """Al primer mensaje el ticket deja de estar solo "Abierto"."""
        self.client.force_login(self.soporte)
        self.client.post(
            reverse("soporte:responder", args=[self.ticket.pk]),
            {"mensaje": "Buen día, ya estamos revisando tu pedido."},
        )

        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.estado, Ticket.Estado.EN_ATENCION)

        respuesta = RespuestaTicket.objects.get()
        self.assertEqual(respuesta.autor, self.soporte)
        self.assertTrue(respuesta.es_de_soporte)

    def test_el_cliente_ve_la_respuesta_de_soporte(self):
        """La conversación aparece en la pantalla del cliente (RF-14)."""
        RespuestaTicket.objects.create(
            ticket=self.ticket,
            autor=self.soporte,
            mensaje="Ya enviamos el artículo que faltaba.",
        )

        self.client.force_login(self.cliente)
        pantalla = self.client.get(reverse("soporte:mi_ticket", args=[self.ticket.pk]))

        self.assertContains(pantalla, "Ya enviamos el artículo que faltaba.")
        self.assertContains(pantalla, "Soporte")

    def test_la_bandeja_muestra_los_tickets_pendientes(self):
        """P-13: Soporte ve en su bandeja los tickets por atender."""
        cerrado = Ticket.objects.create(
            cliente=self.cliente,
            asunto="Solicitud ya resuelta",
            descripcion="Texto.",
            estado=Ticket.Estado.CERRADO,
        )

        self.client.force_login(self.soporte)
        respuesta = self.client.get(reverse("soporte:bandeja"))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, self.ticket.asunto)
        # Por omisión los cerrados no estorban en la bandeja
        self.assertNotContains(respuesta, cerrado.asunto)

    def test_la_pantalla_de_atencion_muestra_la_conversacion(self):
        """P-13: el detalle trae los datos del cliente y los mensajes."""
        RespuestaTicket.objects.create(
            ticket=self.ticket, autor=self.soporte, mensaje="Ya lo revisamos."
        )

        self.client.force_login(self.soporte)
        respuesta = self.client.get(
            reverse("soporte:atender_ticket", args=[self.ticket.pk])
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Ya lo revisamos.")
        self.assertContains(respuesta, self.cliente.correo)
        self.assertContains(respuesta, "Cerrar el ticket")

    def test_soporte_cierra_el_ticket(self):
        """Cerrado el ticket, el cliente ya no puede escribir."""
        self.client.force_login(self.soporte)
        self.client.post(reverse("soporte:cerrar_ticket", args=[self.ticket.pk]))

        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.estado, Ticket.Estado.CERRADO)

        self.client.force_login(self.cliente)
        self.client.post(
            reverse("soporte:mi_ticket", args=[self.ticket.pk]),
            {"mensaje": "Un mensaje más"},
        )
        self.assertEqual(self.ticket.respuestas.count(), 0)

    def test_el_cliente_no_puede_responder_tickets_ajenos_como_soporte(self):
        """Las acciones de Soporte están cerradas para el cliente."""
        self.client.force_login(self.cliente)
        respuesta = self.client.post(
            reverse("soporte:responder", args=[self.ticket.pk]),
            {"mensaje": "Intento de respuesta"},
        )
        self.assertEqual(respuesta.status_code, 403)


# ==================================================================
# RF-14 Devoluciones
# ==================================================================

class DevolucionTests(TestCase):
    """Soporte autoriza la devolución y el pedido cambia de estado."""

    def setUp(self):
        self.cliente = crear_usuario("cliente3@prueba.com", nombre="Ana")
        self.soporte = crear_usuario(
            "soporte2@prueba.com", Usuario.Rol.SOPORTE, nombre="Karla"
        )
        self.pedido = crear_pedido(self.cliente, "PED-20261201-0001")
        self.ticket = Ticket.objects.create(
            cliente=self.cliente,
            pedido=self.pedido,
            tipo=Ticket.Tipo.DEVOLUCION,
            asunto="Devolución del shampoo",
            descripcion="Llegó abierto.",
        )
        self.client.force_login(self.soporte)

    def test_soporte_autoriza_la_devolucion(self):
        """El pedido entregado pasa a "En devolución" y queda en el historial."""
        self.client.post(reverse("soporte:aprobar_devolucion", args=[self.ticket.pk]))

        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.EN_DEVOLUCION)
        self.assertTrue(
            self.pedido.historial.filter(
                estado=Pedido.Estado.EN_DEVOLUCION, usuario=self.soporte
            ).exists()
        )

    def test_la_devolucion_se_completa(self):
        """Cuando la mercancía regresa, el pedido queda como "Devuelto"."""
        self.client.post(reverse("soporte:aprobar_devolucion", args=[self.ticket.pk]))
        self.client.post(reverse("soporte:completar_devolucion", args=[self.ticket.pk]))

        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.DEVUELTO)

    def test_no_se_autoriza_la_devolucion_de_un_pedido_sin_entregar(self):
        """Solo un pedido entregado se puede devolver."""
        self.pedido.estado = Pedido.Estado.EN_PREPARACION
        self.pedido.save(update_fields=["estado"])

        self.client.post(reverse("soporte:aprobar_devolucion", args=[self.ticket.pk]))

        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.EN_PREPARACION)

    def test_un_ticket_de_duda_no_autoriza_devoluciones(self):
        """La acción solo aplica a los tickets de tipo devolución."""
        self.ticket.tipo = Ticket.Tipo.DUDA
        self.ticket.save(update_fields=["tipo"])

        self.client.post(reverse("soporte:aprobar_devolucion", args=[self.ticket.pk]))

        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.ENTREGADO)
