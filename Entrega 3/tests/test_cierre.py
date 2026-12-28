"""El plan con limpiezas por secuencia y la programación dinámica deben dar el mismo costo para las mismas cantidades."""

import pandas as pd
import pytest

from src.comun.datos import FAMILIAS, LINEAS
from src.comun.solvers import resolver_highs
from src.u3_plan import modelo, verificador as vf
from src.u3_plan.rutas import SemanaProgramada
from src.u5_cierre import contabilidad, plan_corregido as pc
from src.u5_cierre.representacion import PreparacionPorSecuencia, punto_de_partida, recorrer


@pytest.fixture(scope="module")
def exigencia(p):
    """Horas de la semana 12 que dependen del producto del lunes (valores de prueba)."""
    return {
        linea: SemanaProgramada(
            p.semana_focal,
            {i: 5.0 for i in p.de_linea(linea)},
            {i: 370_000.0 for i in p.de_linea(linea)},
            {i: p.de_linea(linea)[0] for i in p.de_linea(linea)},
        )
        for linea in LINEAS
    }


def test_el_modelo_por_secuencia_cuesta_lo_mismo_que_contar_a_mano(p, plan, cambios, exigencia):
    """Con las cantidades fijas en las del plan entregado, los dos métodos independientes coinciden."""
    rutas = contabilidad.rutas_reales(p, plan, cambios, exigencia)
    esperado = sum(contabilidad.costo_real(plan, rutas).values())
    m = modelo.construir_modelo(p, PreparacionPorSecuencia(cambios, exigencia), "Prueba")
    inicial = punto_de_partida(m, plan, rutas)
    for clave, v in {**m.x, **m.V}.items():
        cantidad = (plan.x if clave[0] in p.skus else plan.V)[clave]
        v.lowBound, v.upBound = max(0.0, cantidad - 1e-3), cantidad + 1e-3
    r = resolver_highs(m.problema, 2026, 1e-6, 120, 1, inicial)
    assert r.objetivo == pytest.approx(esperado, rel=1e-6)

    s = m.valores(r.valores)
    limpiezas, revision = pc.revisar_rutas(p, s, cambios, exigencia)
    assert revision["cumple"].all()
    horas = limpiezas.set_index(["maquina", "semana"])["horas_limpieza"].to_dict()
    assert vf.verificar(p, s, lambda recurso, t: horas[recurso, t])["cumple"].all()


def test_las_limpiezas_reales_son_menos_que_las_reservadas_pero_no_en_todas_las_semanas(p, plan, cambios, exigencia):
    rutas = contabilidad.rutas_reales(p, plan, cambios, exigencia)
    t = contabilidad.tabla_de_limpiezas(p, plan, rutas, {"L1": 4.0, "L2": 3.0})
    assert t["horas_necesarias"].sum() < t["horas_reservadas_entrega_2"].sum()
    assert not t["reserva_alcanza"].all()


def test_el_estado_pasa_de_una_semana_a_la_siguiente(p, plan, cambios, exigencia):
    for ruta in contabilidad.rutas_reales(p, plan, cambios, exigencia).values():
        assert all(a.queda_en == b.viene_de for a, b in zip(ruta, ruta[1:]))


def test_los_cambios_se_ordenan_aunque_la_linea_vuelva_al_producto_heredado():
    assert recorrer("A", [("A", "B"), ("B", "A"), ("A", "C")]) == ["A", "B", "A", "C"]
    with pytest.raises(AssertionError, match="sin conectar"):
        recorrer("A", [("B", "C"), ("C", "B")])


def test_la_mezcladora_limpia_solo_al_cambiar_de_familia(p, plan, cambios, exigencia):
    ruta = contabilidad.rutas_reales(p, plan, cambios, exigencia)["mezcla"]
    paradas = [ruta[0].viene_de] + [a for s in ruta for a in (*s.orden, s.queda_en)]
    cambios_de_familia = sum(a != b for a, b in zip(paradas, paradas[1:]))
    assert set(paradas) <= set(FAMILIAS)
    assert sum(s.horas for s in ruta) == pytest.approx(1.2 * cambios_de_familia)


def test_contrastar_actualiza_solo_el_estado_usado():
    e = SemanaProgramada(12, {"A": 5.0, "B": 7.0}, {"A": 1.0, "B": 2.0}, {"A": "B", "B": "A"})
    nueva = e.con("A", 6.0, 3.0, "A")
    assert (nueva.horas, nueva.pesos, nueva.termina) == ({"A": 6.0, "B": 7.0}, {"A": 3.0, "B": 2.0}, {"A": "A", "B": "A"})
    assert e.horas["A"] == 5.0


def test_las_tablas_del_repositorio_coinciden_con_las_cifras(rutas):
    """Toda cifra citable debe apuntar a un archivo que existe."""
    if not (rutas.resultados / "cifras_informe.csv").is_file():
        pytest.skip("todavía no se corre main.py")
    cifras = pd.read_csv(rutas.resultados / "cifras_informe.csv", encoding="utf-8-sig")
    assert all((rutas.raiz / f).is_file() for f in cifras["archivo"].unique())
