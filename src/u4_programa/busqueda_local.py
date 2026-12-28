"""Mejora un programa cambiando bloques de lugar, mientras el resultado mejore.

La programación dinámica entrega la preparación más barata, pero entre dos órdenes con la misma preparación no ve cuál
calza mejor con el cierre de los turnos. Este paso prueba los vecinos de un orden y mide cada uno con sus horas extra
exactas. No demuestra nada por sí solo: la cota la pone 'exacto.py'.
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import chain, groupby

from .simulador import Programa
from .trabajos import Trabajo

Bloque = list[Trabajo]  # trabajos seguidos del mismo producto


def pulir(programa: Programa, evaluar: Callable[[list[Trabajo]], Programa], clave: Callable[[Programa], tuple]) -> Programa:
    """Avanza siempre al mejor vecino. Termina cuando ninguno es estrictamente mejor."""
    mejor = programa
    while True:
        candidatos = [p for p in map(evaluar, _vecinos(mejor.orden)) if p.completo]
        siguiente = min(candidatos, key=clave, default=mejor)
        if clave(siguiente) >= clave(mejor):
            return mejor
        mejor = siguiente


def _vecinos(orden: list[Trabajo]) -> list[list[Trabajo]]:
    """Tres movimientos: llevar un bloque a otro lugar, intercambiar dos bloques y sacar un trabajo de su bloque."""
    bloques = [list(grupo) for _, grupo in groupby(orden, key=lambda j: j.sku)]
    nuevos = [_mover(bloques, i, k) for i in range(len(bloques)) for k in range(len(bloques)) if i != k]
    for i in range(len(bloques)):
        for k in range(i + 1, len(bloques)):
            cambiado = list(bloques)
            cambiado[i], cambiado[k] = bloques[k], bloques[i]
            nuevos.append(cambiado)
    sueltos = [[j] for j in orden]
    nuevos += [_mover(sueltos, i, k) for i in range(len(orden)) for k in range(len(orden)) if i != k]
    return [_por_fecha(list(chain.from_iterable(n))) for n in nuevos]


def _mover(bloques: list[Bloque], desde: int, hasta: int) -> list[Bloque]:
    resto = bloques[:desde] + bloques[desde + 1 :]
    return resto[:hasta] + [bloques[desde]] + resto[hasta:]


def _por_fecha(orden: list[Trabajo]) -> list[Trabajo]:
    """Dentro de un bloque no hay limpiezas: ahí conviene ir por fecha y dejar el saldo al final."""
    en_orden: list[Trabajo] = []
    for _, grupo in groupby(orden, key=lambda j: j.sku):
        en_orden += sorted(grupo, key=lambda j: (not j.es_pedido, j.vence or 0, -j.peso, j.id))
    return en_orden
