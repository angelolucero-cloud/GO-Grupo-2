"""Revisa un plan sin creerle al solver: vuelve a calcular cada restricción con las cantidades y los datos.

No usa PuLP ni las variables del modelo. Sirve igual para el plan óptimo, la heurística y el plan corregido.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from ..comun.datos import FAMILIAS, LINEAS
from .modelo import Solucion
from .parametros import Parametros

RECURSOS = (*LINEAS, "mezcla")


class PlanInfactible(RuntimeError):
    """El plan rompe al menos una restricción: no se puede informar como válido."""


def horas_promedio(p: Parametros, s: Solucion) -> Callable[[str, int], float]:
    """Horas de preparación como las suponía la Entrega 2: un tiempo fijo por SKU o familia activa."""

    def horas(recurso: str, t: int) -> float:
        if recurso == "mezcla":
            return p.cip_mezcla_h[t] * sum(round(s.z[f, t]) for f in FAMILIAS)
        return sum(p.preparacion_h[i] * round(s.y[i, t]) for i in p.de_linea(recurso))

    return horas


def horas_produccion(p: Parametros, s: Solucion, recurso: str, t: int) -> float:
    """Cajas ÷ (cajas/h) en las líneas; litros ÷ (L/h) en la mezcladora."""
    if recurso == "mezcla":
        return sum(s.V[f, t] for f in FAMILIAS) / p.tasa_mezcla[t]
    return sum(s.x[i, t] / p.tasa[i] for i in p.de_linea(recurso))


def verificar(p: Parametros, s: Solucion, horas_preparacion: Callable[[str, int], float]) -> pd.DataFrame:
    """Una fila por grupo de restricciones, con la mayor violación encontrada."""
    T, focal, ultimo = p.semanas, p.semana_focal, p.semanas[-1]
    grupos: dict[str, tuple[list[float], float]] = {}

    def revisar(nombre: str, violaciones, tolerancia: float) -> None:
        grupos[nombre] = ([max(0.0, v) for v in violaciones], tolerancia)

    def neto(i: str, t: int) -> float:
        return p.inicial[i] if t == 0 else s.I[i, t] - s.B[i, t]

    def consumo(f: str, t: int) -> float:
        return sum(p.litros[i] * s.x[i, t] for i in p.de_familia(f))

    pares = [(i, t) for i in p.skus for t in T]
    revisar(
        "Balance de inventario (cajas)",
        (abs(neto(i, t) - neto(i, t - 1) - p.rendimiento[i] * s.x[i, t] + p.demanda[i, t]) for i, t in pares),
        0.01,
    )
    revisar("Inventario y atraso a la vez (cajas)", (min(s.I[k], s.B[k]) for k in pares), 0.01)
    revisar(
        "Producción solo si hay preparación (cajas)",
        (s.x[i, t] - p.cota_produccion(i, t) * round(s.y[i, t]) for i, t in pares),
        0.01,
    )
    revisar("Lote mínimo (cajas)", (p.lote_minimo[i] * round(s.y[i, t]) - s.x[i, t] for i, t in pares), 0.01)
    for r in RECURSOS:
        revisar(
            f"Capacidad de {r} (h)",
            (horas_produccion(p, s, r, t) + horas_preparacion(r, t) - p.regular_h[r, t] - s.extra[r, t] for t in T),
            0.001,
        )
        revisar(f"Tope de horas extra de {r} (h)", (s.extra[r, t] - p.extra_max_h[r, t] for t in T), 0.001)
    revisar(
        "Jarabe disponible con una semana de anticipación (L)",
        (
            abs(s.J[f, t] - (p.jarabe_inicial[f] if t == 1 else s.J[f, t - 1] + s.V[f, t - 1]) + consumo(f, t))
            for f in FAMILIAS
            for t in T
        ),
        0.1,
    )
    revisar(
        "Jarabe mezclado solo en familias activas (L)",
        (s.V[f, t] if round(s.z[f, t]) == 0 else 0.0 for f in FAMILIAS for t in T),
        0.1,
    )
    revisar(
        "Déficit bien medido contra el stock de seguridad (cajas)", (p.ss[k] - (s.I[k] - s.B[k]) - s.u[k] for k in pares), 0.01
    )
    revisar("Reserva de fin de horizonte (cajas)", (p.terminal[i] - neto(i, ultimo) for i in p.skus), 0.01)
    revisar(
        f"Pedidos en firme de la semana {focal} (cajas)",
        (c - p.rendimiento[i] * s.x[i, focal] for i, c in p.compromiso.items()),
        0.01,
    )
    revisar("Cantidades no negativas", (-v for d in (s.x, s.I, s.B, s.u, s.V, s.J, s.extra) for v in d.values()), 0.001)
    revisar("Decisiones de preparar en 0 o 1", (abs(v - round(v)) for d in (s.y, s.z) for v in d.values()), 1e-5)

    return pd.DataFrame(
        [
            {"restriccion": n, "revisadas": len(v), "violacion_max": max(v), "tolerancia": tol, "cumple": max(v) <= tol}
            for n, (v, tol) in grupos.items()
        ]
    )


def recalcular_costos(p: Parametros, s: Solucion, envasado_clp: float, mezcla_clp: float) -> dict[str, float]:
    """Costo desde las cantidades. Debe coincidir con el que informó el modelo."""
    return {
        "Producción": sum(p.costo_variable[i] * v for (i, _), v in s.x.items()),
        "Inventario": sum(p.costo_inventario[i] * v for (i, _), v in s.I.items()),
        "Atrasos": sum(p.costo_atraso[i] * v for (i, _), v in s.B.items()),
        "Preparaciones de envasado": envasado_clp,
        "Preparaciones de mezcla": mezcla_clp,
        "Horas extra": sum(p.extra_clp[k] * v for k, v in s.extra.items()),
        "Déficit de reserva": sum(p.costo_deficit * v for v in s.u.values()),
    }


def costo_preparacion_promedio(p: Parametros, s: Solucion) -> tuple[float, float]:
    """Pesos de preparación con la regla de la Entrega 2: por SKU activo y por familia activa."""
    envasado = sum(p.preparacion_clp[i] * round(v) for (i, _), v in s.y.items())
    mezcla = sum(p.costo_cip_hora * p.cip_mezcla_h[t] * round(v) for (_, t), v in s.z.items())
    return envasado, mezcla


def exigir_factible(revision: pd.DataFrame, nombre: str) -> None:
    """Detiene el programa si algo falla. Un plan infactible nunca llega a los resultados."""
    malas = revision[~revision["cumple"]]
    if not malas.empty:
        detalle = "; ".join(f"{f.restriccion}: {f.violacion_max:.4f}" for f in malas.itertuples())
        raise PlanInfactible(f"{nombre} no es factible. {detalle}")
