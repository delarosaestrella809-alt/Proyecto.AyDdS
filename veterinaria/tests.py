"""
Pruebas del módulo de veterinaria (RF-16).

Cubren el caso del plan de validación de la Fase 2 ("cita en horario
ocupado rechazada") y, además, el registro de mascotas, el horario de
atención, la cancelación, la agenda del veterinario con su diagnóstico y
la gestión de servicios del administrador.
"""

from datetime import date, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from usuarios.models import Usuario

from .horarios import bloques_del_dia, momento_de
from .models import Cita, Mascota, ServicioVeterinario
from .views import crear_cita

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


def manana():
    """Ayuda: el día siguiente, para que los horarios no estén en el pasado."""
    return timezone.localdate() + timedelta(days=1)


# ==================================================================
# Horario de atención
# ==================================================================

class HorarioTests(TestCase):
    """El horario de atención es de 9 a 14 y de 16 a 19, en medias horas."""

    def test_hay_dieciseis_bloques_de_media_hora(self):
        """Diez bloques por la mañana y seis por la tarde."""
        bloques = bloques_del_dia()

        self.assertEqual(len(bloques), 16)
        self.assertEqual(bloques[0], time(9, 0))
        self.assertEqual(bloques[9], time(13, 30))   # Último de la mañana
        self.assertEqual(bloques[10], time(16, 0))   # Primero de la tarde
        self.assertEqual(bloques[-1], time(18, 30))  # Último del día

    def test_no_hay_bloques_en_la_hora_de_comida(self):
        """Entre las 14:00 y las 16:00 no se atiende."""
        bloques = bloques_del_dia()

        self.assertNotIn(time(14, 0), bloques)
        self.assertNotIn(time(14, 30), bloques)
        self.assertNotIn(time(15, 30), bloques)


# ==================================================================
# RF-16 Mascotas
# ==================================================================

class MascotaTests(TestCase):
    """El cliente registra y administra sus mascotas."""

    def setUp(self):
        self.cliente = crear_usuario("cliente@prueba.com", nombre="Laura")
        self.otro = crear_usuario("otro@prueba.com", nombre="Luis")
        self.client.force_login(self.cliente)

    def test_el_cliente_registra_una_mascota(self):
        """La mascota queda ligada a quien la registró."""
        self.client.post(
            reverse("veterinaria:mascota_nueva"),
            {
                "nombre": "Firulais",
                "especie": Mascota.Especie.PERRO,
                "raza": "Labrador",
                "peso": "22.50",
            },
        )

        mascota = Mascota.objects.get(nombre="Firulais")
        self.assertEqual(mascota.dueno, self.cliente)
        self.assertTrue(mascota.activa)

    def test_no_se_acepta_una_fecha_de_nacimiento_futura(self):
        """Una mascota no puede haber nacido mañana."""
        respuesta = self.client.post(
            reverse("veterinaria:mascota_nueva"),
            {
                "nombre": "Imposible",
                "especie": Mascota.Especie.GATO,
                "fecha_nacimiento": (timezone.localdate() + timedelta(days=5)).isoformat(),
            },
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Mascota.objects.filter(nombre="Imposible").exists())

    def test_el_cliente_solo_ve_sus_mascotas(self):
        """La pantalla no muestra mascotas de otros clientes."""
        Mascota.objects.create(dueno=self.cliente, nombre="Michi")
        Mascota.objects.create(dueno=self.otro, nombre="Rocky")

        respuesta = self.client.get(reverse("veterinaria:inicio"))

        self.assertContains(respuesta, "Michi")
        self.assertNotContains(respuesta, "Rocky")

    def test_no_se_edita_la_mascota_de_otro(self):
        """Abrir la mascota de otro cliente devuelve 404."""
        ajena = Mascota.objects.create(dueno=self.otro, nombre="Rocky")

        respuesta = self.client.get(
            reverse("veterinaria:mascota_editar", args=[ajena.pk])
        )
        self.assertEqual(respuesta.status_code, 404)

    def test_la_edad_se_calcula_de_la_fecha_de_nacimiento(self):
        """Si hay fecha de nacimiento, se muestra la edad."""
        hace_dos_anios = timezone.localdate() - timedelta(days=365 * 2 + 1)
        mascota = Mascota.objects.create(
            dueno=self.cliente, nombre="Veterano", fecha_nacimiento=hace_dos_anios
        )

        self.assertIn("2 años", mascota.edad)

    def test_sin_fecha_de_nacimiento_no_hay_edad(self):
        """La fecha es opcional y entonces la edad queda vacía."""
        mascota = Mascota.objects.create(dueno=self.cliente, nombre="Sin datos")
        self.assertIsNone(mascota.edad)


# ==================================================================
# RF-16 Agendar citas
# ==================================================================

class AgendarCitaTests(TestCase):
    """Agendar respeta el horario, la disponibilidad y las fechas."""

    def setUp(self):
        self.cliente = crear_usuario("cliente2@prueba.com", nombre="Laura")
        self.veterinario = crear_usuario(
            "vet@prueba.com", Usuario.Rol.VETERINARIO, nombre="Ricardo"
        )
        self.mascota = Mascota.objects.create(dueno=self.cliente, nombre="Firulais")
        self.servicio = ServicioVeterinario.objects.create(
            nombre="Consulta general",
            descripcion="Revisión completa.",
            duracion_min=30,
            precio=Decimal("350.00"),
        )
        self.dia = manana()
        self.client.force_login(self.cliente)

    def test_se_agenda_una_cita_en_un_horario_libre(self):
        """La cita queda agendada con el veterinario disponible."""
        cita = crear_cita(
            mascota=self.mascota,
            servicio=self.servicio,
            dia=self.dia,
            hora=time(10, 0),
            motivo="Revisión de rutina",
        )

        self.assertEqual(cita.estado, Cita.Estado.AGENDADA)
        self.assertEqual(cita.veterinario, self.veterinario)
        self.assertEqual(timezone.localtime(cita.fecha_hora).hour, 10)

    def test_una_cita_en_horario_ocupado_se_rechaza(self):
        """
        RF-16: no hay dos citas a la misma hora con el mismo veterinario.

        Con un solo veterinario activo, el segundo intento no encuentra a
        nadie libre y se rechaza.
        """
        crear_cita(
            mascota=self.mascota,
            servicio=self.servicio,
            dia=self.dia,
            hora=time(11, 0),
            motivo="Primera cita",
        )

        otra_mascota = Mascota.objects.create(dueno=self.cliente, nombre="Michi")
        with self.assertRaises(ValidationError):
            crear_cita(
                mascota=otra_mascota,
                servicio=self.servicio,
                dia=self.dia,
                hora=time(11, 0),
                motivo="Segunda cita a la misma hora",
            )

        self.assertEqual(Cita.objects.count(), 1)

    def test_con_dos_veterinarios_si_caben_dos_citas_a_la_misma_hora(self):
        """El horario se libera si hay otro veterinario disponible."""
        crear_usuario("vet2@prueba.com", Usuario.Rol.VETERINARIO, nombre="Sofia")

        primera = crear_cita(
            mascota=self.mascota,
            servicio=self.servicio,
            dia=self.dia,
            hora=time(12, 0),
            motivo="Una",
        )
        segunda = crear_cita(
            mascota=Mascota.objects.create(dueno=self.cliente, nombre="Michi"),
            servicio=self.servicio,
            dia=self.dia,
            hora=time(12, 0),
            motivo="Otra",
        )

        self.assertNotEqual(primera.veterinario, segunda.veterinario)
        self.assertEqual(Cita.objects.count(), 2)

    def test_no_se_agenda_en_un_horario_que_ya_paso(self):
        """Los bloques de días anteriores no se pueden tomar."""
        ayer = timezone.localdate() - timedelta(days=1)

        with self.assertRaises(ValidationError):
            crear_cita(
                mascota=self.mascota,
                servicio=self.servicio,
                dia=ayer,
                hora=time(10, 0),
                motivo="Cita en el pasado",
            )

    def test_la_cuadricula_marca_el_horario_ocupado(self):
        """El bloque tomado deja de ofrecerse en la pantalla."""
        crear_cita(
            mascota=self.mascota,
            servicio=self.servicio,
            dia=self.dia,
            hora=time(9, 30),
            motivo="Ocupando el horario",
        )

        respuesta = self.client.get(
            reverse("veterinaria:agendar"),
            {
                "mascota": self.mascota.pk,
                "servicio": self.servicio.pk,
                "fecha": self.dia.isoformat(),
            },
        )

        cuadricula = {bloque["hora"]: bloque for bloque in respuesta.context["cuadricula"]}
        self.assertFalse(cuadricula[time(9, 30)]["libre"])
        self.assertTrue(cuadricula[time(10, 0)]["libre"])

    def test_cancelar_una_cita_libera_el_horario(self):
        """Tras cancelar, ese bloque vuelve a estar disponible."""
        cita = crear_cita(
            mascota=self.mascota,
            servicio=self.servicio,
            dia=self.dia,
            hora=time(13, 0),
            motivo="Se va a cancelar",
        )

        self.client.post(reverse("veterinaria:cancelar_cita", args=[cita.pk]))

        cita.refresh_from_db()
        self.assertEqual(cita.estado, Cita.Estado.CANCELADA)

        # Y el horario se puede volver a tomar
        nueva = crear_cita(
            mascota=self.mascota,
            servicio=self.servicio,
            dia=self.dia,
            hora=time(13, 0),
            motivo="Aprovechando el hueco",
        )
        self.assertEqual(nueva.estado, Cita.Estado.AGENDADA)

    def test_un_servicio_dado_de_baja_no_se_ofrece(self):
        """Los servicios inactivos desaparecen del formulario."""
        self.servicio.activo = False
        self.servicio.save(update_fields=["activo"])

        respuesta = self.client.get(reverse("veterinaria:agendar"))
        opciones = respuesta.context["buscador"].fields["servicio"].queryset

        self.assertEqual(opciones.count(), 0)


# ==================================================================
# RF-16 Agenda del veterinario
# ==================================================================

class AgendaVeterinarioTests(TestCase):
    """El veterinario ve su agenda del día y registra el diagnóstico."""

    def setUp(self):
        self.cliente = crear_usuario("cliente3@prueba.com", nombre="Laura")
        self.veterinario = crear_usuario(
            "vet3@prueba.com", Usuario.Rol.VETERINARIO, nombre="Ricardo"
        )
        self.otro_veterinario = crear_usuario(
            "vet4@prueba.com", Usuario.Rol.VETERINARIO, nombre="Sofia"
        )
        self.mascota = Mascota.objects.create(dueno=self.cliente, nombre="Firulais")
        self.servicio = ServicioVeterinario.objects.create(
            nombre="Vacunación",
            descripcion="Esquema de vacunas.",
            duracion_min=30,
            precio=Decimal("420.00"),
        )
        self.dia = manana()
        self.cita = Cita.objects.create(
            mascota=self.mascota,
            servicio=self.servicio,
            veterinario=self.veterinario,
            fecha_hora=momento_de(self.dia, time(10, 0)),
            motivo="Le toca su vacuna",
        )

    def test_el_veterinario_solo_ve_sus_citas(self):
        """La agenda no muestra las citas de otro veterinario."""
        Cita.objects.create(
            mascota=self.mascota,
            servicio=self.servicio,
            veterinario=self.otro_veterinario,
            fecha_hora=momento_de(self.dia, time(11, 0)),
            motivo="Cita de otro veterinario",
        )

        self.client.force_login(self.veterinario)
        respuesta = self.client.get(
            reverse("veterinaria:agenda"), {"fecha": self.dia.isoformat()}
        )

        self.assertContains(respuesta, "Le toca su vacuna")
        self.assertNotContains(respuesta, "Cita de otro veterinario")

    def test_la_agenda_solo_muestra_el_dia_elegido(self):
        """Las citas de otros días no aparecen."""
        Cita.objects.create(
            mascota=self.mascota,
            servicio=self.servicio,
            veterinario=self.veterinario,
            fecha_hora=momento_de(self.dia + timedelta(days=3), time(10, 0)),
            motivo="Cita de otro día",
        )

        self.client.force_login(self.veterinario)
        respuesta = self.client.get(
            reverse("veterinaria:agenda"), {"fecha": self.dia.isoformat()}
        )

        self.assertContains(respuesta, "Le toca su vacuna")
        self.assertNotContains(respuesta, "Cita de otro día")

    def test_registrar_el_diagnostico_deja_la_cita_atendida(self):
        """RF-16: al guardar el diagnóstico la cita pasa a «Atendida»."""
        self.client.force_login(self.veterinario)
        self.client.post(
            reverse("veterinaria:registrar_diagnostico", args=[self.cita.pk]),
            {"diagnostico": "Mascota sana. Se aplicó la vacuna múltiple."},
        )

        self.cita.refresh_from_db()
        self.assertEqual(self.cita.estado, Cita.Estado.ATENDIDA)
        self.assertIn("vacuna múltiple", self.cita.diagnostico)

    def test_otro_veterinario_no_registra_el_diagnostico(self):
        """Solo el veterinario de la cita puede escribir su diagnóstico."""
        self.client.force_login(self.otro_veterinario)
        self.client.post(
            reverse("veterinaria:registrar_diagnostico", args=[self.cita.pk]),
            {"diagnostico": "Intento indebido"},
        )

        self.cita.refresh_from_db()
        self.assertEqual(self.cita.estado, Cita.Estado.AGENDADA)
        self.assertEqual(self.cita.diagnostico, "")

    def test_no_se_registra_dos_veces_el_diagnostico(self):
        """Una cita ya atendida no se vuelve a modificar."""
        self.cita.registrar_diagnostico("Primer diagnóstico", self.veterinario)

        with self.assertRaises(ValidationError):
            self.cita.registrar_diagnostico("Segundo intento", self.veterinario)

    def test_el_cliente_no_entra_a_la_agenda(self):
        """La agenda es exclusiva del rol Veterinario."""
        self.client.force_login(self.cliente)
        respuesta = self.client.get(reverse("veterinaria:agenda"))
        self.assertEqual(respuesta.status_code, 403)

    def test_el_cliente_ve_el_diagnostico_de_su_mascota(self):
        """RF-16: el diagnóstico queda a la vista del dueño."""
        self.cita.registrar_diagnostico(
            "Mascota sana. Regresar en seis meses.", self.veterinario
        )

        self.client.force_login(self.cliente)
        respuesta = self.client.get(reverse("veterinaria:inicio"))

        self.assertContains(respuesta, "Regresar en seis meses")


# ==================================================================
# RF-16 Gestión de servicios (Administrador)
# ==================================================================

class ServiciosTests(TestCase):
    """Solo el Administrador da de alta y de baja los servicios."""

    def setUp(self):
        self.administrador = crear_usuario(
            "admin@prueba.com", Usuario.Rol.ADMINISTRADOR, nombre="Estrella"
        )
        self.cliente = crear_usuario("cliente4@prueba.com")
        self.servicio = ServicioVeterinario.objects.create(
            nombre="Estética",
            descripcion="Baño y corte.",
            duracion_min=60,
            precio=Decimal("450.00"),
        )

    def test_el_administrador_da_de_alta_un_servicio(self):
        """El servicio nuevo queda listo para ofrecerse."""
        self.client.force_login(self.administrador)
        self.client.post(
            reverse("veterinaria:servicio_nuevo"),
            {
                "nombre": "Radiografía",
                "descripcion": "Estudio de imagen.",
                "duracion_min": "30",
                "precio": "600.00",
                "activo": "on",
            },
        )

        servicio = ServicioVeterinario.objects.get(nombre="Radiografía")
        self.assertTrue(servicio.activo)

    def test_no_se_repiten_los_nombres_de_servicio(self):
        """Dos servicios no pueden llamarse igual."""
        self.client.force_login(self.administrador)
        respuesta = self.client.post(
            reverse("veterinaria:servicio_nuevo"),
            {
                "nombre": "estética",
                "descripcion": "Duplicado.",
                "duracion_min": "60",
                "precio": "450.00",
            },
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(ServicioVeterinario.objects.count(), 1)

    def test_dar_de_baja_no_borra_el_servicio(self):
        """La baja solo cambia activo=False."""
        self.client.force_login(self.administrador)
        self.client.post(
            reverse("veterinaria:servicio_cambiar_estado", args=[self.servicio.pk])
        )

        self.servicio.refresh_from_db()
        self.assertFalse(self.servicio.activo)
        self.assertTrue(ServicioVeterinario.objects.filter(pk=self.servicio.pk).exists())

    def test_el_cliente_no_gestiona_servicios(self):
        """La gestión de servicios es exclusiva del Administrador."""
        self.client.force_login(self.cliente)
        respuesta = self.client.get(reverse("veterinaria:servicios"))
        self.assertEqual(respuesta.status_code, 403)
