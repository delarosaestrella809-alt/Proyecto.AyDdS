"""
Horario de atención de la veterinaria (RF-16).

La clínica atiende de 9:00 a 14:00 y de 16:00 a 19:00, en bloques de 30
minutos. Aquí se arma esa lista de bloques y se calcula cuáles siguen
libres en una fecha dada.
"""

from datetime import date, datetime, time, timedelta

from django.utils import timezone

# Tramos de atención: (hora de inicio, hora de cierre)
TRAMOS = [
    (time(9, 0), time(14, 0)),
    (time(16, 0), time(19, 0)),
]

# Cada cita ocupa media hora
MINUTOS_POR_BLOQUE = 30


def bloques_del_dia():
    """
    Devuelve las horas en las que se puede agendar, como objetos time.

    Son 16 bloques: diez por la mañana (9:00 a 13:30) y seis por la tarde
    (16:00 a 18:30). La última cita de cada tramo empieza media hora antes
    del cierre, para que alcance a terminar.
    """
    horas = []
    for inicio, cierre in TRAMOS:
        momento = datetime.combine(date.today(), inicio)
        limite = datetime.combine(date.today(), cierre)
        while momento + timedelta(minutes=MINUTOS_POR_BLOQUE) <= limite:
            horas.append(momento.time())
            momento += timedelta(minutes=MINUTOS_POR_BLOQUE)
    return horas


def momento_de(dia, hora):
    """Une una fecha y una hora en un instante con zona horaria."""
    zona = timezone.get_current_timezone()
    return datetime.combine(dia, hora).replace(tzinfo=zona)


def ya_paso(dia, hora):
    """True si ese bloque quedó en el pasado y ya no se puede agendar."""
    return momento_de(dia, hora) <= timezone.localtime()


def agenda_del_dia(dia, veterinarios, citas_ocupadas):
    """
    Arma la cuadrícula de horarios de un día (RF-16).

    Recibe la fecha, la lista de veterinarios activos y los pares
    (veterinario, instante) que ya están ocupados. Devuelve una lista de
    diccionarios, uno por bloque, con la hora, si está libre, el motivo
    cuando no lo está y qué veterinario quedaría asignado.

    Un bloque está libre mientras quede al menos un veterinario sin cita a
    esa hora, porque el sistema asigna al primero disponible.
    """
    cuadricula = []

    for hora in bloques_del_dia():
        instante = momento_de(dia, hora)

        if ya_paso(dia, hora):
            cuadricula.append(
                {"hora": hora, "libre": False, "motivo": "Ya pasó", "veterinario": None}
            )
            continue

        disponible = next(
            (
                veterinario
                for veterinario in veterinarios
                if (veterinario.pk, instante) not in citas_ocupadas
            ),
            None,
        )

        cuadricula.append(
            {
                "hora": hora,
                "libre": disponible is not None,
                "motivo": "" if disponible else "Ocupado",
                "veterinario": disponible,
            }
        )

    return cuadricula
