"""¿Cuánto costaba la desconexión entre plan y programa? Todos los planes medidos con la misma vara.

La vara: el costo con las limpiezas REALES de la matriz. Así se separan dos cosas que suelen mezclarse:
  - lo que el plan presupuestaba de más (reservaba limpiezas y horas extra que no hacían falta), y
  - lo que se ahorra decidiendo de nuevo, ya con los tiempos correctos.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ..comun.datos import FAMILIAS, LINEAS
from ..comun.solvers import ResultadoSolver, resolver_highs
from ..u3_plan.modelo import PreparacionPromedio, Solucion, construir_modelo
from ..u3_plan.parametros import Parametros
from ..u3_plan.rutas import SemanaDeRuta
from ..u3_plan.verificador import RECURSOS

INFORMADO, REAL = "Entrega 2, como se informó", "Entrega 2, con sus limpiezas reales"
PROMEDIOS, CORREGIDO = "Mismo modelo con promedios corregidos", "Plan corregido"
POR_FECHA = "Escenario: todas las semanas programadas por fecha"


@dataclass(frozen=True)
class PlanConPromedios:
    """Un plan hecho con el modelo de la Entrega 2 y otro tiempo promedio por SKU."""

    solucion: Solucion
    resultado: ResultadoSolver
    horas_por_sku: dict[str, float]

    def limpieza(self, p: Parametros) -> dict[str, float]:
        """Preparación que reservó en las 13 semanas, por máquina."""
        y, z = self.solucion.y, self.solucion.z
        de_linea = {n: sum(self.horas_por_sku[i] * round(y[i, t]) for i in p.de_linea(n) for t in p.semanas) for n in LINEAS}
        return {**de_linea, "mezcla": sum(p.cip_mezcla_h[t] * round(z[f, t]) for f in FAMILIAS for t in p.semanas)}


def resolver_con_promedios(p: Parametros, requerida: pd.DataFrame, columna: str, solver: dict, semilla: int) -> PlanConPromedios:
    """El modelo de la Entrega 2 con otro promedio por SKU, medido en la semana 12.

    columna 'requerida': los tiempos del programa óptimo. columna 'por_fecha': los de la regla EDD.
    """
    medido = requerida.set_index("linea")
    horas = (medido[f"{columna}_h"] / medido["sku_activos"]).to_dict()
    pesos = (medido[f"{columna}_clp"] / medido["sku_activos"]).to_dict()
    por_sku = {i: horas[p.linea[i]] for i in p.skus}
    m = construir_modelo(p, PreparacionPromedio(por_sku, {i: pesos[p.linea[i]] for i in p.skus}), "Promedios_medidos")
    r = resolver_highs(m.problema, semilla, solver["brecha_escenarios"], solver["limite_tiempo_s"], solver["hilos"])
    return PlanConPromedios(m.valores(r.valores), r, por_sku)


@dataclass(frozen=True)
class PlanMedido:
    """Una fila de la comparación. Horas por máquina; 'cota' solo si el plan viene del solver y se evalúa tal cual."""

    nombre: str
    costo: dict[str, float]
    limpieza_h: dict[str, float]
    extra_h: dict[str, float]
    nota: str
    cota: float | None = None

    @classmethod
    def desde_rutas(cls, nombre: str, costo: dict, rutas: dict[str, list[SemanaDeRuta]], nota: str) -> "PlanMedido":
        limpieza = {m: sum(s.horas for s in ruta) for m, ruta in rutas.items()}
        return cls(nombre, costo, limpieza, {m: sum(s.extra for s in ruta) for m, ruta in rutas.items()}, nota)

    def fila(self) -> dict:
        total, produccion = sum(self.costo.values()), self.costo["Producción"]
        return {
            "plan": self.nombre,
            "costo_total_clp": total,
            "cota_clp": self.cota,
            "costo_que_el_plan_puede_mover_clp": total - produccion,
            **{f"{componente} (CLP)": v for componente, v in self.costo.items()},
            "limpieza_lineas_h": sum(self.limpieza_h[linea] for linea in LINEAS),
            "limpieza_mezcladora_h": self.limpieza_h["mezcla"],
            **{f"extra_{m}_h": self.extra_h[m] for m in RECURSOS},
            "nota": self.nota,
        }


def diferencias(planes: pd.DataFrame) -> pd.DataFrame:
    """Lo que responde la tercera queja, separando lo que se puede asegurar de lo que no."""
    costo, cota = planes.set_index("plan")["costo_total_clp"], planes.set_index("plan")["cota_clp"]
    de_mas, replanificar = costo[INFORMADO] - costo[REAL], costo[REAL] - costo[CORREGIDO]
    filas = [
        (
            "Costo presupuestado de más",
            (de_mas, de_mas, de_mas),
            "mismas cantidades: el plan reservaba limpiezas y horas extra que no hacían falta. Se gasta de verdad si la planta las contrata",
        ),
        (
            "Ahorro por volver a planificar",
            (replanificar, replanificar, costo[REAL] - cota[CORREGIDO]),
            "otras cantidades, decididas con los tiempos correctos. El mínimo está asegurado; el máximo lo limita la cota del solver",
        ),
        (
            "Desconexión completa",
            (de_mas + replanificar, replanificar, de_mas + replanificar),
            "entre lo que se pierde aunque la planta pague solo lo que usa, y lo que se pierde si paga todo lo que el plan pedía",
        ),
        (
            "Programar por fecha en vez de por campañas",
            (costo[POR_FECHA] - costo[CORREGIDO], cota[POR_FECHA] - costo[CORREGIDO], costo[POR_FECHA] - cota[CORREGIDO]),
            "escenario: supone que en las 13 semanas ordenar por fecha exige, por producto, las mismas horas que en la semana 12",
        ),
    ]
    return pd.DataFrame(
        [
            {"concepto": concepto, "valor_clp": valor, "minimo_clp": minimo, "maximo_clp": maximo, "como_leerlo": nota}
            for concepto, (valor, minimo, maximo), nota in filas
        ]
    )
