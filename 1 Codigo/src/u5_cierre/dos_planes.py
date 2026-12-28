"""Segunda queja: Comercial entrega un pronóstico y Planificación usa el suyo. ¿Cuánto cuesta?

Se planifica con el número propio, se produce así durante un ciclo de planificación (4 semanas), y desde ahí se
vuelve a planificar con el pronóstico. La diferencia de costo contra haber usado siempre el pronóstico es el costo de no
creerle. Supuesto: la demanda termina siendo la pronosticada, que es el número con menos error de los tres.

Para quien cree en su número hay muchos planes casi igual de buenos, pero no hacen el mismo daño cuando llega la demanda
real. Por eso no basta con uno: se prueban varios, cambiando la semilla del solver, y se informa el menor y el mayor costo.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd

from ..comun.datos import FAMILIAS
from ..comun.solvers import ResultadoSolver, resolver_highs
from ..u3_plan import indicadores
from ..u3_plan.modelo import Solucion, construir_modelo
from ..u3_plan.parametros import Parametros
from ..u3_plan.verificador import exigir_factible, horas_promedio, verificar


def con_otra_demanda(p: Parametros, demanda: dict, cfg_plan: dict) -> Parametros:
    """El mismo problema visto por quien cree en otro número: cambian la demanda y la reserva final que sale de ella."""
    ultimas, cobertura = p.semanas[-cfg_plan["semanas_reserva_terminal"] :], cfg_plan["cobertura_terminal"]
    terminal = {i: math.ceil(cobertura[p.familia[i]] * sum(demanda[i, t] for t in ultimas) / len(ultimas)) for i in p.skus}
    return p.con(demanda=demanda, terminal=terminal)


@dataclass(frozen=True)
class PlanPropio:
    """Lo que pasa si se parte con el número propio y después se corrige."""

    numero: str
    semilla: int
    demanda_supuesta: float
    su_plan: ResultadoSolver
    corregido: ResultadoSolver
    solucion: Solucion  # del plan corregido, con la demanda pronosticada


def costo_de_no_creer(p: Parametros, nombre: str, numero: pd.DataFrame, semilla: int, cfg: dict) -> PlanPropio:
    """Resuelve los dos planes: el del número propio, y el que hereda sus primeras semanas y después corrige."""
    solver, tope = cfg["solver"], (cfg["solver"]["limite_tiempo_s"], cfg["solver"]["hilos"])
    demanda = {(f.SKU, int(f.Horizonte)): float(f.cajas) for f in numero.itertuples()}
    propio = construir_modelo(con_otra_demanda(p, demanda, cfg["plan"]), nombre="Numero_propio")
    su_plan = resolver_highs(propio.problema, semilla, solver["brecha_escenarios"], *tope)
    hecho = propio.valores(su_plan.valores)

    m = construir_modelo(p, nombre="Correccion")
    for t in range(1, cfg["cierre"]["semanas_con_numero_propio"] + 1):  # lo producido y lo mezclado ya no se puede deshacer
        for i in p.skus:
            m.problema += m.x[i, t] == hecho.x[i, t], f"ya_envasado_{i}_{t}"
        for f in FAMILIAS:
            m.problema += m.V[f, t] == hecho.V[f, t], f"ya_mezclado_{f}_{t}"
    corregido = resolver_highs(
        m.problema, semilla, solver["brecha_plan"], *tope
    )  # la misma brecha del plan contra el que se compara
    s = m.valores(corregido.valores)
    exigir_factible(verificar(p, s, horas_promedio(p, s)), f"El plan que parte con {nombre}")
    return PlanPropio(nombre, semilla, sum(demanda.values()), su_plan, corregido, s)


def uno_por_uno(p: Parametros, base: pd.Series, propios: list[PlanPropio]) -> pd.DataFrame:
    """Una fila por plan probado. base: fila 'Plan base' de la sensibilidad (mismo modelo, mismo solver, misma brecha)."""
    return pd.DataFrame(
        [
            {
                "numero": x.numero,
                "semilla": x.semilla,
                "demanda_supuesta_cajas": x.demanda_supuesta,
                "costo_que_esperaba_clp": x.su_plan.objetivo,
                "costo_que_resulta_clp": x.solucion.total,
                "costo_de_no_creer_clp": x.solucion.total - base["costo_total_clp"],
                "cajas_semana_atrasadas": sum(x.solucion.B.values()),
                "atencion_oportuna_pct": indicadores.resumen(p, x.solucion)["Atención oportuna (% del volumen)"],
            }
            for x in propios
        ]
    )


def resumir(detalle: pd.DataFrame, base: pd.Series, error: pd.DataFrame, semanas: int) -> pd.DataFrame:
    """Una fila por número: su error y entre cuánto y cuánto cuesta usarlo. error: WAPE por SKU de cada número."""
    wape, elegido = error.set_index("numero")["WAPE_pct"], "Pronóstico reconciliado"
    filas = [
        {
            "numero": elegido,
            "error_por_sku_pct": wape[elegido],
            "semanas_planificadas_asi": 0,
            "planes_probados": 1,
            "costo_minimo_clp": 0.0,
            "costo_maximo_clp": 0.0,
            "atencion_oportuna_minima_pct": base["atencion_oportuna_pct"],
        }
    ]
    for numero, d in detalle.groupby("numero", sort=False):
        filas.append(
            {
                "numero": numero,
                "error_por_sku_pct": wape[numero],
                "semanas_planificadas_asi": semanas,
                "planes_probados": len(d),
                "costo_minimo_clp": d["costo_de_no_creer_clp"].min(),
                "costo_maximo_clp": d["costo_de_no_creer_clp"].max(),
                "atencion_oportuna_minima_pct": d["atencion_oportuna_pct"].min(),
            }
        )
    return pd.DataFrame(filas)
