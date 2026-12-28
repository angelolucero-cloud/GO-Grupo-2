"""Modelo de lotes con capacidad para 13 semanas (4_Produccion_Inventario, lot-sizing capacitado).

La formulación es la misma de la Entrega 2. Lo único que se puede cambiar es CÓMO se representan las
preparaciones, y para eso el modelo recibe un objeto 'preparacion' con tres métodos:
    preparar(modelo, variables, p)  agrega las variables y restricciones que necesite
    horas(recurso, t)               horas de preparación que gasta el recurso en la semana
    costo()                         pesos de todas las preparaciones
Así el plan original y el corregido se comparan con exactamente las mismas restricciones restantes.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import pulp

from ..comun.datos import FAMILIAS, LINEAS
from .parametros import Parametros


@dataclass
class ModeloPlan:
    """El problema de PuLP con acceso cómodo a sus variables y a cada componente del costo."""

    problema: pulp.LpProblem
    p: Parametros
    preparacion: object
    x: dict
    I: dict
    B: dict
    u: dict
    y: dict
    z: dict
    V: dict
    J: dict
    extra: dict
    componentes: dict

    def valores(self, solucion: dict) -> "Solucion":
        """Convierte los valores del solver en tablas simples, ya sin depender de PuLP."""
        leer = lambda variables: {k: float(solucion[v.name]) for k, v in variables.items()}
        costo = {n: _evaluar(e, solucion) for n, e in self.componentes.items()}
        return Solucion(
            x=leer(self.x),
            I=leer(self.I),
            B=leer(self.B),
            u=leer(self.u),
            y=leer(self.y),
            z=leer(self.z),
            V=leer(self.V),
            J=leer(self.J),
            extra=leer(self.extra),
            costo=costo,
            rutas=self.preparacion.leer(solucion),
        )


@dataclass
class Solucion:
    """Un plan: cantidades y costos. No sabe de dónde salió (solver o heurística)."""

    x: dict
    I: dict
    B: dict
    u: dict
    y: dict
    z: dict
    V: dict
    J: dict
    extra: dict
    costo: dict
    rutas: dict | None = None

    @property
    def total(self) -> float:
        return sum(self.costo.values())


class PreparacionPromedio:
    """La de la Entrega 2: cada SKU activo gasta un tiempo fijo, sin importar el orden.

    Envasado: 1,9 h por SKU en L1 (promedio de las seis limpiezas) y 2,5 h en L2 (se suma 0,6 h de formato).
    Mezcla: 1,2 h por cada familia que se prepara en la semana.
    """

    def __init__(self, horas: dict | None = None, costo_sku: dict | None = None):
        self._horas, self._costo_sku = horas, costo_sku

    def preparar(self, modelo: pulp.LpProblem, v: dict, p: Parametros) -> None:
        self.v, self.p = v, p
        self.s = self._horas or p.preparacion_h
        self.k = self._costo_sku or p.preparacion_clp

    def horas(self, recurso: str, t: int):
        if recurso == "mezcla":
            return self.p.cip_mezcla_h[t] * pulp.lpSum(self.v["z"][f, t] for f in FAMILIAS)
        return pulp.lpSum(self.s[i] * self.v["y"][i, t] for i in self.p.de_linea(recurso))

    def costo_envasado(self):
        return pulp.lpSum(self.k[i] * self.v["y"][i, t] for i in self.p.skus for t in self.p.semanas)

    def costo_mezcla(self):
        return pulp.lpSum(
            self.p.costo_cip_hora * self.p.cip_mezcla_h[t] * self.v["z"][f, t] for f in FAMILIAS for t in self.p.semanas
        )

    def leer(self, solucion: dict) -> None:
        return None


def construir_modelo(p: Parametros, preparacion=None, nombre: str = "Planificacion_Bebidas_del_Maipo") -> ModeloPlan:
    """Escribe las variables, las restricciones y la función objetivo.

    Los nombres y el orden son los de la Entrega 2: así CBC recorre el mismo camino y entrega el mismo plan.
    """
    preparacion = preparacion or PreparacionPromedio()
    m = pulp.LpProblem(nombre, pulp.LpMinimize)
    N, T, S = p.skus, p.semanas, [(i, t) for i in p.skus for t in p.semanas]
    F = [(f, t) for f in FAMILIAS for t in T]

    x = pulp.LpVariable.dicts("produccion_bruta", S, lowBound=0)
    I = pulp.LpVariable.dicts("inventario", S, lowBound=0)
    B = pulp.LpVariable.dicts("atraso", S, lowBound=0)
    y = pulp.LpVariable.dicts("preparacion", S, cat="Binary")
    V = pulp.LpVariable.dicts("jarabe_preparado", F, lowBound=0)
    z = pulp.LpVariable.dicts("familia_activa_mezcla", F, cat="Binary")
    J = pulp.LpVariable.dicts("inventario_jarabe", F, lowBound=0)
    u = pulp.LpVariable.dicts("deficit_reserva", S, lowBound=0)
    extra = {
        (r, t): pulp.LpVariable(f"extra_{r}_{t}", lowBound=0, upBound=p.extra_max_h[r, t]) for r in (*LINEAS, "mezcla") for t in T
    }
    v = {"x": x, "I": I, "B": B, "y": y, "V": V, "z": z, "J": J, "u": u, "extra": extra}
    preparacion.preparar(m, v, p)

    # (1) Balance: inventario neto de hoy = el de ayer + producción útil − demanda. Lo no atendido queda en B.
    for k, i in enumerate(N):
        for t in T:
            antes = p.inicial[i] if t == 1 else I[i, t - 1] - B[i, t - 1]
            m += I[i, t] - B[i, t] == antes + p.rendimiento[i] * x[i, t] - p.demanda[i, t], f"balance_{k}_{t}"
    # (2) Enlace: solo se produce lo que se preparó. M es lo máximo que alcanza a hacer la línea.
    for k, i in enumerate(N):
        for t in T:
            m += x[i, t] <= p.cota_produccion(i, t) * y[i, t], f"enlace_{k}_{t}"
    # (3) Capacidad de cada línea: horas de producir + horas de preparar ≤ regulares + extra.
    for linea in LINEAS:
        for t in T:
            producir = pulp.lpSum((1.0 / p.tasa[i]) * x[i, t] for i in p.de_linea(linea))
            m += producir + preparacion.horas(linea, t) <= p.regular_h[linea, t] + extra[linea, t], f"capacidad_{linea}_{t}"
    # (4) Capacidad de la mezcladora, en horas: litros ÷ (L/h) + limpiezas.
    for t in T:
        mezclar = pulp.lpSum(V[f, t] for f in FAMILIAS) / p.tasa_mezcla[t]
        m += mezclar + preparacion.horas("mezcla", t) <= p.regular_h["mezcla", t] + extra["mezcla", t], f"capacidad_mezcla_{t}"
        tope = p.tasa_mezcla[t] * (p.regular_h["mezcla", t] + p.extra_max_h["mezcla", t])
        for f in FAMILIAS:
            m += V[f, t] <= tope * z[f, t], f"activar_mezcla_{f}_{t}"
    # (5) Stock de seguridad como meta: si no se alcanza, el déficit u se paga.
    for k, i in enumerate(N):
        for t in T:
            m += I[i, t] - B[i, t] + u[i, t] >= float(p.ss[i, t]), f"meta_reserva_{k}_{t}"
    # (6) Lote mínimo y lead time: lo que se mezcla en la semana t − 1 se envasa desde la semana t.
    for k, i in enumerate(N):
        for t in T:
            m += x[i, t] >= p.lote_minimo[i] * y[i, t], f"lote_minimo_{k}_{t}"
    for f in FAMILIAS:
        for t in T:
            disponible = p.jarabe_inicial[f] if t == 1 else J[f, t - 1] + V[f, t - 1]
            consumo = pulp.lpSum(p.litros[i] * x[i, t] for i in p.de_familia(f))
            m += J[f, t] == disponible - consumo, f"balance_jarabe_{f}_{t}"
    # (7) Fin de horizonte: no terminar con la bodega vacía justo antes del verano.
    for k, i in enumerate(N):
        m += I[i, T[-1]] - B[i, T[-1]] >= p.terminal[i], f"reserva_terminal_{k}"
    # (8) Pedidos en firme de la semana focal, con producción de esa semana.
    for k, i in enumerate(N):
        if i in p.compromiso:
            m += p.rendimiento[i] * x[i, p.semana_focal] >= p.compromiso[i], f"compromiso_semana_{p.semana_focal}_{k}"

    componentes = {
        "Producción": pulp.lpSum(p.costo_variable[i] * x[i, t] for i, t in S),
        "Inventario": pulp.lpSum(p.costo_inventario[i] * I[i, t] for i, t in S),
        "Atrasos": pulp.lpSum(p.costo_atraso[i] * B[i, t] for i, t in S),
        "Preparaciones de envasado": preparacion.costo_envasado(),
        "Preparaciones de mezcla": preparacion.costo_mezcla(),
        "Horas extra": pulp.lpSum(p.extra_clp[r, t] * e for (r, t), e in extra.items()),
        "Déficit de reserva": pulp.lpSum(p.costo_deficit * u[i, t] for i, t in S),
    }
    m.setObjective(pulp.lpSum(componentes.values()))
    return ModeloPlan(m, p, preparacion, x, I, B, u, y, z, V, J, extra, componentes)


def tamano_esperado(p: Parametros) -> tuple[int, int]:
    """Cuántas variables y restricciones debe tener el modelo con promedios. Con 9 SKU y 13 semanas: 741 y 603."""
    n, t, f = len(p.skus), len(p.semanas), len(FAMILIAS)
    variables = 5 * n * t + 3 * f * t + 3 * t  # x, I, B, y, u;  V, z, J;  horas extra de L1, L2 y mezcla
    # balance, enlace, reserva y lote;  jarabe y activación;  capacidades;  terminal;  pedidos en firme
    restricciones = 4 * n * t + 2 * f * t + 3 * t + n + len(p.compromiso)
    return variables, restricciones


def _evaluar(expresion, solucion: dict) -> float:
    if isinstance(expresion, (int, float)):
        return float(expresion)
    return float(expresion.constant) + sum(float(c) * solucion[v.name] for v, c in expresion.items())


def a_tabla(p: Parametros, s: Solucion) -> pd.DataFrame:
    """Plan por SKU y semana, listo para guardar."""
    filas = []
    for i in p.skus:
        for t in p.semanas:
            filas.append(
                {
                    "SKU": i,
                    "Familia": p.familia[i],
                    "Linea": p.linea[i],
                    "Semana": t,
                    "Demanda_cajas": p.demanda[i, t],
                    "Stock_seguridad_cajas": p.ss[i, t],
                    "Preparado": round(s.y[i, t]),
                    "Produccion_bruta_cajas": s.x[i, t],
                    "Produccion_vendible_cajas": p.rendimiento[i] * s.x[i, t],
                    "Inventario_final_cajas": s.I[i, t],
                    "Atraso_final_cajas": s.B[i, t],
                    "Deficit_reserva_cajas": s.u[i, t],
                    "Horas_produccion": s.x[i, t] / p.tasa[i],
                }
            )
    return pd.DataFrame(filas)
