"""¿Cuánto vale partir con jarabe ya preparado?

El caso no trae jarabe inicial, y el plan parte con cero: por eso en la semana 1 no se puede envasar.
Aquí se calcula cuánto haría falta para no atrasar pedidos y cuánto bajaría el costo si existiera.
Es un escenario para decidir, no un dato del plan.
"""

from __future__ import annotations

import pulp

from ..comun.datos import FAMILIAS
from .modelo import construir_modelo
from .parametros import Parametros


def litros_necesarios(p: Parametros, con_reserva: bool) -> dict[str, float]:
    """Litros por familia para que la semana 1 cierre sin atrasos (y, si se pide, con su stock de seguridad).

    Si a un SKU le falta aunque sea una caja, hay que hacerle al menos su lote mínimo.
    """
    litros = {f: 0.0 for f in FAMILIAS}
    for i in p.skus:
        faltan = p.demanda[i, 1] + (p.ss[i, 1] if con_reserva else 0.0) - p.inicial[i]
        if faltan > 0:
            litros[p.familia[i]] += p.litros[i] * max(faltan / p.rendimiento[i], p.lote_minimo[i])
    return litros


def modelo_con_jarabe(p: Parametros, tope: float | dict | None):
    """El mismo modelo, con jarabe disponible en la semana 1.

    tope: litros en total, que el plan reparte como más le convenga; o un diccionario con los litros justos de cada
    familia, y entonces se exige que la semana 1 cierre sin atrasos; o None para no poner límite y ver cuánto usaría.
    """
    m = construir_modelo(p, nombre="Escenario_jarabe_inicial")
    inicial = {f: pulp.LpVariable(f"jarabe_inicial_{f}", lowBound=0) for f in FAMILIAS}
    for f in FAMILIAS:
        m.problema.constraints[f"balance_jarabe_{f}_1"].addterm(inicial[f], -1)
    total = pulp.lpSum(inicial.values())
    if isinstance(tope, dict):
        for f in FAMILIAS:
            m.problema += inicial[f] <= tope[f] + 1e-3, f"tope_jarabe_inicial_{f}"
        for i in p.skus:
            m.problema += m.B[i, 1] <= 0, f"sin_atraso_semana_1_{i}"
    elif tope is not None:
        m.problema += total <= tope, "tope_jarabe_inicial"
    # Costo simbólico para que no pida litros que no va a usar.
    m.problema.setObjective(m.problema.objective + 1e-3 * total)
    return m, inicial
