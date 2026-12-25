"""Comprobación de los datos que llegan del navegador.

La pantalla ya limita lo que se puede escribir, pero quien decide es el
servidor: una cantidad negativa en una venta sumaría existencias.
"""

import math

from flask import request

TEXTO_MAXIMO = 100


class DatoInvalido(ValueError):
    """Dato que no se puede aceptar. Su mensaje se muestra a la persona."""


def cuerpo_json():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        raise DatoInvalido("Los datos enviados no son válidos.")
    return datos


def texto(valor, campo, maximo=TEXTO_MAXIMO):
    limpio = valor.strip() if isinstance(valor, str) else ""
    if not limpio:
        raise DatoInvalido(f"Falta completar: {campo}.")
    if len(limpio) > maximo:
        raise DatoInvalido(f"Es demasiado largo ({maximo} letras como máximo): {campo}.")
    return limpio


def numero(valor, campo):
    """Número real, finito y no negativo."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise DatoInvalido(f"Debe ser un número: {campo}.")
    if not math.isfinite(valor) or valor < 0:
        raise DatoInvalido(f"No puede ser negativo: {campo}.")
    return float(valor)


def numero_opcional(valor, campo):
    """Como `numero`, pero un campo vacío cuenta como cero."""
    return 0.0 if valor in (None, "") else numero(valor, campo)


def entero(valor, campo, minimo=0):
    if numero(valor, campo) % 1 or valor < minimo:
        raise DatoInvalido(f"Debe ser un número entero desde {minimo}: {campo}.")
    return int(valor)
