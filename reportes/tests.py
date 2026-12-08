"""
Pruebas del módulo de reportes (RF-15).

Cubren el caso del plan de validación de la Fase 2 ("reporte de ingresos
correcto") y, además, que los números de los cuatro reportes coincidan con
la base de datos, que la exportación a CSV funcione y que solo el
Administrador pueda entrar.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Categoria, Producto
from pedidos.models import Pago, Pedido
from usuarios.models import Direccion, Usuario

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


class ReportesTests(TestCase):
    """Los cuatro reportes del Administrador (RF-15)."""

    def setUp(self):
        self.hoy = timezone.localdate()

        self.administrador = crear_usuario(
            "admin@prueba.com", Usuario.Rol.ADMINISTRADOR, nombre="Estrella"
        )
        self.cliente = crear_usuario("cliente@prueba.com", nombre="Laura")
        self.repartidor = crear_usuario(
            "repartidor@prueba.com", Usuario.Rol.REPARTIDOR, nombre="Miguel"
        )

        self.categoria = Categoria.objects.create(nombre="Alimentos")
        self.croquetas = Producto.objects.create(
            nombre="Croquetas 4 kg",
            categoria=self.categoria,
            descripcion="Alimento de prueba.",
            precio=Decimal("500.00"),
            stock=10,
            stock_minimo=3,
        )
        self.premios = Producto.objects.create(
            nombre="Premios 250 g",
            categoria=self.categoria,
            descripcion="Snack de prueba.",
            precio=Decimal("80.00"),
            stock=2,
            stock_minimo=5,  # Queda en alerta a propósito
        )

        self.direccion = Direccion.objects.create(
            usuario=self.cliente,
            calle_numero="Calle 1",
            colonia="Centro",
            ciudad="Toluca",
            codigo_postal="50000",
        )

        # Pedido 1: entregado, 2 croquetas = 1,000.00
        self.pedido_uno = self.crear_pedido(
            "PED-20261201-0001", Decimal("1000.00"), Pedido.Estado.ENTREGADO
        )
        self.pedido_uno.detalles.create(
            producto=self.croquetas, cantidad=2, precio_unitario=Decimal("500.00")
        )
        self.pedido_uno.repartidor = self.repartidor
        self.pedido_uno.save(update_fields=["repartidor"])

        # Pedido 2: en preparación, 3 premios = 240.00
        self.pedido_dos = self.crear_pedido(
            "PED-20261201-0002", Decimal("240.00"), Pedido.Estado.EN_PREPARACION
        )
        self.pedido_dos.detalles.create(
            producto=self.premios, cantidad=3, precio_unitario=Decimal("80.00")
        )

        # Pedido 3: cancelado, NO debe contar como ingreso
        self.pedido_tres = self.crear_pedido(
            "PED-20261201-0003", Decimal("999.00"), Pedido.Estado.CANCELADO
        )
        self.pedido_tres.detalles.create(
            producto=self.croquetas, cantidad=50, precio_unitario=Decimal("500.00")
        )

        self.client.force_login(self.administrador)

    def crear_pedido(self, folio, total, estado):
        """Ayuda: crea un pedido de hoy con su pago."""
        pedido = Pedido.objects.create(
            folio=folio,
            cliente=self.cliente,
            direccion=self.direccion,
            total=total,
            estado=estado,
        )
        Pago.objects.create(
            pedido=pedido,
            metodo=Pago.Metodo.TARJETA,
            monto=total,
            estado=Pago.Estado.PAGADO,
        )
        return pedido

    def abrir_reportes(self, **extra):
        """Ayuda: abre la pantalla con un rango que cubre los pedidos."""
        parametros = {
            "desde": (self.hoy - timedelta(days=1)).isoformat(),
            "hasta": (self.hoy + timedelta(days=1)).isoformat(),
        }
        parametros.update(extra)
        return self.client.get(reverse("reportes:panel"), parametros)

    # ----------------------------------------------------------
    # Ingresos
    # ----------------------------------------------------------

    def test_el_reporte_de_ingresos_es_correcto(self):
        """Suma los pedidos válidos y deja fuera los cancelados."""
        respuesta = self.abrir_reportes()
        ingresos = respuesta.context["ingresos"]

        # 1,000.00 del entregado + 240.00 del que está en preparación
        self.assertEqual(ingresos["total"], Decimal("1240.00"))
        self.assertEqual(ingresos["pedidos"], 2)
        self.assertEqual(ingresos["promedio"], Decimal("620.00"))
        # El cancelado se reporta aparte, no como ingreso
        self.assertEqual(ingresos["cancelado"], Decimal("999.00"))

    def test_un_rango_sin_ventas_da_cero(self):
        """Fuera del rango no se cuenta ningún pedido."""
        hace_un_ano = (self.hoy - timedelta(days=365)).isoformat()
        respuesta = self.client.get(
            reverse("reportes:panel"),
            {"desde": hace_un_ano, "hasta": hace_un_ano},
        )

        self.assertEqual(respuesta.context["ingresos"]["total"], Decimal("0.00"))
        self.assertEqual(respuesta.context["ingresos"]["pedidos"], 0)

    # ----------------------------------------------------------
    # Más vendidos
    # ----------------------------------------------------------

    def test_el_reporte_de_mas_vendidos_ordena_por_unidades(self):
        """Cuenta las unidades vendidas sin incluir las de pedidos cancelados."""
        respuesta = self.abrir_reportes()
        filas = respuesta.context["mas_vendidos"]["filas"]

        por_nombre = {fila["nombre"]: fila for fila in filas}
        self.assertEqual(por_nombre["Premios 250 g"]["unidades"], 3)
        self.assertEqual(por_nombre["Croquetas 4 kg"]["unidades"], 2)
        # Las 50 croquetas del pedido cancelado no cuentan
        self.assertEqual(por_nombre["Croquetas 4 kg"]["importe"], Decimal("1000.00"))
        # El más vendido va primero
        self.assertEqual(filas[0]["nombre"], "Premios 250 g")

    # ----------------------------------------------------------
    # Entregas
    # ----------------------------------------------------------

    def test_el_reporte_de_entregas_cuenta_por_repartidor(self):
        """Solo cuenta los pedidos que llegaron a "Entregado"."""
        respuesta = self.abrir_reportes()
        entregas = respuesta.context["entregas"]

        self.assertEqual(entregas["total_entregas"], 1)
        self.assertEqual(entregas["filas"][0]["repartidor"], "Miguel De Prueba")
        self.assertEqual(entregas["filas"][0]["total"], Decimal("1000.00"))

    # ----------------------------------------------------------
    # Inventario
    # ----------------------------------------------------------

    def test_el_reporte_de_inventario_calcula_el_valor_y_las_alertas(self):
        """Valor = stock por precio, y marca los artículos en stock mínimo."""
        respuesta = self.abrir_reportes()
        inventario = respuesta.context["inventario"]

        # 10 x 500.00 + 2 x 80.00 = 5,160.00
        self.assertEqual(inventario["valor_total"], Decimal("5160.00"))
        self.assertEqual(inventario["total_unidades"], 12)
        self.assertEqual(inventario["en_alerta"], 1)  # Los premios

    # ----------------------------------------------------------
    # Exportación a CSV
    # ----------------------------------------------------------

    def test_la_exportacion_a_csv_funciona(self):
        """Cada reporte se descarga como archivo CSV."""
        for nombre in ("inventario", "mas_vendidos", "ingresos", "entregas"):
            respuesta = self.abrir_reportes(csv=nombre)

            self.assertEqual(respuesta.status_code, 200)
            self.assertIn("text/csv", respuesta["Content-Type"])
            self.assertIn("attachment", respuesta["Content-Disposition"])
            self.assertIn(nombre, respuesta["Content-Disposition"])

    def test_el_csv_de_ingresos_trae_los_numeros_correctos(self):
        """El archivo descargado coincide con lo que muestra la pantalla."""
        respuesta = self.abrir_reportes(csv="ingresos")
        contenido = respuesta.content.decode("utf-8-sig")

        self.assertIn("Método de pago", contenido)
        # El importe puede venir como 1240 o 1240.00 según el motor
        self.assertRegex(contenido, r"TOTAL,2,1240(\.00)?")

    def test_el_csv_lleva_una_sola_marca_bom(self):
        """
        La marca que Excel necesita va una vez, al principio del archivo.

        Si se declarara el charset como utf-8-sig, Django se la pondría a
        cada renglón y Excel mostraría un carácter raro en cada fila.
        """
        respuesta = self.abrir_reportes(csv="ingresos")

        self.assertTrue(respuesta.content.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(respuesta.content.count(b"\xef\xbb\xbf"), 1)

        # Y las filas empiezan directamente por su dato
        texto = respuesta.content.decode("utf-8-sig")
        for renglon in texto.splitlines():
            self.assertFalse(
                renglon.startswith("﻿"),
                f"El renglón «{renglon}» trae una marca BOM de más",
            )

    # ----------------------------------------------------------
    # Acceso
    # ----------------------------------------------------------

    def test_solo_el_administrador_entra_a_los_reportes(self):
        """RF-15: los reportes son exclusivos del Administrador."""
        for correo, rol in (
            ("empleado@prueba.com", Usuario.Rol.EMPLEADO),
            ("soporte@prueba.com", Usuario.Rol.SOPORTE),
            ("vet@prueba.com", Usuario.Rol.VETERINARIO),
        ):
            usuario = crear_usuario(correo, rol)
            self.client.force_login(usuario)
            respuesta = self.client.get(reverse("reportes:panel"))
            self.assertEqual(
                respuesta.status_code, 403, f"El rol {rol} no debería entrar"
            )
