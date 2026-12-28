"""Sensibilidad del plan y comparación de costos marginales (preguntas de la Entrega 2).

Cada escenario cambia UNA palanca y vuelve a resolver el modelo completo: nada se interpola.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ..comun.solvers import ResultadoSolver, SolverSinSolucion, en_paralelo, resolver_highs
from . import indicadores, parametros as par
from .modelo import Solucion, construir_modelo
from .parametros import Parametros
from .verificador import exigir_factible, horas_promedio, verificar


@dataclass(frozen=True)
class Escenario:
    palanca: str
    nombre: str
    p: Parametros


@dataclass(frozen=True)
class PlanResuelto:
    """El plan de un escenario. Sin solución significa que con esa palanca no existe ningún plan posible."""

    escenario: Escenario
    solucion: Solucion | None
    resultado: ResultadoSolver | None


def escenarios(p: Parametros, tabla: pd.DataFrame, datos, cfg_plan: dict) -> list[Escenario]:
    """Palancas de la Entrega 2 más dos preguntas: qué pasa sin la reserva final y con la σ̂ sin auditar."""
    s = cfg_plan["sensibilidad"]
    mezcla, servicio, atraso = s["capacidad_mezcla"], s["nivel_servicio"], s["costo_atraso"]
    nivel = datos.inventario.set_index("sku")["nivel_servicio_objetivo"].astype(float).to_dict()
    por_ciento, puntos = f"{100 * mezcla:.0f} %", f"{100 * servicio:.0f} puntos"
    lista = [Escenario("Base", "Plan base", p)]
    for signo, f in (("−", -1), ("+", 1)):
        lista.append(
            Escenario(
                "Capacidad de mezcla",
                f"Mezcla {signo}{por_ciento}",
                p.con(tasa_mezcla={t: v * (1 + f * mezcla) for t, v in p.tasa_mezcla.items()}),
            )
        )
    for signo, f in (("−", -1), ("+", 1)):
        lista.append(
            Escenario(
                "Nivel de servicio",
                f"Servicio {signo}{puntos}",
                p.con(ss=par.stock_de_seguridad(tabla, {i: a + f * servicio for i, a in nivel.items()})),
            )
        )
    for signo, f in (("−", -1), ("+", 1)):
        lista.append(
            Escenario(
                "Costo de atraso",
                f"Atraso {signo}{100 * atraso:.0f} %",
                p.con(costo_atraso={i: v * (1 + f * atraso) for i, v in p.costo_atraso.items()}),
            )
        )
    lista.append(Escenario("Fin de horizonte", "Sin reserva final", p.con(terminal={i: -1e6 for i in p.skus})))
    lista.append(
        Escenario(
            "Incertidumbre",
            "σ̂ de CIT-L05 sin auditar",
            p.con(ss=par.stock_de_seguridad(tabla, nivel, "sigma_error_cajas_original")),
        )
    )
    return lista


def resolver(lista: list[Escenario], solver: dict, semilla: int) -> list[PlanResuelto]:
    """Resuelve los escenarios, varios a la vez. El plan base usa una brecha más fina porque es la referencia."""

    def tarea(e: Escenario):
        def correr() -> PlanResuelto:
            m = construir_modelo(e.p, nombre="Sensibilidad")
            brecha = solver["brecha_plan"] if e.palanca == "Base" else solver["brecha_escenarios"]
            try:
                r = resolver_highs(m.problema, semilla, brecha, solver["limite_tiempo_s"], solver["hilos"])
            except SolverSinSolucion:
                if e.palanca == "Base":
                    raise
                return PlanResuelto(e, None, None)
            return PlanResuelto(e, m.valores(r.valores), r)

        return correr

    planes = en_paralelo([tarea(e) for e in lista], solver["resoluciones_simultaneas"])
    for x in (x for x in planes if x.solucion):
        exigir_factible(verificar(x.escenario.p, x.solucion, horas_promedio(x.escenario.p, x.solucion)), x.escenario.nombre)
    return planes


def a_tabla(planes: list[PlanResuelto]) -> pd.DataFrame:
    """Costo y operación de cada escenario contra el plan base resuelto con el mismo solver.

    Ningún solver cierra la brecha por completo, así que la variación se informa con su intervalo seguro: el costo
    verdadero de cada plan está entre su cota y su objetivo. Si el intervalo incluye el cero, el signo no se puede afirmar.
    """
    base, filas = planes[0].resultado, []
    for x in planes:
        r, i = x.resultado, indicadores.resumen(x.escenario.p, x.solucion)
        minimo, maximo = r.cota - base.objetivo, r.objetivo - base.cota
        filas.append(
            {
                "palanca": x.escenario.palanca,
                "escenario": x.escenario.nombre,
                "costo_total_clp": r.objetivo,
                "cota_clp": r.cota,
                "brecha_pct": 100 * r.brecha,
                "variacion_clp": r.objetivo - base.objetivo,
                "variacion_minima_clp": 0.0 if x is planes[0] else minimo,
                "variacion_maxima_clp": 0.0 if x is planes[0] else maximo,
                "signo_seguro": x is not planes[0] and (minimo > 0 or maximo < 0),
                "inventario_promedio_cajas": i["Inventario promedio (cajas)"],
                "atencion_oportuna_pct": i["Atención oportuna (% del volumen)"],
                "atraso_acumulado": sum(x.solucion.B.values()),
                "atraso_al_cierre_cajas": i["Atraso al cierre (cajas)"],
                "deficit_total_cajas": sum(x.solucion.u.values()),
                "extra_L1_h": i["Horas extra L1"],
                "extra_L2_h": i["Horas extra L2"],
                "extra_mezcla_h": i["Horas extra mezcla"],
            }
        )
    return pd.DataFrame(filas)


def costos_marginales(p: Parametros) -> pd.DataFrame:
    """¿Hora extra, adelantar o atrasar? Cuánto cuesta mover UNA caja vendible con cada opción."""
    t, filas = p.semana_focal, []
    for i in p.skus:
        linea, bruta = p.linea[i], 1 / p.rendimiento[i]
        extra_linea = bruta / p.tasa[i] * p.extra_clp[linea, t]
        extra_mezcla = bruta * p.litros[i] / p.tasa_mezcla[t] * p.extra_clp["mezcla", t]
        filas.append(
            {
                "SKU": i,
                "adelantar_una_semana_clp": p.costo_inventario[i],
                "hora_extra_mezcla_clp": extra_mezcla,
                "hora_extra_linea_clp": extra_linea,
                "atrasar_una_semana_clp": p.costo_atraso[i],
                "semanas_que_conviene_adelantar_por_mezcla": extra_mezcla / p.costo_inventario[i],
                "semanas_que_conviene_adelantar_por_linea": extra_linea / p.costo_inventario[i],
            }
        )
    return pd.DataFrame(filas)
