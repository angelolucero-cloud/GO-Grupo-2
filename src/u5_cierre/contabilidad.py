"""Cuánto cuesta DE VERDAD un plan: mismas cantidades, pero con las limpiezas que exige la matriz.

Sirve para comparar con la misma vara planes que se hicieron suponiendo tiempos de preparación distintos. También
cuenta lo que se gasta en las cajas que saldrán defectuosas, que es la merma que ve Finanzas.
"""

from __future__ import annotations

from dataclasses import replace

import pandas as pd

from ..comun.cambios import Cambios
from ..comun.datos import LINEAS
from ..u3_plan.modelo import Solucion
from ..u3_plan.parametros import Parametros
from ..u3_plan.rutas import SemanaDeRuta, SemanaProgramada, ruta_a_tabla, ruta_de_maquina
from ..u3_plan.verificador import RECURSOS, horas_produccion, horas_promedio

QUE_CAMBIAN = ("Preparaciones de envasado", "Preparaciones de mezcla", "Horas extra")


def rutas_reales(
    p: Parametros, s: Solucion, cambios: Cambios, exigencia: dict[str, SemanaProgramada]
) -> dict[str, list[SemanaDeRuta]]:
    """El orden más barato para cada máquina. En la semana 12 se usa lo que exige el programa detallado."""
    return {m: ruta_de_maquina(p, s, m, cambios, exigencia.get(m)) for m in RECURSOS}


def costo_real(s: Solucion, rutas: dict[str, list[SemanaDeRuta]]) -> dict[str, float]:
    """Los componentes que no dependen de las limpiezas quedan igual; los otros tres se recalculan."""
    costo = {n: v for n, v in s.costo.items() if n not in QUE_CAMBIAN}
    costo["Preparaciones de envasado"] = sum(w.costo_preparacion for linea in LINEAS for w in rutas[linea])
    costo["Preparaciones de mezcla"] = sum(w.costo_preparacion for w in rutas["mezcla"])
    costo["Horas extra"] = sum(w.costo_extra for ruta in rutas.values() for w in ruta)
    return {n: costo[n] for n in s.costo}  # mismo orden de siempre


def con_rutas(s: Solucion, rutas: dict[str, list[SemanaDeRuta]]) -> Solucion:
    """El mismo plan, pero pagando esas limpiezas y las horas extra que de verdad quedan."""
    orden = {m: {w.semana: _sin_repetir([w.viene_de, *w.orden, w.queda_en]) for w in ruta} for m, ruta in rutas.items()}
    for linea in LINEAS:  # en la semana con programa detallado solo importa con qué parte y con qué termina
        orden[linea].update({w.semana: [w.viene_de, w.queda_en] for w in rutas[linea] if w.programada})
    extra = {(m, w.semana): w.extra for m, ruta in rutas.items() for w in ruta}
    return replace(s, costo=costo_real(s, rutas), rutas=orden, extra=extra)


def _sin_repetir(paradas: list[str]) -> list[str]:
    return [a for a, antes in zip(paradas, [None, *paradas]) if a != antes]


def tabla_de_limpiezas(
    p: Parametros, s: Solucion, rutas: dict[str, list[SemanaDeRuta]], por_fecha_h: dict[str, float]
) -> pd.DataFrame:
    """Por máquina y semana: lo que el plan reservó, lo que se necesita, y si cabría programando por fecha.

    por_fecha_h: horas de preparación por SKU activo que dejó la regla EDD en la semana 12, por línea. Aplicarlas al resto
    de las semanas es un supuesto, porque solo la semana 12 trae pedidos con fecha.
    """
    reservadas = horas_promedio(p, s)
    tablas = []
    for m, ruta in rutas.items():
        focal = p.semana_focal if m in LINEAS else None
        d = ruta_a_tabla(m, ruta, {t: reservadas(m, t) for t in p.semanas}, focal)
        d["horas_produccion"] = [horas_produccion(p, s, m, t) for t in d["semana"]]
        d["horas_maximas"] = [p.regular_h[m, t] + p.extra_max_h[m, t] for t in d["semana"]]
        d["reserva_alcanza"] = d["horas_de_sobra"] >= -1e-6
        if m in LINEAS:
            activos = [sum(s.x[i, t] > 1e-3 for i in p.de_linea(m)) for t in d["semana"]]
            d["horas_por_fecha"] = [n * por_fecha_h[m] for n in activos]
            d["cabe_por_fecha"] = d["horas_produccion"] + d["horas_por_fecha"] <= d["horas_maximas"] + 1e-6
        tablas.append(d)
    return pd.concat(tablas, ignore_index=True)


def costo_de_las_defectuosas(p: Parametros, s: Solucion) -> pd.DataFrame:
    """Cajas que hay que producir de más porque algunas saldrán defectuosas, y cuánto vale bajar un punto esa tasa."""
    filas = []
    for i in p.skus:
        brutas, tasa = sum(s.x[i, t] for t in p.semanas), 1 - p.rendimiento[i]
        vendibles = brutas * p.rendimiento[i]
        con_un_punto_menos = vendibles / (1 - max(tasa - 0.01, 0.0))
        filas.append(
            {
                "SKU": i,
                "cajas_producidas": brutas,
                "tasa_defectuosas_pct": 100 * tasa,
                "cajas_defectuosas": brutas - vendibles,
                "costo_defectuosas_clp": (brutas - vendibles) * p.costo_variable[i],
                "ahorro_un_punto_menos_clp": (brutas - con_un_punto_menos) * p.costo_variable[i],
            }
        )
    return pd.DataFrame(filas)
