"""El verificador del plan acepta el plan entregado y rechaza cualquier versión rota."""

from copy import deepcopy
from itertools import permutations, product

import numpy as np
import pytest

from src.u3_plan import heuristica, rutas as rt, verificador as vf


def _revisar(p, s):
    return vf.verificar(p, s, vf.horas_promedio(p, s)).set_index("restriccion")["cumple"]


def test_el_plan_entregado_es_factible_y_cuesta_lo_informado(p, plan):
    assert _revisar(p, plan).all()
    recalculado = vf.recalcular_costos(p, plan, *vf.costo_preparacion_promedio(p, plan))
    assert sum(recalculado.values()) == pytest.approx(949_331_495.934075, abs=0.01)


def test_la_heuristica_es_factible_y_cuesta_mas(p, plan):
    referencia, _ = heuristica.plan_de_referencia(p)
    assert _revisar(p, referencia).all() and referencia.total > plan.total


def _producir_de_mas(p, s):
    i, t = "FUN-B05", 5
    s.x[i, t] += 3000


def _sin_preparar(p, s):
    i, t = next(k for k, v in s.x.items() if v > 1)
    s.y[i, t] = 0.0


def _bajo_el_lote_minimo(p, s):
    i, t = next(k for k, v in s.x.items() if v > p.lote_minimo[k[0]] + 10)
    s.x[i, t] = p.lote_minimo[i] / 2


def _sin_pedidos_en_firme(p, s):
    s.x["NEC-D15", p.semana_focal] = p.lote_minimo["NEC-D15"]


def _inventar_jarabe(p, s):
    s.J["CIT", 6] += 5000


def _pasar_el_tope_de_extra(p, s):
    s.extra["L1", 7] = p.extra_max_h["L1", 7] + 1


@pytest.mark.parametrize(
    "romper, falla",
    [
        (_producir_de_mas, "Balance de inventario (cajas)"),
        (_sin_preparar, "Producción solo si hay preparación (cajas)"),
        (_bajo_el_lote_minimo, "Lote mínimo (cajas)"),
        (_sin_pedidos_en_firme, "Pedidos en firme de la semana 12 (cajas)"),
        (_inventar_jarabe, "Jarabe disponible con una semana de anticipación (L)"),
        (_pasar_el_tope_de_extra, "Tope de horas extra de L1 (h)"),
    ],
)
def test_el_verificador_rechaza_un_plan_roto(p, plan, romper, falla):
    roto = deepcopy(plan)
    romper(p, roto)
    revision = _revisar(p, roto)
    assert not revision[falla]
    with pytest.raises(vf.PlanInfactible):
        vf.exigir_factible(vf.verificar(p, roto, vf.horas_promedio(p, roto)), "Plan roto")


def test_contar_limpiezas_es_igual_a_probar_todos_los_ordenes():
    """La programación dinámica contra fuerza bruta: 3 semanas, 3 productos y capacidad justa."""
    azar, estados = np.random.default_rng(7), ["A", "B", "C"]
    for _ in range(25):
        horas = {q: round(float(azar.uniform(0.5, 3)), 1) for q in permutations(estados, 2)}
        pesos = {q: 74_000 * h for q, h in horas.items()}
        activos = {t: [a for a in estados if azar.random() < 0.6] for t in (1, 2, 3)}
        produccion = {t: float(azar.uniform(34, 38)) if activos[t] else 0.0 for t in activos}
        regular, extra, tarifa = ({t: v for t in activos} for v in (40.0, 6.0, 168_000.0))
        h, k = {**horas, **{(a, a): 0.0 for a in estados}}, {**pesos, **{(a, a): 0.0 for a in estados}}

        mejor = float("inf")
        for inicio in estados:
            for ordenes in product(*[list(permutations(activos[t])) if activos[t] else [()] for t in activos]):
                for finales in product(estados, repeat=3):
                    estado, total = inicio, 0.0
                    for t, orden, final in zip(activos, ordenes, finales):
                        paradas = [estado, *orden, final]
                        prep = sum(h[q] for q in zip(paradas, paradas[1:]))
                        usa = max(0.0, produccion[t] + prep - regular[t])
                        total += (
                            sum(k[q] for q in zip(paradas, paradas[1:]))
                            + usa * tarifa[t]
                            + (float("inf") if usa > extra[t] + 1e-6 else 0)
                        )
                        estado = final
                    mejor = min(mejor, total)
        if mejor == float("inf"):
            with pytest.raises(ValueError):
                rt.mejor_ruta(activos, estados, horas, pesos, produccion, regular, extra, tarifa)
        else:
            ruta = rt.mejor_ruta(activos, estados, horas, pesos, produccion, regular, extra, tarifa)
            assert sum(s.costo_preparacion + s.costo_extra for s in ruta) == pytest.approx(mejor)
