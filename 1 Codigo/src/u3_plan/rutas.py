"""Vuelve a costear un plan ya hecho, con las limpiezas reales y sin cambiar ninguna cantidad.

Si las cantidades están fijas, cada máquina se puede mirar por separado. Queda una sola decisión: en qué
orden pasan los productos cada semana. Se resuelve con programación dinámica semana a semana: para cada
estado final posible se guarda la forma más barata de llegar a él. No usa ningún solver.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations

import pandas as pd

from ..comun.datos import FAMILIAS
from .modelo import Solucion
from .parametros import Parametros
from .verificador import horas_produccion


class LimpiezasNoCaben(ValueError):
    """Las cantidades de un plan no se pueden producir: sus limpiezas reales no caben en alguna semana."""


@dataclass(frozen=True)
class SemanaProgramada:
    """Una semana que ya tiene programa detallado: no se elige el orden, se usa el que exigen los pedidos y sus fechas.

    Todo depende de con qué producto amanece la línea el lunes; por eso son diccionarios {producto del lunes: valor}.
    """

    semana: int
    horas: dict  # h de limpiezas y cambios del programa, más las que la línea espera aunque pague turno extra
    pesos: dict  # CLP de esa preparación, más las multas por atraso
    termina: dict  # producto con que la línea queda el viernes

    def con(self, lunes: str, horas: float, pesos: float, termina: str) -> "SemanaProgramada":
        """Copia con lo que exige el programa cuando la línea amanece en 'lunes'."""
        return SemanaProgramada(
            self.semana, {**self.horas, lunes: horas}, {**self.pesos, lunes: pesos}, {**self.termina, lunes: termina}
        )

    def sin(self, lunes: str) -> "SemanaProgramada":
        """Copia sin ese producto: si la línea amanece así, la semana no se puede programar."""
        quitar = lambda d: {k: v for k, v in d.items() if k != lunes}
        return SemanaProgramada(self.semana, quitar(self.horas), quitar(self.pesos), quitar(self.termina))


@dataclass(frozen=True)
class SemanaDeRuta:
    """Lo que pasó en una máquina en una semana."""

    semana: int
    viene_de: str
    orden: tuple[str, ...]
    queda_en: str
    horas_al_partir: float  # limpieza del lunes, si el estado heredado no sirve
    horas_dentro: float  # limpiezas entre productos de la misma semana
    horas_al_cierre: float  # limpieza del viernes para dejar lista la semana siguiente
    costo_preparacion: float
    extra: float
    costo_extra: float
    programada: bool = False  # verdadero si el orden viene del programa detallado

    @property
    def horas(self) -> float:
        return self.horas_al_partir + self.horas_dentro + self.horas_al_cierre


def mejor_ruta(
    activos: dict[int, list[str]],
    estados: list[str],
    horas: dict,
    pesos: dict,
    produccion_h: dict[int, float],
    regular: dict[int, float],
    extra_max: dict[int, float],
    tarifa: dict[int, float],
    programada: SemanaProgramada | None = None,
    nombre: str = "la máquina",
) -> list[SemanaDeRuta]:
    """Orden de mínimo costo (limpiezas + horas extra) para las 13 semanas de una máquina.

    El estado antes de la semana 1 se deja libre, igual que en el modelo, porque el caso no lo entrega.
    'programada': semana que ya tiene programa detallado; ahí el orden no se elige.
    """
    h = {**horas, **{(a, a): 0.0 for a in estados}}
    k = {**pesos, **{(a, a): 0.0 for a in estados}}
    mejores: dict[str, tuple[float, list[SemanaDeRuta]]] = {a: (0.0, []) for a in estados}
    for t in sorted(activos):
        nuevos: dict[str, tuple[float, list[SemanaDeRuta]]] = {}
        for origen, (acumulado, camino) in mejores.items():
            if programada and t == programada.semana:
                if origen in programada.horas:
                    prep, final = programada.horas[origen], programada.termina[origen]
                    extra = max(0.0, produccion_h[t] + prep - regular[t])
                    total = acumulado + programada.pesos[origen] + extra * tarifa[t]
                    if extra <= extra_max[t] + 1e-6 and (final not in nuevos or total < nuevos[final][0] - 1e-6):
                        nuevos[final] = (
                            total,
                            camino
                            + [
                                SemanaDeRuta(
                                    t,
                                    origen,
                                    tuple(sorted(activos[t])),
                                    final,
                                    0.0,
                                    prep,
                                    0.0,
                                    programada.pesos[origen],
                                    extra,
                                    extra * tarifa[t],
                                    True,
                                )
                            ],
                        )
                continue
            for orden in permutations(sorted(activos[t])) if activos[t] else [()]:
                primero, ultimo = (orden[0], orden[-1]) if orden else (origen, origen)
                pares = list(zip(orden, orden[1:]))
                partir, dentro = h[origen, primero], sum(h[a, b] for a, b in pares)
                costo_base = k[origen, primero] + sum(k[a, b] for a, b in pares)
                for final in estados:  # la limpieza entre semanas también puede hacerse el viernes
                    cierre = h[ultimo, final]
                    extra = max(0.0, produccion_h[t] + partir + dentro + cierre - regular[t])
                    if extra > extra_max[t] + 1e-6:
                        continue
                    costo_prep = costo_base + k[ultimo, final]
                    total = acumulado + costo_prep + extra * tarifa[t]
                    if final not in nuevos or total < nuevos[final][0] - 1e-6:
                        nuevos[final] = (
                            total,
                            camino
                            + [
                                SemanaDeRuta(
                                    t, origen, orden, final, partir, dentro, cierre, costo_prep, extra, extra * tarifa[t]
                                )
                            ],
                        )
        if not nuevos:
            raise LimpiezasNoCaben(f"En la semana {t} ningún orden de {nombre} cabe en las horas disponibles.")
        mejores = nuevos
    return min(mejores.values(), key=lambda par: par[0])[1]


def cambios_de_mezcla(p: Parametros) -> tuple[dict, dict]:
    """Horas y pesos de cada limpieza de la mezcladora. Aquí todos los pares de familias demoran lo mismo: 1,2 h."""
    assert len(set(p.cip_mezcla_h.values())) == 1, "La limpieza de mezcla cambia entre semanas y este cálculo supone que no."
    horas = {par: p.cip_mezcla_h[1] for par in permutations(FAMILIAS, 2)}
    return horas, {par: h * p.costo_cip_hora for par, h in horas.items()}


def ruta_de_maquina(
    p: Parametros, s: Solucion, maquina: str, cambios=None, programada: SemanaProgramada | None = None
) -> list[SemanaDeRuta]:
    """Cuenta las limpiezas que de verdad exige un plan en L1, L2 o la mezcladora. 'cambios': matriz de las líneas."""
    if maquina == "mezcla":
        estados, (horas, pesos), cantidad = list(FAMILIAS), cambios_de_mezcla(p), s.V
    else:
        estados, cantidad = p.de_linea(maquina), s.x
        horas, pesos = cambios.matrices(estados)
    por_semana = lambda d: {t: d[maquina, t] for t in p.semanas}
    return mejor_ruta(
        {t: [a for a in estados if cantidad[a, t] > 1e-3] for t in p.semanas},
        estados,
        horas,
        pesos,
        {t: horas_produccion(p, s, maquina, t) for t in p.semanas},
        por_semana(p.regular_h),
        por_semana(p.extra_max_h),
        por_semana(p.extra_clp),
        programada,
        maquina,
    )


def ruta_a_tabla(
    maquina: str, ruta: list[SemanaDeRuta], reservadas: dict[int, float], semana_programada: int | None = None
) -> pd.DataFrame:
    """Contabilidad explícita: limpiezas dentro de la semana, entre semanas, y lo que había reservado el plan."""

    def orden(s: SemanaDeRuta) -> str:
        if s.semana == semana_programada:
            return "según el programa detallado"
        return " → ".join(s.orden) or "sin uso"

    return pd.DataFrame(
        [
            {
                "maquina": maquina,
                "semana": s.semana,
                "viene_de": s.viene_de,
                "orden": orden(s),
                "queda_en": s.queda_en,
                "horas_entre_semanas": s.horas_al_partir + s.horas_al_cierre,
                "horas_dentro_de_la_semana": s.horas_dentro,
                "horas_necesarias": s.horas,
                "horas_reservadas_entrega_2": reservadas[s.semana],
                "horas_de_sobra": reservadas[s.semana] - s.horas,
                "costo_preparacion_clp": s.costo_preparacion,
                "horas_extra": s.extra,
                "costo_extra_clp": s.costo_extra,
            }
            for s in ruta
        ]
    )
