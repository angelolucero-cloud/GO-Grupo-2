"""Modelo de programación entera con restricciones disyuntivas, uno por línea (5_Secuenciamiento, setups por secuencia).

Clasificación del problema completo:  FH2 (1, 2 dedicadas) | s_jk, d_j, turnos, extra acotada | ∑ w_j·T_j
  α  Dos etapas en serie: una mezcladora y después dos líneas dedicadas por formato (cada pedido tiene su línea fija).
  β  s_jk: limpieza según el par de familias, asimétrica. d_j: día y hora comprometidos. Turnos: la producción se pausa
     al cierre y sigue al otro día; una limpieza no se parte. Las horas extra tienen un máximo diario.
  γ  Tardanza ponderada: cada hora de atraso cuesta w_j·26.000 CLP.
El jarabe de la semana 12 se mezcló en la semana 11 (lead time de una semana), así que la mezcladora no frena a las
líneas y el problema se separa en dos:  1 | s_jk, d_j, turnos | ∑ w_j·T_j , uno para L1 y otro para L2.

Variables (tiempo de trabajo, en horas):
  z_jk = 1 si k va justo después de j          S_k inicio de la producción, C_k = S_k + p_k
  b_kd = 1 si la preparación de k se hace el día d   P_k inicio de la preparación
  e_d  horas extra del día d                   T_k tardanza, en horas de trabajo
"""

from __future__ import annotations

from dataclasses import dataclass

import pulp

from ..comun.cambios import Cambios
from ..comun.solvers import ResultadoSolver, resolver_highs
from .calendario import Calendario
from .trabajos import HORA, Trabajo


@dataclass
class ModeloDisyuntivo:
    problema: pulp.LpProblem
    z: dict
    S: dict
    P: dict
    T: dict
    b: dict
    e: dict
    atraso: pulp.LpAffineExpression
    costo: pulp.LpAffineExpression


def formular(
    trabajos: list[Trabajo], cal: Calendario, cambios: Cambios, tarifa_extra: float, lunes: str | None = None
) -> ModeloDisyuntivo:
    """Escribe el modelo. El trabajo ficticio 'inicio' es la línea el lunes: lista para lo que venga o con el producto 'lunes'."""
    J = {j.id: j for j in trabajos}
    D = range(len(cal.regular))
    H, E = [r / HORA for r in cal.regular], [x / HORA for x in cal.extra_max]
    p = {k: j.duracion / HORA for k, j in J.items()}
    sale = {"inicio": lunes, **{k: j.sku for k, j in J.items()}}  # producto que deja en la línea cada trabajo
    pares = [(a, b) for a in sale for b in J if a != b]
    s = {(a, b): cambios.horas(sale[a], J[b].sku) for a, b in pares}
    M = sum(H) + sum(E)  # nada puede empezar después del cierre de la semana: es la M más chica que siempre vale
    m = pulp.LpProblem(f"Secuenciamiento_{cal.linea}", pulp.LpMinimize)

    z = {(a, b): pulp.LpVariable(f"z_{a}_{b}", cat="Binary") for a, b in pares}
    ultimo = {a: pulp.LpVariable(f"ultimo_{a}", cat="Binary") for a in J}
    S = {k: pulp.LpVariable(f"S_{k}", 0, M) for k in J}
    P = {k: pulp.LpVariable(f"P_{k}", 0, M) for k in J}
    T = {k: pulp.LpVariable(f"T_{k}", 0) for k, j in J.items() if j.es_pedido}
    b = {(k, d): pulp.LpVariable(f"b_{k}_{d}", cat="Binary") for k in J for d in D}
    e = {d: pulp.LpVariable(f"e_{d}", 0, E[d]) for d in D}
    # A_d: horas de trabajo acumuladas al abrir el día d. Depende de cuántas horas extra se usaron antes.
    A = [pulp.lpSum(H[:d]) + pulp.lpSum(e[i] for i in range(d)) for d in range(len(H) + 1)]

    # Orden: cada trabajo tiene un solo anterior y un solo siguiente (o es el último).
    m += pulp.lpSum(z["inicio", k] for k in J) == 1, "un_primero"
    m += pulp.lpSum(ultimo.values()) == 1, "un_ultimo"
    for k in J:
        m += pulp.lpSum(z[a, k] for a in sale if a != k) == 1, f"un_anterior_{k}"
        m += pulp.lpSum(z[k, b_] for b_ in J if b_ != k) + ultimo[k] == 1, f"un_siguiente_{k}"
    for k in J:
        prep = pulp.lpSum(s[a, k] * z[a, k] for a in sale if a != k)
        # No solapamiento: si j va justo antes que k, la preparación de k parte cuando j terminó.
        for a in J:
            if a != k:
                m += P[k] >= S[a] + p[a] - M * (1 - z[a, k]), f"no_solapar_{a}_{k}"
        m += S[k] >= P[k] + prep, f"producir_despues_de_preparar_{k}"
        # La preparación cabe entera en un día.
        m += pulp.lpSum(b[k, d] for d in D) == 1, f"un_dia_de_preparacion_{k}"
        for d in D:
            m += P[k] >= A[d] - M * (1 - b[k, d]), f"prep_desde_{k}_{d}"
            m += P[k] + prep <= A[d + 1] + M * (1 - b[k, d]), f"prep_hasta_{k}_{d}"
        m += S[k] + p[k] <= A[-1], f"cabe_en_la_semana_{k}"
        # Fechas: lo que se alcanza a trabajar antes del día y la hora comprometidos.
        if J[k].es_pedido:
            d = J[k].vence // (24 * HORA)
            horas_del_dia = (J[k].vence - cal.abre(d)) / HORA
            m += T[k] >= S[k] + p[k] - A[d] - min(horas_del_dia, H[d] + E[d]), f"fecha_{k}"
            if horas_del_dia > H[d]:  # vence después del cierre regular: solo cuentan las extra que se usen
                m += T[k] >= S[k] + p[k] - A[d + 1], f"fecha_con_extra_{k}"
    atraso = pulp.lpSum(J[k].peso * T[k] for k in T)
    costo = pulp.lpSum(cambios.costo(sale[a], J[b_].sku) * z[a, b_] for a, b_ in pares) + tarifa_extra * pulp.lpSum(e.values())
    return ModeloDisyuntivo(m, z, S, P, T, b, e, atraso, costo)


def resolver(
    trabajos: list[Trabajo], cal: Calendario, cambios: Cambios, tarifa_extra: float, lunes: str | None, solver: dict, semilla: int
) -> tuple[ResultadoSolver, ResultadoSolver, list[Trabajo]]:
    """Dos pasos: primero el menor atraso ponderado; después, sin empeorarlo, el menor costo."""
    m = formular(trabajos, cal, cambios, tarifa_extra, lunes)
    opciones = {
        "semilla": semilla,
        "brecha": 1e-6,
        "limite_tiempo_s": solver["limite_tiempo_s"],
        "hilos": solver["hilos"],
        "limite_nodos": solver["nodos_segunda_opinion"],
    }
    m.problema.setObjective(m.atraso)
    paso_1 = resolver_highs(m.problema, **opciones)
    m.problema += m.atraso <= paso_1.objetivo + 1e-6, "no_empeorar_el_atraso"
    m.problema.setObjective(m.costo)
    paso_2 = resolver_highs(m.problema, **opciones, inicial=paso_1.valores)
    siguiente = {a: b for (a, b), v in m.z.items() if paso_2.valores[v.name] > 0.5}
    por_id, orden, actual = {j.id: j for j in trabajos}, [], "inicio"
    while actual in siguiente:
        actual = siguiente[actual]
        orden.append(por_id[actual])
    return paso_1, paso_2, orden
