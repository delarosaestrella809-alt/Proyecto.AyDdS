"""
Modelos del módulo de veterinaria (RF-16).

Entidades: ServicioVeterinario, Mascota y Cita.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from usuarios.models import Usuario


class ServicioVeterinario(models.Model):
    """
    Servicio que ofrece la veterinaria (RF-16).

    Los servicios base son: consulta general, vacunación, desparasitación y
    estética. Solo el Administrador los da de alta y de baja.
    """

    nombre = models.CharField("nombre", max_length=100, unique=True)
    descripcion = models.TextField("descripción", max_length=500)
    duracion_min = models.PositiveIntegerField(
        "duración en minutos",
        default=30,
        help_text="La agenda trabaja en bloques de 30 minutos.",
    )
    precio = models.DecimalField(
        "precio",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"), "El precio debe ser mayor que cero.")],
    )
    activo = models.BooleanField(
        "activo",
        default=True,
        help_text="Si se desmarca, el servicio deja de ofrecerse al agendar.",
    )

    class Meta:
        db_table = "servicio_veterinario"
        verbose_name = "servicio veterinario"
        verbose_name_plural = "servicios veterinarios"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Mascota(models.Model):
    """
    Mascota registrada por un cliente (RF-16).

    No se borra de la base: al "eliminarla" se marca activa=False, porque
    sus citas anteriores tienen que seguir existiendo con su diagnóstico.
    """

    class Especie(models.TextChoices):
        PERRO = "PERRO", "Perro"
        GATO = "GATO", "Gato"
        OTRO = "OTRO", "Otra especie"

    dueno = models.ForeignKey(
        Usuario,
        on_delete=models.CASCADE,
        related_name="mascotas",
        verbose_name="dueño",
    )
    nombre = models.CharField("nombre", max_length=60)
    especie = models.CharField(
        "especie", max_length=10, choices=Especie.choices, default=Especie.PERRO
    )
    raza = models.CharField("raza", max_length=60, blank=True)
    fecha_nacimiento = models.DateField(
        "fecha de nacimiento",
        null=True,
        blank=True,
        help_text="Opcional. Sirve para calcular la edad.",
    )
    peso = models.DecimalField(
        "peso en kilos",
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"), "El peso debe ser mayor que cero.")],
    )
    activa = models.BooleanField("activa", default=True)

    class Meta:
        db_table = "mascota"
        verbose_name = "mascota"
        verbose_name_plural = "mascotas"
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.get_especie_display()})"

    @property
    def edad(self):
        """Edad en años y meses; None si no se registró la fecha."""
        if not self.fecha_nacimiento:
            return None

        hoy = timezone.localdate()
        meses = (hoy.year - self.fecha_nacimiento.year) * 12 + (
            hoy.month - self.fecha_nacimiento.month
        )
        if hoy.day < self.fecha_nacimiento.day:
            meses -= 1
        meses = max(meses, 0)

        anios, resto = divmod(meses, 12)
        if anios and resto:
            return f"{anios} año{'s' if anios != 1 else ''} y {resto} mes{'es' if resto != 1 else ''}"
        if anios:
            return f"{anios} año{'s' if anios != 1 else ''}"
        return f"{resto} mes{'es' if resto != 1 else ''}"


class Cita(models.Model):
    """
    Cita de una mascota con el veterinario (RF-16).

    Dos citas no pueden coincidir en el mismo instante con el mismo
    veterinario: lo impide una restricción de unicidad en la base de
    datos, además de la comprobación que hace la vista al confirmar.
    """

    class Estado(models.TextChoices):
        AGENDADA = "AGENDADA", "Agendada"
        ATENDIDA = "ATENDIDA", "Atendida"
        CANCELADA = "CANCELADA", "Cancelada"

    mascota = models.ForeignKey(
        Mascota,
        on_delete=models.PROTECT,
        related_name="citas",
        verbose_name="mascota",
    )
    servicio = models.ForeignKey(
        ServicioVeterinario,
        on_delete=models.PROTECT,
        related_name="citas",
        verbose_name="servicio",
    )
    veterinario = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        related_name="citas_atendidas",
        verbose_name="veterinario",
    )
    fecha_hora = models.DateTimeField("fecha y hora", db_index=True)
    motivo = models.TextField("motivo de la consulta", max_length=500)
    estado = models.CharField(
        "estado",
        max_length=12,
        choices=Estado.choices,
        default=Estado.AGENDADA,
        db_index=True,
    )
    diagnostico = models.TextField(
        "diagnóstico",
        max_length=1000,
        blank=True,
        help_text="Lo escribe el veterinario cuando atiende la cita.",
    )
    horario_ocupado = models.DateTimeField(
        "horario que ocupa",
        null=True,
        blank=True,
        editable=False,
        help_text=(
            "Copia de fecha_hora mientras la cita sigue agendada. Queda en "
            "nulo al cancelarla, y así el horario vuelve a quedar libre."
        ),
    )

    class Meta:
        db_table = "cita"
        verbose_name = "cita"
        verbose_name_plural = "citas"
        ordering = ["fecha_hora"]
        constraints = [
            # Un veterinario no puede tener dos citas a la misma hora.
            #
            # La restricción va sobre horario_ocupado y no sobre fecha_hora
            # porque una cita cancelada tiene que liberar su bloque: al
            # cancelarla ese campo queda en nulo, y MariaDB permite tantos
            # nulos como haga falta en un índice único.
            models.UniqueConstraint(
                fields=["veterinario", "horario_ocupado"],
                name="cita_unica_por_veterinario",
            ),
        ]

    def __str__(self):
        return f"{self.mascota.nombre} con {self.veterinario.nombre_completo}"

    def save(self, *args, **kwargs):
        """Mantiene al día el horario que la cita ocupa."""
        self.horario_ocupado = (
            self.fecha_hora if self.estado == self.Estado.AGENDADA else None
        )

        # Si se guardan solo algunos campos, hay que incluir este
        campos = kwargs.get("update_fields")
        if campos is not None:
            kwargs["update_fields"] = set(campos) | {"horario_ocupado"}

        return super().save(*args, **kwargs)

    # ----------------------------------------------------------
    # Reglas de la cita
    # ----------------------------------------------------------

    @property
    def esta_agendada(self):
        return self.estado == self.Estado.AGENDADA

    @property
    def ya_paso(self):
        """True si la hora de la cita quedó atrás."""
        return self.fecha_hora <= timezone.now()

    @property
    def se_puede_cancelar(self):
        """El cliente cancela mientras la cita siga agendada y no haya pasado."""
        return self.esta_agendada and not self.ya_paso

    def registrar_diagnostico(self, texto, veterinario):
        """
        Guarda el diagnóstico y deja la cita como atendida (RF-16).

        Solo el veterinario de la cita puede registrarlo, y únicamente
        mientras la cita siga agendada.
        """
        if self.veterinario_id != veterinario.pk:
            raise ValidationError("Esta cita no está en tu agenda.")
        if not self.esta_agendada:
            raise ValidationError(
                f"La cita ya está «{self.get_estado_display()}» y no se puede modificar."
            )
        if not texto.strip():
            raise ValidationError("Escribe el diagnóstico antes de guardar.")

        self.diagnostico = texto.strip()
        self.estado = self.Estado.ATENDIDA
        self.save(update_fields=["diagnostico", "estado"])
        return self

    def cancelar(self):
        """Cancela la cita y libera el horario (RF-16)."""
        if not self.se_puede_cancelar:
            raise ValidationError("Esta cita ya no se puede cancelar.")

        self.estado = self.Estado.CANCELADA
        self.save(update_fields=["estado"])
        return self
