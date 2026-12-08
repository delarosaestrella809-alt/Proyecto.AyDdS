"""
Revisión completa de la matriz de acceso por rol (RNF-03).

El documento de diseño trae una tabla de 12 funciones por 6 roles que dice
quién puede entrar a qué. Aquí esa tabla está escrita tal cual, como dato,
y la prueba recorre las 72 combinaciones comprobando que el sistema se
comporte como dice el diseño:

* el rol que SÍ tiene permiso entra (no recibe 403 ni lo mandan al login);
* el rol que NO lo tiene recibe la página «Acceso denegado» (403);
* un visitante sin sesión siempre va a parar al inicio de sesión.

Si alguna celda de la tabla deja de cumplirse, la prueba dice exactamente
qué función, qué rol y qué pantalla fallaron.
"""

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

TODOS_LOS_ROLES = [CLI, ADM, EMP, REP, SOP, VET]


# ==================================================================
# La tabla del documento, escrita como dato
#
#   (función, [pantallas que la representan], {roles que sí pueden})
# ==================================================================

MATRIZ = [
    (
        "Comprar, carrito, mis pedidos y direcciones",
        ["pedidos:carrito", "pedidos:mis_pedidos", "usuarios:direccion_nueva"],
        {CLI},
    ),
    (
        "Crear tickets y solicitar devoluciones",
        ["soporte:ayuda"],
        {CLI},
    ),
    (
        "Agendar citas y registrar mascotas",
        ["veterinaria:inicio", "veterinaria:mascota_nueva", "veterinaria:agendar"],
        {CLI},
    ),
    (
        "Alta, modificación y baja de artículos",
        ["catalogo:producto_nuevo"],
        {ADM},
    ),
    (
        "Consultar inventario y alertas de stock",
        ["catalogo:inventario"],
        {ADM, EMP},
    ),
    (
        "Preparar pedidos y asignar repartidor",
        ["pedidos:panel"],
        {EMP},
    ),
    (
        "Consultar entregas y confirmar entrega",
        ["pedidos:mis_entregas"],
        {REP},
    ),
    (
        "Atender tickets y devoluciones",
        ["soporte:bandeja"],
        {SOP},
    ),
    (
        "Consultar agenda y registrar diagnóstico",
        ["veterinaria:agenda"],
        {VET},
    ),
    (
        "Gestionar servicios veterinarios",
        ["veterinaria:servicios", "veterinaria:servicio_nuevo"],
        {ADM},
    ),
    (
        "Crear cuentas y asignar roles",
        ["usuarios:lista_usuarios", "usuarios:usuario_nuevo"],
        {ADM},
    ),
    (
        "Generar reportes",
        ["reportes:panel"],
        {ADM},
    ),
]


class MatrizDeAccesoTests(TestCase):
    """Recorre la tabla completa de funciones por rol (RNF-03)."""

    @classmethod
    def setUpTestData(cls):
        """Una cuenta activa por cada rol, y un artículo para el catálogo."""
        cls.usuarios = {}
        for numero, rol in enumerate(TODOS_LOS_ROLES, start=1):
            cls.usuarios[rol] = UsuarioModelo.objects.create_user(
                correo=f"{rol.lower()}@matriz.com",
                password="Mascota2026",
                first_name=rol.capitalize(),
                last_name="De Prueba",
                telefono=f"722100{numero:04d}",
                rol=rol,
            )

        categoria = Categoria.objects.create(nombre="Alimentos")
        Producto.objects.create(
            nombre="Croquetas de prueba",
            categoria=categoria,
            descripcion="Artículo para que el catálogo no salga vacío.",
            precio=Decimal("250.00"),
            stock=10,
            stock_minimo=2,
        )

    # ----------------------------------------------------------

    def abrir(self, rol, ruta):
        """Entra con ese rol y pide esa pantalla."""
        self.client.force_login(self.usuarios[rol])
        return self.client.get(reverse(ruta))

    def test_cada_rol_entra_a_lo_que_le_toca(self):
        """Las celdas marcadas con palomita de la tabla sí dejan pasar."""
        for funcion, rutas, permitidos in MATRIZ:
            for rol in permitidos:
                for ruta in rutas:
                    with self.subTest(funcion=funcion, rol=rol, pantalla=ruta):
                        respuesta = self.abrir(rol, ruta)

                        self.assertNotEqual(
                            respuesta.status_code,
                            403,
                            f"«{funcion}»: a {rol} se le negó {ruta} y sí debería entrar",
                        )
                        if respuesta.status_code == 302:
                            self.assertNotIn(
                                reverse("usuarios:login"),
                                respuesta.url,
                                f"«{funcion}»: a {rol} lo mandaron al login en {ruta}",
                            )

    def test_cada_rol_tiene_cerrado_lo_que_no_le_toca(self):
        """Las celdas vacías de la tabla devuelven «Acceso denegado»."""
        for funcion, rutas, permitidos in MATRIZ:
            for rol in TODOS_LOS_ROLES:
                if rol in permitidos:
                    continue
                for ruta in rutas:
                    with self.subTest(funcion=funcion, rol=rol, pantalla=ruta):
                        respuesta = self.abrir(rol, ruta)

                        self.assertEqual(
                            respuesta.status_code,
                            403,
                            f"«{funcion}»: {rol} pudo abrir {ruta} "
                            f"(código {respuesta.status_code}) y no debería",
                        )

    def test_un_visitante_sin_sesion_no_entra_a_ninguna(self):
        """Sin iniciar sesión, toda pantalla privada manda al login."""
        for funcion, rutas, _ in MATRIZ:
            for ruta in rutas:
                with self.subTest(funcion=funcion, pantalla=ruta):
                    self.client.logout()
                    respuesta = self.client.get(reverse(ruta))

                    self.assertEqual(
                        respuesta.status_code,
                        302,
                        f"«{funcion}»: {ruta} se abrió sin sesión",
                    )
                    self.assertIn(reverse("usuarios:login"), respuesta.url)

    def test_la_matriz_cubre_las_setenta_y_dos_combinaciones(self):
        """
        La tabla del documento son 12 funciones por 6 roles.

        Esta prueba vigila que no se quede una función fuera de la
        revisión si alguien edita la lista.
        """
        self.assertEqual(len(MATRIZ), 12, "El diseño define 12 funciones")

        combinaciones = len(MATRIZ) * len(TODOS_LOS_ROLES)
        self.assertEqual(combinaciones, 72)

        permitidas = sum(len(permitidos) for _, _, permitidos in MATRIZ)
        negadas = combinaciones - permitidas
        # Trece palomitas: una por función, salvo «Consultar inventario y
        # alertas de stock», que la comparten el Administrador y el Empleado.
        self.assertEqual(permitidas, 13, "La tabla tiene 13 palomitas")
        self.assertEqual(negadas, 59)

    def test_las_pantallas_publicas_siguen_abiertas(self):
        """
        El catálogo y las páginas informativas no están en la matriz.

        Son públicas a propósito: un visitante tiene que poder ver qué se
        vende antes de registrarse.
        """
        self.client.logout()
        for ruta in ("catalogo:lista", "sobre", "usuarios:login", "usuarios:registro"):
            with self.subTest(pantalla=ruta):
                respuesta = self.client.get(reverse(ruta))
                self.assertEqual(respuesta.status_code, 200)

    def test_mi_cuenta_esta_abierta_para_todos_los_roles(self):
        """
        Decisión tomada: el perfil no es una función del negocio.

        Cualquier persona con sesión puede corregir su nombre o su
        teléfono, sea del rol que sea. Las direcciones, en cambio, solo
        las administra el Cliente, y eso sí está en la matriz.
        """
        for rol in TODOS_LOS_ROLES:
            with self.subTest(rol=rol):
                respuesta = self.abrir(rol, "usuarios:perfil")
                self.assertEqual(respuesta.status_code, 200)


# ==================================================================
# Las acciones que solo aceptan POST
# ==================================================================

# (acción, ruta, roles que sí pueden)
ACCIONES = [
    ("Asignar repartidor", "pedidos:asignar_repartidor", {EMP}),
    ("Cambiar el estado de un pedido", "pedidos:cambiar_estado", {EMP}),
    ("Confirmar una entrega", "pedidos:confirmar_entrega", {REP}),
    ("Cancelar un pedido", "pedidos:cancelar_pedido", {CLI}),
    ("Responder un ticket", "soporte:responder", {SOP}),
    ("Cerrar un ticket", "soporte:cerrar_ticket", {SOP}),
    ("Autorizar una devolución", "soporte:aprobar_devolucion", {SOP}),
    ("Completar una devolución", "soporte:completar_devolucion", {SOP}),
    ("Registrar un diagnóstico", "veterinaria:registrar_diagnostico", {VET}),
    ("Cancelar una cita", "veterinaria:cancelar_cita", {CLI}),
    ("Dar de baja un artículo", "catalogo:producto_cambiar_estado", {ADM}),
    ("Dar de baja un servicio", "veterinaria:servicio_cambiar_estado", {ADM}),
    ("Activar o desactivar una cuenta", "usuarios:usuario_cambiar_estado", {ADM}),
]


class AccionesPorRolTests(TestCase):
    """
    Las acciones que cambian datos también respetan la matriz.

    Estas vistas no se abren con un enlace: solo responden a POST. La
    prueba manda la petición directamente, como podría hacerlo alguien
    que conozca la dirección, y comprueba que el rol equivocado reciba
    «Acceso denegado» antes de que la vista llegue a tocar nada.

    Al rol correcto el sistema le contesta 404, porque el pedido o el
    ticket número 1 no existen en esta prueba; lo que importa es que haya
    pasado el control de rol.
    """

    @classmethod
    def setUpTestData(cls):
        cls.usuarios = {}
        for numero, rol in enumerate(TODOS_LOS_ROLES, start=1):
            cls.usuarios[rol] = UsuarioModelo.objects.create_user(
                correo=f"{rol.lower()}@acciones.com",
                password="Mascota2026",
                first_name=rol.capitalize(),
                last_name="De Prueba",
                telefono=f"722200{numero:04d}",
                rol=rol,
            )

    def enviar(self, rol, ruta):
        """Manda la acción por POST con ese rol."""
        self.client.force_login(self.usuarios[rol])
        return self.client.post(reverse(ruta, args=[1]))

    def test_el_rol_equivocado_no_puede_ejecutar_la_accion(self):
        """Mandar la petición a mano no salta el control de rol."""
        for accion, ruta, permitidos in ACCIONES:
            for rol in TODOS_LOS_ROLES:
                if rol in permitidos:
                    continue
                with self.subTest(accion=accion, rol=rol):
                    respuesta = self.enviar(rol, ruta)
                    self.assertEqual(
                        respuesta.status_code,
                        403,
                        f"«{accion}»: {rol} pudo ejecutarla "
                        f"(código {respuesta.status_code})",
                    )

    def test_el_rol_correcto_si_pasa_el_control(self):
        """A quien le toca, el sistema lo deja seguir."""
        for accion, ruta, permitidos in ACCIONES:
            for rol in permitidos:
                with self.subTest(accion=accion, rol=rol):
                    respuesta = self.enviar(rol, ruta)
                    self.assertNotEqual(
                        respuesta.status_code,
                        403,
                        f"«{accion}»: a {rol} se le negó y sí debería poder",
                    )

    def test_un_visitante_sin_sesion_no_ejecuta_ninguna(self):
        """Sin sesión, toda acción manda al inicio de sesión."""
        for accion, ruta, _ in ACCIONES:
            with self.subTest(accion=accion):
                self.client.logout()
                respuesta = self.client.post(reverse(ruta, args=[1]))

                self.assertEqual(respuesta.status_code, 302)
                self.assertIn(reverse("usuarios:login"), respuesta.url)
