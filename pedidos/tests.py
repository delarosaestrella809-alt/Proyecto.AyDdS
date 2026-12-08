"""
Pruebas del módulo de pedidos.

Cubren los casos del plan de validación de la Fase 2 que corresponden a
esta parte del sistema:

* totales del carrito (RF-09);
* compra que descuenta stock y genera folio (RF-07 y RF-10);
* compra rechazada por stock insuficiente (RF-07);
* compra de un medicamento con receta sin adjuntarla (RF-10);
* transiciones válidas e inválidas de estado (RF-11 a RF-13);
* el repartidor solo ve sus pedidos (RF-12);
* la cancelación repone el stock (RF-13).
"""

import shutil
import tempfile
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from catalogo.models import Categoria, Producto
from usuarios.models import Direccion, Usuario

from .models import Carrito, HistorialEstado, Pago, Pedido

UsuarioModelo = get_user_model()
PASSWORD = "Mascota2026"

# Las recetas de prueba se guardan en una carpeta temporal
CARPETA_TEMPORAL = tempfile.mkdtemp()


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


def crear_direccion(usuario):
    """Ayuda: crea una dirección de envío para el cliente."""
    return Direccion.objects.create(
        usuario=usuario,
        calle_numero="Av. Independencia 450",
        colonia="Centro",
        ciudad="Toluca",
        codigo_postal="50000",
    )


def crear_producto(nombre, categoria, precio="100.00", stock=10, receta=False):
    """Ayuda: crea un artículo de prueba."""
    return Producto.objects.create(
        nombre=nombre,
        categoria=categoria,
        descripcion=f"Descripción de {nombre}.",
        precio=Decimal(precio),
        stock=stock,
        stock_minimo=2,
        requiere_receta=receta,
    )


def receta_de_prueba():
    """Ayuda: un archivo PDF pequeño que sirve como receta médica."""
    return SimpleUploadedFile(
        "receta.pdf", b"%PDF-1.4 receta de prueba", content_type="application/pdf"
    )


# ==================================================================
# RF-09 Carrito
# ==================================================================

class CarritoTests(TestCase):
    """RF-09: agregar, cambiar cantidades y calcular los totales."""

    def setUp(self):
        self.categoria = Categoria.objects.create(nombre="Alimentos")
        self.croquetas = crear_producto("Croquetas 2 kg", self.categoria, "285.00", 20)
        self.premios = crear_producto("Premios 250 g", self.categoria, "79.00", 15)
        self.cliente = crear_usuario("cliente@prueba.com")
        self.client.force_login(self.cliente)

    def test_agregar_articulos_suma_el_total(self):
        """El total del carrito es la suma de los subtotales."""
        self.client.post(
            reverse("pedidos:agregar_al_carrito", args=[self.croquetas.pk]),
            {"cantidad": 2},
        )
        self.client.post(
            reverse("pedidos:agregar_al_carrito", args=[self.premios.pk]),
            {"cantidad": 3},
        )

        carrito = Carrito.objects.get(cliente=self.cliente)
        # 2 x 285.00 + 3 x 79.00 = 807.00
        self.assertEqual(carrito.total, Decimal("807.00"))
        self.assertEqual(carrito.total_articulos, 5)

    def test_agregar_dos_veces_el_mismo_articulo_suma_la_cantidad(self):
        """El artículo no se repite: se acumula en un solo renglón."""
        url = reverse("pedidos:agregar_al_carrito", args=[self.croquetas.pk])
        self.client.post(url, {"cantidad": 2})
        self.client.post(url, {"cantidad": 3})

        carrito = Carrito.objects.get(cliente=self.cliente)
        self.assertEqual(carrito.items.count(), 1)
        self.assertEqual(carrito.items.first().cantidad, 5)

    def test_no_se_pueden_agregar_mas_unidades_que_las_disponibles(self):
        """RF-07: el carrito respeta las existencias."""
        respuesta = self.client.post(
            reverse("pedidos:agregar_al_carrito", args=[self.premios.pk]),
            {"cantidad": 99},
        )

        self.assertEqual(respuesta.status_code, 400)
        self.assertFalse(respuesta.json()["ok"])
        self.assertFalse(Carrito.objects.get(cliente=self.cliente).items.exists())

    def test_cambiar_la_cantidad_actualiza_el_subtotal(self):
        """Al cambiar la cantidad se recalcula el subtotal y el total."""
        self.client.post(
            reverse("pedidos:agregar_al_carrito", args=[self.croquetas.pk]),
            {"cantidad": 1},
        )
        item = Carrito.objects.get(cliente=self.cliente).items.first()

        respuesta = self.client.post(
            reverse("pedidos:actualizar_item", args=[item.pk]), {"cantidad": 4}
        )

        datos = respuesta.json()
        self.assertTrue(datos["ok"])
        self.assertEqual(datos["subtotal"], "$1,140.00")  # 4 x 285.00
        self.assertEqual(datos["contador"], 4)

    def test_eliminar_un_articulo_lo_quita_del_carrito(self):
        """El botón de eliminar deja el carrito vacío."""
        self.client.post(
            reverse("pedidos:agregar_al_carrito", args=[self.premios.pk]),
            {"cantidad": 1},
        )
        item = Carrito.objects.get(cliente=self.cliente).items.first()

        respuesta = self.client.post(reverse("pedidos:eliminar_item", args=[item.pk]))

        self.assertTrue(respuesta.json()["vacio"])
        self.assertEqual(Carrito.objects.get(cliente=self.cliente).items.count(), 0)


# ==================================================================
# RF-10 Confirmar compra
# ==================================================================

@override_settings(MEDIA_ROOT=CARPETA_TEMPORAL)
class ConfirmarCompraTests(TestCase):
    """RF-10: la compra genera folio, descuenta stock y exige la receta."""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(CARPETA_TEMPORAL, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.alimentos = Categoria.objects.create(nombre="Alimentos")
        self.medicamentos = Categoria.objects.create(nombre="Medicamentos")
        self.croquetas = crear_producto("Croquetas 4 kg", self.alimentos, "520.00", 10)
        self.amoxicilina = crear_producto(
            "Amoxicilina Veterinaria", self.medicamentos, "320.00", 5, receta=True
        )

        self.cliente = crear_usuario("compra@prueba.com")
        self.direccion = crear_direccion(self.cliente)
        self.client.force_login(self.cliente)

    def agregar(self, producto, cantidad=1):
        """Ayuda: mete un artículo al carrito del cliente conectado."""
        self.client.post(
            reverse("pedidos:agregar_al_carrito", args=[producto.pk]),
            {"cantidad": cantidad},
        )

    def test_la_compra_descuenta_stock_y_genera_folio(self):
        """Al confirmar se crea el pedido con folio y baja el inventario."""
        self.agregar(self.croquetas, 3)

        self.client.post(
            reverse("pedidos:confirmar_compra"),
            {
                "direccion": self.direccion.pk,
                "metodo_pago": Pago.Metodo.TARJETA,
            },
        )

        pedido = Pedido.objects.get(cliente=self.cliente)
        self.assertTrue(pedido.folio.startswith("PED-"))
        self.assertEqual(len(pedido.folio), 17)  # PED-AAAAMMDD-0001
        self.assertEqual(pedido.estado, Pedido.Estado.EN_PREPARACION)
        self.assertEqual(pedido.total, Decimal("1560.00"))  # 3 x 520.00

        self.croquetas.refresh_from_db()
        self.assertEqual(self.croquetas.stock, 7)  # 10 - 3

        # El precio queda congelado en el detalle (RF-10)
        detalle = pedido.detalles.first()
        self.assertEqual(detalle.precio_unitario, Decimal("520.00"))

        # El carrito se vacía y queda el primer renglón del historial
        self.assertEqual(Carrito.objects.get(cliente=self.cliente).items.count(), 0)
        self.assertEqual(pedido.historial.count(), 1)

    def test_la_pantalla_de_confirmacion_muestra_el_folio(self):
        """RNF-01: la compra termina en una confirmación con el folio."""
        self.agregar(self.croquetas, 1)
        respuesta = self.client.post(
            reverse("pedidos:confirmar_compra"),
            {"direccion": self.direccion.pk, "metodo_pago": Pago.Metodo.TARJETA},
            follow=True,
        )

        pedido = Pedido.objects.get()
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, pedido.folio)
        self.assertContains(respuesta, "Gracias por tu compra")

    def test_los_folios_son_consecutivos(self):
        """Dos compras del mismo día reciben folios distintos y seguidos."""
        self.agregar(self.croquetas, 1)
        self.client.post(
            reverse("pedidos:confirmar_compra"),
            {"direccion": self.direccion.pk, "metodo_pago": Pago.Metodo.TARJETA},
        )
        self.agregar(self.croquetas, 1)
        self.client.post(
            reverse("pedidos:confirmar_compra"),
            {"direccion": self.direccion.pk, "metodo_pago": Pago.Metodo.TARJETA},
        )

        folios = sorted(Pedido.objects.values_list("folio", flat=True))
        self.assertEqual(len(folios), 2)
        self.assertTrue(folios[0].endswith("0001"))
        self.assertTrue(folios[1].endswith("0002"))

    def test_compra_rechazada_por_stock_insuficiente(self):
        """Si el stock bajó entre el carrito y el pago, no se crea el pedido."""
        self.agregar(self.croquetas, 8)

        # Alguien más se llevó casi todo mientras tanto
        Producto.objects.filter(pk=self.croquetas.pk).update(stock=2)

        self.client.post(
            reverse("pedidos:confirmar_compra"),
            {"direccion": self.direccion.pk, "metodo_pago": Pago.Metodo.TARJETA},
        )

        self.assertFalse(Pedido.objects.exists())
        self.croquetas.refresh_from_db()
        self.assertEqual(self.croquetas.stock, 2)  # El stock no se tocó

    def test_medicamento_con_receta_sin_adjuntarla_se_rechaza(self):
        """RF-10: la receta es obligatoria con medicamentos controlados."""
        self.agregar(self.amoxicilina, 1)

        respuesta = self.client.post(
            reverse("pedidos:confirmar_compra"),
            {"direccion": self.direccion.pk, "metodo_pago": Pago.Metodo.TARJETA},
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Pedido.objects.exists())
        self.assertContains(respuesta, "adjunta la receta")

        # El stock del medicamento no se movió
        self.amoxicilina.refresh_from_db()
        self.assertEqual(self.amoxicilina.stock, 5)

    def test_medicamento_con_receta_adjunta_si_se_compra(self):
        """Con la receta adjunta la compra se completa sin problema."""
        self.agregar(self.amoxicilina, 2)

        self.client.post(
            reverse("pedidos:confirmar_compra"),
            {
                "direccion": self.direccion.pk,
                "metodo_pago": Pago.Metodo.TRANSFERENCIA,
                "receta_adjunta": receta_de_prueba(),
            },
        )

        pedido = Pedido.objects.get(cliente=self.cliente)
        self.assertTrue(pedido.receta_adjunta)
        self.amoxicilina.refresh_from_db()
        self.assertEqual(self.amoxicilina.stock, 3)

    def test_el_pago_contra_entrega_queda_pendiente(self):
        """Con pago contra entrega el cobro se registra como pendiente."""
        self.agregar(self.croquetas, 1)
        self.client.post(
            reverse("pedidos:confirmar_compra"),
            {"direccion": self.direccion.pk, "metodo_pago": Pago.Metodo.CONTRA_ENTREGA},
        )

        pago = Pago.objects.get()
        self.assertEqual(pago.estado, Pago.Estado.PENDIENTE)

    def test_sin_direccion_no_se_puede_comprar(self):
        """Hay que registrar una dirección antes de confirmar la compra."""
        otro = crear_usuario("sindireccion@prueba.com")
        self.client.force_login(otro)
        self.client.post(
            reverse("pedidos:agregar_al_carrito", args=[self.croquetas.pk]),
            {"cantidad": 1},
        )

        respuesta = self.client.get(reverse("pedidos:confirmar_compra"))
        self.assertRedirects(respuesta, reverse("usuarios:direccion_nueva"))


# ==================================================================
# Transiciones de estado
# ==================================================================

class TransicionesEstadoTests(TestCase):
    """Solo se permiten las transiciones del diagrama de estados."""

    def setUp(self):
        self.categoria = Categoria.objects.create(nombre="Juguetes")
        self.producto = crear_producto("Pelota de Hule", self.categoria, "89.00", 10)
        self.cliente = crear_usuario("estados@prueba.com")
        self.empleado = crear_usuario("empleado@prueba.com", Usuario.Rol.EMPLEADO)
        self.direccion = crear_direccion(self.cliente)

        self.pedido = Pedido.objects.create(
            folio="PED-20261127-0001",
            cliente=self.cliente,
            direccion=self.direccion,
            total=Decimal("89.00"),
        )
        self.pedido.detalles.create(
            producto=self.producto, cantidad=2, precio_unitario=Decimal("89.00")
        )

    def test_transicion_valida_cambia_el_estado_y_deja_historial(self):
        """De «En preparación» a «En camino» sí se puede."""
        self.pedido.cambiar_estado(Pedido.Estado.EN_CAMINO, self.empleado)

        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.EN_CAMINO)

        historial = HistorialEstado.objects.get(pedido=self.pedido)
        self.assertEqual(historial.estado, Pedido.Estado.EN_CAMINO)
        self.assertEqual(historial.usuario, self.empleado)

    def test_transicion_invalida_se_rechaza(self):
        """De «En preparación» no se puede saltar a «Entregado»."""
        with self.assertRaises(ValidationError):
            self.pedido.cambiar_estado(Pedido.Estado.ENTREGADO, self.empleado)

        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.EN_PREPARACION)
        self.assertEqual(HistorialEstado.objects.count(), 0)

    def test_no_se_puede_cancelar_un_pedido_ya_entregado(self):
        """Un pedido entregado solo puede pasar a devolución."""
        self.pedido.cambiar_estado(Pedido.Estado.EN_CAMINO, self.empleado)
        self.pedido.cambiar_estado(Pedido.Estado.ENTREGADO, self.empleado)

        with self.assertRaises(ValidationError):
            self.pedido.cambiar_estado(Pedido.Estado.CANCELADO, self.empleado)

    def test_la_ruta_completa_de_devolucion_funciona(self):
        """En preparación, en camino, entregado, en devolución y devuelto."""
        for estado in (
            Pedido.Estado.EN_CAMINO,
            Pedido.Estado.ENTREGADO,
            Pedido.Estado.EN_DEVOLUCION,
            Pedido.Estado.DEVUELTO,
        ):
            self.pedido.cambiar_estado(estado, self.empleado)

        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.DEVUELTO)
        self.assertEqual(self.pedido.historial.count(), 4)

    def test_cancelar_repone_el_stock(self):
        """RF-13: al cancelar, las unidades vuelven al inventario."""
        self.producto.stock = 8  # Como si la compra ya hubiera descontado 2
        self.producto.save(update_fields=["stock"])

        self.pedido.cambiar_estado(Pedido.Estado.CANCELADO, self.cliente)

        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)  # 8 + las 2 del pedido


# ==================================================================
# RF-11, RF-12 y RF-13: cada rol ve lo suyo
# ==================================================================

class AccesoAPedidosTests(TestCase):
    """Cada rol solo alcanza los pedidos que le tocan."""

    def setUp(self):
        self.categoria = Categoria.objects.create(nombre="Higiene")
        self.producto = crear_producto("Shampoo 500 ml", self.categoria, "135.00", 10)

        self.cliente_uno = crear_usuario("cliente1@prueba.com", nombre="Ana")
        self.cliente_dos = crear_usuario("cliente2@prueba.com", nombre="Luis")
        self.repartidor_uno = crear_usuario(
            "repartidor1@prueba.com", Usuario.Rol.REPARTIDOR, nombre="Miguel"
        )
        self.repartidor_dos = crear_usuario(
            "repartidor2@prueba.com", Usuario.Rol.REPARTIDOR, nombre="Sofia"
        )
        self.empleado = crear_usuario("empleado2@prueba.com", Usuario.Rol.EMPLEADO)

        self.pedido_uno = self.crear_pedido(self.cliente_uno, "PED-20261127-0001")
        self.pedido_dos = self.crear_pedido(self.cliente_dos, "PED-20261127-0002")

    def crear_pedido(self, cliente, folio):
        """Ayuda: crea un pedido en preparación para el cliente indicado."""
        pedido = Pedido.objects.create(
            folio=folio,
            cliente=cliente,
            direccion=crear_direccion(cliente),
            total=Decimal("135.00"),
        )
        pedido.detalles.create(
            producto=self.producto, cantidad=1, precio_unitario=Decimal("135.00")
        )
        Pago.objects.create(
            pedido=pedido,
            metodo=Pago.Metodo.TARJETA,
            monto=pedido.total,
            estado=Pago.Estado.PAGADO,
        )
        # El primer renglón del historial, igual que lo deja una compra real
        HistorialEstado.objects.create(
            pedido=pedido, usuario=cliente, estado=Pedido.Estado.EN_PREPARACION
        )
        return pedido

    def test_el_cliente_solo_ve_sus_pedidos(self):
        """RF-13: la lista no muestra pedidos de otros clientes."""
        self.client.force_login(self.cliente_uno)
        respuesta = self.client.get(reverse("pedidos:mis_pedidos"))

        self.assertContains(respuesta, "PED-20261127-0001")
        self.assertNotContains(respuesta, "PED-20261127-0002")

    def test_el_detalle_muestra_el_historial_de_estados(self):
        """RF-13: el cliente ve el seguimiento completo de su pedido."""
        self.pedido_uno.cambiar_estado(Pedido.Estado.EN_CAMINO, self.empleado)

        self.client.force_login(self.cliente_uno)
        respuesta = self.client.get(
            reverse("pedidos:detalle_mi_pedido", args=[self.pedido_uno.pk])
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Seguimiento")
        self.assertContains(respuesta, "En preparación")
        self.assertContains(respuesta, "En camino")

    def test_el_cliente_no_abre_el_pedido_de_otro(self):
        """Abrir el detalle de un pedido ajeno devuelve 404."""
        self.client.force_login(self.cliente_uno)
        respuesta = self.client.get(
            reverse("pedidos:detalle_mi_pedido", args=[self.pedido_dos.pk])
        )
        self.assertEqual(respuesta.status_code, 404)

    def test_el_repartidor_solo_ve_los_pedidos_que_tiene_asignados(self):
        """RF-12: en «Mis entregas» no aparecen los pedidos de otro repartidor."""
        self.pedido_uno.cambiar_estado(Pedido.Estado.EN_CAMINO, self.empleado)
        self.pedido_uno.repartidor = self.repartidor_uno
        self.pedido_uno.save(update_fields=["repartidor"])

        self.pedido_dos.cambiar_estado(Pedido.Estado.EN_CAMINO, self.empleado)
        self.pedido_dos.repartidor = self.repartidor_dos
        self.pedido_dos.save(update_fields=["repartidor"])

        self.client.force_login(self.repartidor_uno)
        respuesta = self.client.get(reverse("pedidos:mis_entregas"))

        self.assertContains(respuesta, "PED-20261127-0001")
        self.assertNotContains(respuesta, "PED-20261127-0002")

    def test_el_repartidor_confirma_la_entrega(self):
        """RF-12: al confirmar, el pedido queda como «Entregado»."""
        self.pedido_uno.cambiar_estado(Pedido.Estado.EN_CAMINO, self.empleado)
        self.pedido_uno.repartidor = self.repartidor_uno
        self.pedido_uno.save(update_fields=["repartidor"])

        self.client.force_login(self.repartidor_uno)
        self.client.post(
            reverse("pedidos:confirmar_entrega", args=[self.pedido_uno.pk])
        )

        self.pedido_uno.refresh_from_db()
        self.assertEqual(self.pedido_uno.estado, Pedido.Estado.ENTREGADO)

    def test_el_repartidor_no_confirma_una_entrega_ajena(self):
        """No puede marcar como entregado un pedido de otro repartidor."""
        self.pedido_dos.cambiar_estado(Pedido.Estado.EN_CAMINO, self.empleado)
        self.pedido_dos.repartidor = self.repartidor_dos
        self.pedido_dos.save(update_fields=["repartidor"])

        self.client.force_login(self.repartidor_uno)
        respuesta = self.client.post(
            reverse("pedidos:confirmar_entrega", args=[self.pedido_dos.pk])
        )

        self.assertEqual(respuesta.status_code, 404)
        self.pedido_dos.refresh_from_db()
        self.assertEqual(self.pedido_dos.estado, Pedido.Estado.EN_CAMINO)

    def test_el_empleado_asigna_repartidor_y_el_pedido_sale(self):
        """RF-11: asignar al repartidor deja el pedido «En camino»."""
        self.client.force_login(self.empleado)
        self.client.post(
            reverse("pedidos:asignar_repartidor", args=[self.pedido_uno.pk]),
            {"repartidor": self.repartidor_uno.pk},
        )

        self.pedido_uno.refresh_from_db()
        self.assertEqual(self.pedido_uno.estado, Pedido.Estado.EN_CAMINO)
        self.assertEqual(self.pedido_uno.repartidor, self.repartidor_uno)

    def test_el_cliente_no_entra_al_panel_de_pedidos(self):
        """El panel del Empleado no está en la matriz de acceso del Cliente."""
        self.client.force_login(self.cliente_uno)
        respuesta = self.client.get(reverse("pedidos:panel"))
        self.assertEqual(respuesta.status_code, 403)

    def test_el_cliente_cancela_su_pedido_en_preparacion(self):
        """RF-13: la cancelación funciona desde la pantalla del cliente."""
        self.producto.stock = 9
        self.producto.save(update_fields=["stock"])

        self.client.force_login(self.cliente_uno)
        self.client.post(reverse("pedidos:cancelar_pedido", args=[self.pedido_uno.pk]))

        self.pedido_uno.refresh_from_db()
        self.assertEqual(self.pedido_uno.estado, Pedido.Estado.CANCELADO)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)


# ==================================================================
# RNF-03 Las recetas solo las ve quien debe
# ==================================================================

@override_settings(MEDIA_ROOT=CARPETA_TEMPORAL)
class RecetaTests(TestCase):
    """La receta médica de un pedido no es pública."""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(CARPETA_TEMPORAL, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        categoria = Categoria.objects.create(nombre="Medicamentos")
        producto = crear_producto("Meloxicam", categoria, "275.00", 5, receta=True)

        self.dueno = crear_usuario("dueno@prueba.com")
        self.otro_cliente = crear_usuario("curioso@prueba.com")
        self.empleado = crear_usuario("empleado3@prueba.com", Usuario.Rol.EMPLEADO)

        self.pedido = Pedido.objects.create(
            folio="PED-20261127-0010",
            cliente=self.dueno,
            direccion=crear_direccion(self.dueno),
            total=Decimal("275.00"),
            receta_adjunta=receta_de_prueba(),
        )
        self.pedido.detalles.create(
            producto=producto, cantidad=1, precio_unitario=Decimal("275.00")
        )

    def test_el_dueno_puede_ver_su_receta(self):
        """El cliente abre la receta de su propio pedido."""
        self.client.force_login(self.dueno)
        respuesta = self.client.get(reverse("pedidos:ver_receta", args=[self.pedido.pk]))
        self.assertEqual(respuesta.status_code, 200)

    def test_otro_cliente_no_puede_ver_la_receta(self):
        """Un cliente distinto recibe «Acceso denegado»."""
        self.client.force_login(self.otro_cliente)
        respuesta = self.client.get(reverse("pedidos:ver_receta", args=[self.pedido.pk]))
        self.assertEqual(respuesta.status_code, 403)

    def test_el_empleado_si_puede_ver_la_receta(self):
        """El personal que surte el pedido necesita revisarla."""
        self.client.force_login(self.empleado)
        respuesta = self.client.get(reverse("pedidos:ver_receta", args=[self.pedido.pk]))
        self.assertEqual(respuesta.status_code, 200)
