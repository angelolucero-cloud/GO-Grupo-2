"""Política de referencia sin solver: lote por lote y, si algo no cabe, se mueve de semana con reglas fijas.

Materia: 4_Produccion_Inventario, lote por lote. Usa los mismos datos, el mismo verificador y la misma
función de costo que el modelo, para que la comparación sea justa.
"""

from __future__ import annotations

from ..comun.datos import FAMILIAS, LINEAS
from .modelo import Solucion
from .parametros import Parametros
from .verificador import RECURSOS, costo_preparacion_promedio, horas_produccion, horas_promedio, recalcular_costos

NOMBRE, EPS = "Lote por lote ajustado", 1e-7


class ReglaSinPlan(RuntimeError):
    """La regla movió todo lo que sabía mover y aun así algo no cabe. No significa que no exista un plan."""


def lote_por_lote(p: Parametros) -> dict:
    """Produce justo lo que falta para cubrir la demanda y el stock de seguridad de cada semana."""
    x = {}
    for i in p.skus:
        neto = p.inicial[i]
        for t in p.semanas:
            meta = p.ss[i, t] if t < p.semanas[-1] else max(p.ss[i, t], p.terminal[i])
            pedir = max(0.0, p.demanda[i, t] + meta - neto) / p.rendimiento[i]
            if t == p.semana_focal:
                pedir = max(pedir, p.compromiso.get(i, 0.0) / p.rendimiento[i])
            if pedir > 1e-8:
                pedir = max(pedir, p.lote_minimo[i])
            x[i, t] = pedir if t > 1 else 0.0  # semana 1: todavía no hay jarabe
            neto += p.rendimiento[i] * x[i, t] - p.demanda[i, t]
    return x


def ajustar_envasado(p: Parametros, x: dict) -> int:
    """Mueve producción de semanas sobrecargadas: primero a la semana libre anterior más cercana; si no, después."""

    def carga(linea, t):
        return sum(x[i, t] / p.tasa[i] + (p.preparacion_h[i] if x[i, t] > EPS else 0.0) for i in p.de_linea(linea))

    tope = {(linea, t): p.regular_h[linea, t] + p.extra_max_h[linea, t] for linea in LINEAS for t in p.semanas}
    movimientos = 0
    for linea in LINEAS:
        for origen in p.semanas:
            while (exceso := carga(linea, origen) - tope[linea, origen]) > EPS:
                destinos = sorted((t for t in p.semanas if t not in (1, origen)), key=lambda t: (t > origen, abs(t - origen), t))
                if not _mover(p, x, linea, origen, destinos, exceso, carga, tope):
                    raise ReglaSinPlan(f"no logró acomodar {linea} en la semana {origen}")
                movimientos += 1
    return movimientos


def _mover(p, x, linea, origen, destinos, exceso, carga, tope) -> bool:
    for destino in destinos:
        holgura = tope[linea, destino] - carga(linea, destino)
        for i in p.de_linea(linea):
            cantidad, ya = x[i, origen], x[i, destino]
            if cantidad <= EPS:
                continue
            nueva = ya <= EPS
            espacio = min(
                max(0.0, (holgura - (p.preparacion_h[i] if nueva else 0.0)) * p.tasa[i]),
                max(0.0, p.cota_produccion(i, destino) - ya),
            )
            minimo = p.lote_minimo[i] if nueva else EPS
            protegido = p.compromiso.get(i, 0.0) / p.rendimiento[i] if origen == p.semana_focal else 0.0
            if protegido <= EPS and cantidad <= espacio + EPS:
                mover = cantidad
            else:  # se mueve una parte, dejando al menos el lote mínimo y los pedidos en firme
                mover = min(espacio, cantidad - max(p.lote_minimo[i], protegido), max(exceso * p.tasa[i], minimo))
            if mover <= EPS or mover < minimo - EPS:
                continue
            x[i, origen] -= mover
            x[i, destino] += mover
            return True
    return False


def programar_mezcla(p: Parametros, x: dict) -> dict:
    """Prepara el jarabe la semana anterior a usarlo; si no cabe, antes."""
    V = {(f, t): 0.0 for f in FAMILIAS for t in p.semanas}
    for consumo in p.semanas[1:]:
        for f in FAMILIAS:
            falta = sum(p.litros[i] * x[i, consumo] for i in p.de_familia(f))
            for t in range(consumo - 1, 0, -1):
                if falta <= EPS:
                    break
                activas = sum(V[g, t] > EPS for g in FAMILIAS) + (V[f, t] <= EPS)
                libres = (
                    p.regular_h["mezcla", t]
                    + p.extra_max_h["mezcla", t]
                    - activas * p.cip_mezcla_h[t]
                    - sum(V[g, t] for g in FAMILIAS) / p.tasa_mezcla[t]
                )
                litros = min(falta, max(0.0, libres * p.tasa_mezcla[t]))
                if litros > EPS:
                    V[f, t] += litros
                    falta -= litros
            if falta > EPS:
                raise ReglaSinPlan(f"no alcanza a mezclar {f} para la semana {consumo}")
    return V


def plan_de_referencia(p: Parametros) -> tuple[Solucion, int]:
    """Plan completo de la heurística y cuántos movimientos necesitó."""
    x = lote_por_lote(p)
    movimientos = ajustar_envasado(p, x)
    V = programar_mezcla(p, x)
    I, B, u, J = {}, {}, {}, {}
    for i in p.skus:
        neto = p.inicial[i]
        for t in p.semanas:
            neto += p.rendimiento[i] * x[i, t] - p.demanda[i, t]
            I[i, t], B[i, t], u[i, t] = max(0.0, neto), max(0.0, -neto), max(0.0, p.ss[i, t] - neto)
    for f in FAMILIAS:
        saldo = p.jarabe_inicial[f]
        for t in p.semanas:
            saldo += (V[f, t - 1] if t > 1 else 0.0) - sum(p.litros[i] * x[i, t] for i in p.de_familia(f))
            J[f, t] = saldo
    s = Solucion(
        x=x,
        I=I,
        B=B,
        u=u,
        y={k: float(v > EPS) for k, v in x.items()},
        z={k: float(v > EPS) for k, v in V.items()},
        V=V,
        J=J,
        extra={},
        costo={},
    )
    preparar = horas_promedio(p, s)
    s.extra = {
        (r, t): max(0.0, horas_produccion(p, s, r, t) + preparar(r, t) - p.regular_h[r, t]) for r in RECURSOS for t in p.semanas
    }
    s.costo = recalcular_costos(p, s, *costo_preparacion_promedio(p, s))
    return s, movimientos
