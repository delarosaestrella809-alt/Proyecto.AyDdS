"""
Pruebas del módulo de usuarios.

Cubren los casos del plan de validación de la Fase 2 que corresponden a la
Etapa 1:

* registro valido y con correo duplicado (RF-01);
* login correcto e incorrecto, y cierre de sesión (RF-02);
* perfil y direcciones, incluida la dirección eliminada (RF-03);
* acceso denegado entre roles (RNF-03).
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Direccion

Usuario = get_user_model()

# Contraseña valida para las pruebas: pasa los validadores de Django
PASSWORD = "Mascota2026"


def crear_usuario(correo, rol=Usuario.Rol.CLIENTE, nombre="Ana", apellido="López"):
    """Ayuda: crea un usuario de prueba con el rol indicado."""
    return Usuario.objects.create_user(
        correo=correo,
        password=PASSWORD,
        first_name=nombre,
        last_name=apellido,
        telefono="5512345678",
        rol=rol,
    )


# ==================================================================
# RF-01 Registro de clientes
# ==================================================================

class RegistroClienteTests(TestCase):
    """RF-01: el registro acepta datos validos y rechaza correos repetidos."""

    def test_registro_con_datos_validos_crea_la_cuenta(self):
        """Con datos validos y correo nuevo se crea la cuenta con rol CLIENTE."""
        respuesta = self.client.post(
            reverse("usuarios:registro"),
            {
                "first_name": "Estrella",
                "last_name": "De la Rosa",
                "correo": "estrella@ejemplo.com",
                "telefono": "5512345678",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )

        self.assertEqual(respuesta.status_code, 302)
        usuario = Usuario.objects.get(correo="estrella@ejemplo.com")
        self.assertEqual(usuario.rol, Usuario.Rol.CLIENTE)
        # La contraseña se guarda cifrada, nunca en texto plano (RNF-03)
        self.assertNotEqual(usuario.password, PASSWORD)
        self.assertTrue(usuario.check_password(PASSWORD))

    def test_registro_con_correo_duplicado_muestra_error(self):
        """Un correo ya registrado no crea una segunda cuenta."""
        crear_usuario("repetido@ejemplo.com")

        respuesta = self.client.post(
            reverse("usuarios:registro"),
            {
                "first_name": "Aldo",
                "last_name": "Ugalde",
                "correo": "repetido@ejemplo.com",
                "telefono": "5587654321",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(Usuario.objects.filter(correo="repetido@ejemplo.com").count(), 1)
        self.assertContains(respuesta, "Ya existe una cuenta registrada con este correo.")

    def test_registro_con_telefono_invalido_no_crea_la_cuenta(self):
        """Un teléfono con letras o de menos de 10 dígitos se rechaza."""
        respuesta = self.client.post(
            reverse("usuarios:registro"),
            {
                "first_name": "Luis",
                "last_name": "Ramírez",
                "correo": "luis@ejemplo.com",
                "telefono": "123",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Usuario.objects.filter(correo="luis@ejemplo.com").exists())


# ==================================================================
# RF-02 Inicio y cierre de sesión
# ==================================================================

class InicioSesionTests(TestCase):
    """RF-02: credenciales correctas dan acceso; las incorrectas no."""

    def setUp(self):
        self.cliente = crear_usuario("cliente@ejemplo.com")
        self.empleado = crear_usuario("empleado@ejemplo.com", Usuario.Rol.EMPLEADO)

    def test_login_correcto_lleva_a_la_pantalla_del_rol(self):
        """El cliente entra y acaba en el catálogo; el empleado, en su panel."""
        respuesta = self.client.post(
            reverse("usuarios:login"),
            {"username": "cliente@ejemplo.com", "password": PASSWORD},
            follow=True,
        )
        self.assertTrue(respuesta.context["user"].is_authenticated)
        self.assertRedirects(respuesta, reverse("catalogo:lista"))

        self.client.logout()

        respuesta = self.client.post(
            reverse("usuarios:login"),
            {"username": "empleado@ejemplo.com", "password": PASSWORD},
            follow=True,
        )
        self.assertRedirects(respuesta, reverse("pedidos:panel"))

    def test_login_incorrecto_no_da_acceso(self):
        """Con la contraseña equivocada no se inicia sesión."""
        respuesta = self.client.post(
            reverse("usuarios:login"),
            {"username": "cliente@ejemplo.com", "password": "contrasena-equivocada"},
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(respuesta.context["user"].is_authenticated)
        self.assertContains(respuesta, "El correo o la contraseña son incorrectos.")

    def test_login_de_cuenta_desactivada_no_da_acceso(self):
        """RF-04: una cuenta desactivada por el Administrador no puede entrar."""
        self.empleado.is_active = False
        self.empleado.save(update_fields=["is_active"])

        respuesta = self.client.post(
            reverse("usuarios:login"),
            {"username": "empleado@ejemplo.com", "password": PASSWORD},
        )
        self.assertFalse(respuesta.context["user"].is_authenticated)

    def test_cierre_de_sesion_invalida_la_sesion(self):
        """Tras cerrar sesión, las pantallas privadas vuelven a pedir login."""
        self.client.force_login(self.cliente)
        self.client.post(reverse("usuarios:logout"))

        respuesta = self.client.get(reverse("usuarios:perfil"))
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse("usuarios:login"), respuesta.url)


# ==================================================================
# RNF-03 Acceso denegado entre roles
# ==================================================================

class AccesoPorRolTests(TestCase):
    """RNF-03 y matriz de acceso: cada rol solo entra a lo suyo."""

    def setUp(self):
        self.cliente = crear_usuario("cliente2@ejemplo.com")
        self.administrador = crear_usuario("admin@ejemplo.com", Usuario.Rol.ADMINISTRADOR)
        self.repartidor = crear_usuario("repartidor@ejemplo.com", Usuario.Rol.REPARTIDOR)

    def test_cliente_no_entra_al_inventario(self):
        """Un cliente que abre el inventario recibe la página 403."""
        self.client.force_login(self.cliente)
        respuesta = self.client.get(reverse("catalogo:inventario"))

        self.assertEqual(respuesta.status_code, 403)
        self.assertContains(respuesta, "Acceso denegado", status_code=403)

    def test_administrador_si_entra_al_inventario(self):
        """El Administrador si tiene permiso de consultar el inventario."""
        self.client.force_login(self.administrador)
        respuesta = self.client.get(reverse("catalogo:inventario"))
        self.assertEqual(respuesta.status_code, 200)

    def test_repartidor_no_entra_a_los_reportes(self):
        """Los reportes son exclusivos del Administrador (RF-15)."""
        self.client.force_login(self.repartidor)
        respuesta = self.client.get(reverse("reportes:panel"))
        self.assertEqual(respuesta.status_code, 403)

    def test_visitante_sin_sesion_es_enviado_al_login(self):
        """Sin sesión, una pantalla protegida reenvia al inicio de sesión."""
        respuesta = self.client.get(reverse("catalogo:inventario"))

        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse("usuarios:login"), respuesta.url)


# ==================================================================
# RF-03 Perfil y direcciones
# ==================================================================

class PerfilDireccionesTests(TestCase):
    """RF-03: el perfil se edita y las direcciones se administran."""

    def setUp(self):
        self.cliente = crear_usuario("cliente3@ejemplo.com")
        self.client.force_login(self.cliente)

    def test_editar_perfil_guarda_los_cambios(self):
        """Los cambios del perfil se ven al volver a consultarlo."""
        self.client.post(
            reverse("usuarios:perfil"),
            {
                "first_name": "Ana Maria",
                "last_name": "López Díaz",
                "correo": "cliente3@ejemplo.com",
                "telefono": "5599887766",
            },
        )

        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.first_name, "Ana Maria")
        self.assertEqual(self.cliente.telefono, "5599887766")

    def test_agregar_direccion(self):
        """Una dirección nueva queda ligada al cliente que la registro."""
        self.client.post(
            reverse("usuarios:direccion_nueva"),
            {
                "calle_numero": "Av. Insurgentes 123",
                "colonia": "Centro",
                "ciudad": "Toluca",
                "codigo_postal": "50000",
                "referencias": "Porton blanco",
            },
        )

        direccion = Direccion.objects.get(usuario=self.cliente)
        self.assertEqual(direccion.ciudad, "Toluca")
        self.assertTrue(direccion.activa)

    def test_direccion_eliminada_ya_no_aparece(self):
        """Al eliminarla, la dirección desaparece de la lista del perfil."""
        direccion = Direccion.objects.create(
            usuario=self.cliente,
            calle_numero="Calle 5 #10",
            colonia="Reforma",
            ciudad="Metepec",
            codigo_postal="52140",
        )

        self.client.post(reverse("usuarios:direccion_eliminar", args=[direccion.pk]))

        direccion.refresh_from_db()
        self.assertFalse(direccion.activa)

        respuesta = self.client.get(reverse("usuarios:perfil"))
        self.assertNotContains(respuesta, "Calle 5 #10")

    def test_no_se_puede_editar_la_direccion_de_otro_usuario(self):
        """Cada cliente solo administra sus propias direcciones."""
        otro = crear_usuario("otro@ejemplo.com")
        direccion_ajena = Direccion.objects.create(
            usuario=otro,
            calle_numero="Privada del Sol 8",
            colonia="Las Flores",
            ciudad="Lerma",
            codigo_postal="52000",
        )

        respuesta = self.client.get(
            reverse("usuarios:direccion_editar", args=[direccion_ajena.pk])
        )
        self.assertEqual(respuesta.status_code, 404)


# ==================================================================
# Modelo Usuario
# ==================================================================

class ModeloUsuarioTests(TestCase):
    """Comprueba el comportamiento del modelo de usuario personalizado."""

    def test_el_correo_es_la_identidad_del_usuario(self):
        """USERNAME_FIELD debe ser el correo, no un nombre de usuario."""
        self.assertEqual(Usuario.USERNAME_FIELD, "correo")

    def test_crear_usuario_sin_correo_falla(self):
        """El correo es obligatorio para crear una cuenta."""
        with self.assertRaises(ValueError):
            Usuario.objects.create_user(correo="", password=PASSWORD)

    def test_superusuario_queda_con_rol_administrador(self):
        """El superusuario del admin de Django se crea como ADMINISTRADOR."""
        superusuario = Usuario.objects.create_superuser(
            correo="super@ejemplo.com",
            password=PASSWORD,
            first_name="Super",
            last_name="Usuario",
            telefono="5500000000",
        )
        self.assertEqual(superusuario.rol, Usuario.Rol.ADMINISTRADOR)
        self.assertTrue(superusuario.is_superuser)


# ==================================================================
# RF-04 Cuentas y roles
# ==================================================================

class CuentasYRolesTests(TestCase):
    """RF-04: solo el Administrador crea cuentas internas y las activa."""

    def setUp(self):
        self.administrador = crear_usuario("admin4@ejemplo.com", Usuario.Rol.ADMINISTRADOR)
        self.cliente = crear_usuario("cliente4@ejemplo.com")

    def test_el_administrador_crea_una_cuenta_de_empleado(self):
        """La cuenta nueva queda con el rol elegido y lista para entrar."""
        self.client.force_login(self.administrador)
        self.client.post(
            reverse("usuarios:usuario_nuevo"),
            {
                "first_name": "Jorge",
                "last_name": "Vázquez",
                "correo": "jorge@petshop.com",
                "telefono": "7225558899",
                "rol": Usuario.Rol.REPARTIDOR,
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )

        nuevo = Usuario.objects.get(correo="jorge@petshop.com")
        self.assertEqual(nuevo.rol, Usuario.Rol.REPARTIDOR)
        self.assertTrue(nuevo.is_active)

    def test_el_cliente_no_entra_a_usuarios_y_roles(self):
        """La pantalla de cuentas es exclusiva del Administrador."""
        self.client.force_login(self.cliente)
        respuesta = self.client.get(reverse("usuarios:lista_usuarios"))
        self.assertEqual(respuesta.status_code, 403)

    def test_desactivar_una_cuenta_le_quita_el_acceso(self):
        """Tras desactivarla, esa persona ya no puede iniciar sesión."""
        empleado = crear_usuario("empleado4@ejemplo.com", Usuario.Rol.EMPLEADO)

        self.client.force_login(self.administrador)
        self.client.post(reverse("usuarios:usuario_cambiar_estado", args=[empleado.pk]))

        empleado.refresh_from_db()
        self.assertFalse(empleado.is_active)

        self.client.logout()
        respuesta = self.client.post(
            reverse("usuarios:login"),
            {"username": "empleado4@ejemplo.com", "password": PASSWORD},
        )
        self.assertFalse(respuesta.context["user"].is_authenticated)

    def test_el_administrador_no_puede_desactivarse_a_si_mismo(self):
        """Evita que el Administrador se quede fuera del sistema."""
        self.client.force_login(self.administrador)
        self.client.post(
            reverse("usuarios:usuario_cambiar_estado", args=[self.administrador.pk])
        )

        self.administrador.refresh_from_db()
        self.assertTrue(self.administrador.is_active)

    def test_el_filtro_por_rol_funciona(self):
        """La lista de cuentas se puede filtrar por rol."""
        crear_usuario("vet4@ejemplo.com", Usuario.Rol.VETERINARIO)

        self.client.force_login(self.administrador)
        respuesta = self.client.get(
            reverse("usuarios:lista_usuarios"), {"rol": Usuario.Rol.VETERINARIO}
        )

        self.assertContains(respuesta, "vet4@ejemplo.com")
        self.assertNotContains(respuesta, "cliente4@ejemplo.com")
