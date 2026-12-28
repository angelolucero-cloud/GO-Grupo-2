"""Reglas de despacho: la línea base contra la que se compara el método exacto (5_Secuenciamiento, reglas).

EDD y WSPT no miran las limpiezas. ATCS y campañas sí.
"""

from __future__ import annotations

from itertools import permutations
from math import exp

from ..comun.cambios import Cambios
from ..comun.datos import FAMILIAS
from .calendario import Calendario
from .simulador import Programa, simular
from .trabajos import HORA, Trabajo

SIN_FECHA = 10**12


def edd(trabajos: list[Trabajo]) -> list[Trabajo]:
    """Earliest Due Date: primero lo que vence antes. A igual fecha, el de mayor prioridad."""
    return sorted(trabajos, key=lambda j: (j.vence or SIN_FECHA, -j.peso, j.id))


def wspt(trabajos: list[Trabajo]) -> list[Trabajo]:
    """Weighted Shortest Processing Time: menor p_j/w_j primero. El saldo no tiene peso y va al final."""
    return sorted(trabajos, key=lambda j: (j.duracion / j.peso if j.peso else float("inf"), j.vence or SIN_FECHA, j.id))


def atcs(
    trabajos: list[Trabajo], cal: Calendario, cambios: Cambios, k1: float, k2: float, estado: str | None = None
) -> list[Trabajo]:
    """Apparent Tardiness Cost with Setups: el índice ATC de la clase, con un castigo por la limpieza que exige.

    I_j(t) = (w_j/p_j) · exp(−max{d_j − p_j − t, 0}/(k1·p̄)) · exp(−s_ij/(k2·s̄))
    Se recalcula cada vez que la línea queda libre. t y d_j van en tiempo de trabajo.
    """
    p_media = sum(j.duracion for j in trabajos) / len(trabajos)
    productos = sorted({j.sku for j in trabajos})
    s_media = (
        HORA
        * sum(cambios.horas(a, b) for a in productos for b in productos if a != b)
        / max(len(productos) * (len(productos) - 1), 1)
    )
    pendientes, orden, t, anterior = list(trabajos), [], 0, estado

    def indice(j: Trabajo) -> tuple:
        s = cambios.horas(anterior, j.sku) * HORA
        if not j.es_pedido:  # el saldo no tiene urgencia: solo compite por limpieza
            return (0, -s, j.id)
        holgura = max(cal.trabajo_hasta(j.vence) - j.duracion - t, 0)
        return (1, j.peso / (j.duracion / HORA) * exp(-holgura / (k1 * p_media)) * exp(-s / (k2 * s_media)), j.id)

    while pendientes:
        mejor = max(pendientes, key=indice)
        pendientes.remove(mejor)
        orden.append(mejor)
        inicio = cal.acomodar_preparacion(t, round(cambios.horas(anterior, mejor.sku) * HORA))
        t = min(
            (inicio if inicio is not None else cal.total) + round(cambios.horas(anterior, mejor.sku) * HORA) + mejor.duracion,
            cal.total,
        )
        anterior = mejor.sku
    return orden


def campanas(trabajos: list[Trabajo], orden_familias: tuple[str, ...], cambios: Cambios) -> list[Trabajo]:
    """Una campaña por familia, en el orden pedido. Adentro: formatos juntos y, en cada formato, por fecha."""
    primera = {}
    for j in trabajos:
        clave = (cambios.familia[j.sku], j.sku)
        primera[clave] = min(primera.get(clave, SIN_FECHA), j.vence or SIN_FECHA)
    return sorted(
        trabajos,
        key=lambda j: (
            orden_familias.index(cambios.familia[j.sku]),
            primera[cambios.familia[j.sku], j.sku],
            j.sku,
            j.vence or SIN_FECHA,
            -j.peso,
            j.id,
        ),
    )


def evaluar_campanas(
    trabajos: list[Trabajo], cal: Calendario, cambios: Cambios, estado: str | None = None
) -> dict[tuple, Programa]:
    """Prueba los seis órdenes posibles de las tres familias."""
    presentes = [f for f in FAMILIAS if any(cambios.familia[j.sku] == f for j in trabajos)]
    return {o: simular(campanas(trabajos, o, cambios), cal, cambios, estado) for o in permutations(presentes)}


def clave_de_calidad(p: Programa) -> tuple:
    """Para comparar programas: primero terminar todo, después ∑w·T y después horas de preparación."""
    return (sum(p.pendiente.values()), round(p.atraso_ponderado, 6), p.horas_preparacion)
