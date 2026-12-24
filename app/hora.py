"""La hora del negocio.

La base guarda cada venta en UTC. Perú está siempre cinco horas por detrás y
no cambia de hora en verano, así que basta un desfase fijo: sin convertir, una
venta de las 8 de la noche aparecería en el día siguiente.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func

DESFASE_PERU = timedelta(hours=-5)
# El mismo desfase, escrito como lo entienden las funciones de fecha de SQLite.
DESFASE_SQLITE = "-5 hours"


def ahora_utc():
    """Momento actual en UTC, sin zona, como lo guarda la columna."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def a_hora_peru(momento_utc):
    return momento_utc + DESFASE_PERU


def hoy_peru():
    return a_hora_peru(ahora_utc()).date()


def dia_peru(columna):
    """Expresión SQL con el día peruano (AAAA-MM-DD) de una columna en UTC."""
    return func.date(columna, DESFASE_SQLITE)
