"""Cuadro de mando del plan: costo, servicio, rotación y uso de cada recurso."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from .modelo import Solucion
from .parametros import Parametros
from .verificador import RECURSOS, horas_produccion


def uso_de_recursos(p: Parametros, s: Solucion, horas_preparacion: Callable[[str, int], float]) -> pd.DataFrame:
    """Horas por recurso y semana. La utilización se mide contra regulares + máximo de extra."""
    filas = []
    for r in RECURSOS:
        for t in p.semanas:
            producir, preparar = horas_produccion(p, s, r, t), horas_preparacion(r, t)
            maximo = p.regular_h[r, t] + p.extra_max_h[r, t]
            filas.append(
                {
                    "Recurso": r,
                    "Semana": t,
                    "Horas_produccion": producir,
                    "Horas_preparacion": preparar,
                    "Horas_requeridas": producir + preparar,
                    "Horas_regulares": p.regular_h[r, t],
                    "Extra_usada_h": s.extra[r, t],
                    "Extra_maxima_h": p.extra_max_h[r, t],
                    "Uso_sobre_maxima_pct": 100 * (producir + preparar) / maximo,
                }
            )
    return pd.DataFrame(filas)


def resumen(p: Parametros, s: Solucion) -> dict[str, float]:
    """Indicadores del horizonte. El servicio supone que se atienden primero los pedidos más antiguos."""
    demanda = sum(p.demanda.values())
    oportuna = sum(p.demanda[k] - min(p.demanda[k], s.B[k]) for k in p.demanda)
    inventario = sum(s.I.values()) / len(p.semanas)
    atraso_final = sum(s.B[i, p.semanas[-1]] for i in p.skus)
    cumplen = sum(s.I[k] - s.B[k] >= p.ss[k] - 0.01 for k in p.ss)
    return {
        "Costo total (CLP)": s.total,
        "Demanda (cajas)": demanda,
        "Atención oportuna (% del volumen)": 100 * oportuna / demanda,
        "Atraso al cierre (cajas)": atraso_final,
        "Inventario promedio (cajas)": inventario,
        "Rotación (vueltas en 13 semanas)": (demanda - atraso_final) / inventario,
        "Cumplimiento del stock de seguridad (% de SKU-semana)": 100 * cumplen / len(p.ss),
        "Horas extra L1": sum(s.extra["L1", t] for t in p.semanas),
        "Horas extra L2": sum(s.extra["L2", t] for t in p.semanas),
        "Horas extra mezcla": sum(s.extra["mezcla", t] for t in p.semanas),
    }
