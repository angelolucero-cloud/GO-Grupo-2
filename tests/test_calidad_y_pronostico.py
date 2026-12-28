"""Las etapas 1 y 2 reproducen lo entregado y no usan información del futuro."""

import numpy as np
import pandas as pd
import pytest

from src.u1_calidad import perdidas
from src.u2_pronostico import jerarquia as jq, numero_propio, validacion as val
from src.u2_pronostico.censura import reconstruir_demanda, serie_de_entrenamiento
from src.u2_pronostico.modelos import Pronosticador


@pytest.fixture(scope="module")
def entregada(rutas):
    return pd.read_csv(rutas.traspaso_e1, encoding="utf-8-sig")


def test_merma_y_sobrellenado_son_los_entregados(cfg, datos, entregada):
    c = cfg["calidad"]
    _, resumen = perdidas.carta_p(datos.atributos)
    sobre = perdidas.sobrellenado_por_formato(
        datos.llenado, c["semanas_fase_1"], c["semanas_fase_2"], c["inicio_desplazamiento_L1"]
    )
    por_linea = entregada.groupby("linea_envasado")["rho_merma"].first()
    por_formato = entregada.groupby("formato_L")["sobrellenado_mL_botella"].first()
    assert np.allclose(resumen.set_index("linea")["tasa_defectuosas"], por_linea)
    assert np.allclose(sobre.set_index("formato_L")["sobrellenado_mL_botella"], por_formato)


def test_censura_proporcional():
    ventas, dias = pd.Series([70.0, 70.0]), pd.Series([0, 2])
    assert reconstruir_demanda(ventas, dias, "Proporcional completo").tolist() == [70.0, 98.0]


def test_el_entrenamiento_no_mira_el_futuro(cfg, datos):
    """Si se inventa el futuro, el pronóstico no cambia."""
    demanda, corte = datos.demanda.sort_values(["sku", "semana"]), 119
    alterada = demanda.copy()
    futuro = alterada["semana"] > corte
    alterada.loc[futuro, "ventas_cajas"] = 99_999
    for sku in datos.skus:
        a, b = (
            serie_de_entrenamiento(d[d["sku"] == sku], corte, "Proporcional completo", cfg["pronostico"]["regla_pico"])
            for d in (demanda, alterada)
        )
        assert np.array_equal(a, b)


def test_las_ventanas_internas_terminan_antes_de_usarse(cfg, datos):
    cortes = val.cortes_de_ventanas(datos.demanda["semana"].nunique(), cfg["pronostico"])
    h = cfg["pronostico"]["horizonte"]
    for v in cortes:
        assert all(cortes[previa] + h <= cortes[v] for previa in val.ventanas_previas(v, cortes, h))


@pytest.mark.parametrize("metodo", jq.METODOS)
def test_la_jerarquia_siempre_suma(cfg, datos, metodo):
    pc, jer = cfg["pronostico"], jq.Jerarquia(datos.maestro)
    politicas = pd.DataFrame(
        {"modelo": "Ingenuo estacional", "censura": "Proporcional completo", "picos": "Conservar picos"}, index=jer.skus
    )
    train = jq.preparar_entrenamiento(datos.demanda, jer, politicas, 119, pc["regla_pico"])
    f = jq.pronosticar(
        metodo, train, jer, politicas, Pronosticador(pc["horizonte"], pc["periodo_estacional"]), pc["semanas_participacion"]
    )
    assert np.allclose(f["Planta"], f[jer.skus].sum(axis=1))
    assert all(np.allclose(f[f"Familia_{x}"], f[jer.de_familia(x)].sum(axis=1)) for x in jer.familias)


def test_wape_sin_ventas_queda_vacio():
    d = pd.DataFrame({"sku": "A", "real": [0.0, 0.0], "pronostico": [1.0, 3.0], "observable": True, "escala_mase": 2.0})
    m = val.medir(d, ["sku"]).iloc[0]
    assert np.isnan(m["WAPE_pct"]) and m["MASE"] == 1.0


def test_numero_propio_usa_solo_el_pasado(datos):
    ventas = datos.demanda.pivot(index="semana", columns="sku", values="ventas_cajas")
    alterada = ventas.copy()
    alterada.iloc[130:] = 1e6
    for a, b in zip(
        numero_propio.numeros_propios(ventas, 130, 13, 52, 13).values(),
        numero_propio.numeros_propios(alterada, 130, 13, 52, 13).values(),
    ):
        pd.testing.assert_frame_equal(a, b)
