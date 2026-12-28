"""Junta en un solo objeto todo lo que el modelo necesita, con sus unidades.

Notación de las clases: x producción, I inventario, B atraso, SS stock de seguridad, d demanda.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from statistics import NormalDist

import numpy as np
import pandas as pd

from ..comun.datos import FAMILIAS, LINEAS


@dataclass(frozen=True)
class Parametros:
    """Diccionarios indexados por SKU, semana, familia, línea o recurso."""

    skus: list[str]
    semanas: list[int]
    semana_focal: int
    familia: dict  # sku -> familia
    linea: dict  # sku -> línea
    formato: dict  # sku -> litros del envase
    tasa: dict  # sku -> cajas/h de envasado
    litros: dict  # sku -> L de jarabe por caja, con sobrellenado
    rendimiento: dict  # sku -> 1 − merma
    demanda: dict  # (sku, t) -> cajas
    ss: dict  # (sku, t) -> cajas
    inicial: dict  # sku -> cajas
    lote_minimo: dict  # sku -> cajas brutas
    terminal: dict  # sku -> cajas exigidas al cierre
    compromiso: dict  # sku -> cajas vendibles pedidas en firme en la semana focal
    preparacion_h: dict  # sku -> h por lote (promedio, como en la Entrega 2)
    preparacion_clp: dict  # sku -> CLP por lote
    regular_h: dict  # (recurso, t) -> h; recurso en L1, L2, mezcla
    extra_max_h: dict  # (recurso, t) -> h
    extra_clp: dict  # (recurso, t) -> CLP/h
    tasa_mezcla: dict  # t -> L/h
    cip_mezcla_h: dict  # t -> h por limpieza
    costo_variable: dict  # sku -> CLP/caja bruta
    costo_inventario: dict  # sku -> CLP/caja-semana
    costo_atraso: dict  # sku -> CLP/caja-semana
    costo_deficit: float  # CLP/caja-semana bajo el SS
    costo_cip_hora: float  # CLP/h de limpieza
    jarabe_inicial: dict  # familia -> L disponibles para envasar en la semana 1

    def de_linea(self, linea: str) -> list[str]:
        return [s for s in self.skus if self.linea[s] == linea]

    def de_familia(self, familia: str) -> list[str]:
        return [s for s in self.skus if self.familia[s] == familia]

    def cota_produccion(self, sku: str, t: int) -> float:
        """M_it: cajas que haría la línea dedicada completa a este SKU, con todas sus horas extra."""
        recurso = self.linea[sku]
        return self.tasa[sku] * (self.regular_h[recurso, t] + self.extra_max_h[recurso, t])

    def con(self, **cambios) -> "Parametros":
        """Copia con algunos parámetros cambiados; sirve para los escenarios."""
        return replace(self, **cambios)


def stock_de_seguridad(tabla: pd.DataFrame, servicio: dict, columna: str = "sigma_error_cajas") -> dict:
    """SS = ⌈z_α·σ̂⌉ por SKU y semana (Inventarios II Parte 2, nivel de servicio por ciclo)."""
    z = {s: NormalDist().inv_cdf(float(a)) for s, a in servicio.items()}
    return {(f.SKU, int(f.Horizonte)): int(np.ceil(z[f.SKU] * getattr(f, columna))) for f in tabla.itertuples()}


def construir(tabla: pd.DataFrame, datos, cfg_plan: dict, factor_servicio: float = 0.0) -> Parametros:
    """Arma los parámetros desde la tabla de traspaso y los CSV del caso, y revisa que las unidades calcen."""
    maestro = datos.maestro.set_index("sku")
    inventario, cap = datos.inventario.set_index("sku"), datos.capacidad.set_index("t")
    skus, semanas = sorted(tabla["SKU"].unique()), list(range(1, cfg_plan["semanas"] + 1))
    claves = tabla.set_index(["SKU", "Horizonte"])
    unicos = tabla.drop_duplicates("SKU").set_index("SKU")
    _revisar_unidades(tabla, maestro, inventario, skus)

    familia, linea = maestro["familia"].to_dict(), maestro["linea_envasado"].to_dict()
    distintas = datos.setups[datos.setups["familia_origen"] != datos.setups["familia_destino"]]
    cip_promedio = distintas["horas_limpieza_cip"].mean()
    formato_h = cfg_plan["horas_cambio_formato_L2"]
    demanda = claves["pronostico_cajas"].to_dict()
    servicio = {s: float(inventario.loc[s, "nivel_servicio_objetivo"]) + factor_servicio for s in skus}
    ultimas = semanas[-cfg_plan["semanas_reserva_terminal"] :]
    cobertura = cfg_plan["cobertura_terminal"]
    recursos = (*LINEAS, "mezcla")
    extra_clp = {
        (r, t): float(cap.loc[t, f"costo_hora_extra_{'mezcla' if r == 'mezcla' else 'L2'}_clp"])
        for r in recursos
        for t in semanas
    }
    for t in semanas:  # el caso no trae tarifa para L1: se usa la de L2 (supuesto declarado)
        extra_clp["L1", t] *= cfg_plan["factor_tarifa_extra_L1"]

    return Parametros(
        skus=skus,
        semanas=semanas,
        semana_focal=cfg_plan["semana_focal"],
        familia=familia,
        linea=linea,
        formato=maestro["formato_L"].to_dict(),
        tasa=maestro["tasa_envasado_cajas_h"].astype(float).to_dict(),
        litros=unicos["litros_efectivos_caja"].to_dict(),
        rendimiento=(1 - unicos["rho_merma"]).to_dict(),
        demanda=demanda,
        ss=stock_de_seguridad(tabla, servicio),
        inicial=inventario["inventario_inicial_cajas"].astype(float).to_dict(),
        lote_minimo=inventario["lote_minimo_cajas"].astype(float).to_dict(),
        terminal={s: math.ceil(cobertura[familia[s]] * sum(demanda[s, t] for t in ultimas) / len(ultimas)) for s in skus},
        compromiso=datos.compromisos.groupby("sku")["cantidad_comprometida_cajas"].sum().astype(float).to_dict(),
        preparacion_h={s: cip_promedio + (formato_h if linea[s] == "L2" else 0.0) for s in skus},
        preparacion_clp={
            s: cip_promedio * datos.costo_cip_hora + (cfg_plan["costo_cambio_formato"] if linea[s] == "L2" else 0.0) for s in skus
        },
        regular_h={(r, t): float(cap.loc[t, f"horas_{r}_regular"]) for r in recursos for t in semanas},
        extra_max_h={(r, t): float(cap.loc[t, f"horas_{r}_extra_max"]) for r in recursos for t in semanas},
        extra_clp=extra_clp,
        tasa_mezcla=cap["tasa_mezcla_L_h"].astype(float).to_dict(),
        cip_mezcla_h=cap["cip_mezcla_horas"].astype(float).to_dict(),
        costo_variable=maestro["costo_variable_caja_clp"].astype(float).to_dict(),
        costo_inventario=maestro["costo_inventario_caja_semana_clp"].astype(float).to_dict(),
        costo_atraso=maestro["penalidad_atraso_caja_semana_clp"].astype(float).to_dict(),
        costo_deficit=float(cfg_plan["penalizacion_deficit_reserva"]),
        costo_cip_hora=datos.costo_cip_hora,
        jarabe_inicial={f: float(cfg_plan["jarabe_inicial_L"][f]) for f in FAMILIAS},
    )


def _revisar_unidades(tabla, maestro, inventario, skus) -> None:
    """Asserts de unidades: mL/botella × botellas/caja ÷ 1.000 = L/caja, y claves completas."""
    t = tabla.assign(
        botellas=tabla["SKU"].map(maestro["botellas_por_caja"]), nominal=tabla["SKU"].map(maestro["litros_por_caja"])
    )
    assert not tabla.duplicated(["SKU", "Horizonte"]).any(), "Hay combinaciones SKU-semana repetidas en el traspaso."
    assert set(maestro.index) == set(inventario.index) == set(skus), "Los SKU no coinciden entre tablas."
    assert np.allclose(t["sobrellenado_mL_botella"] * t["botellas"] / 1000, t["sobrellenado_L_caja"]), (
        "Sobrellenado: mL y L no calzan."
    )
    assert np.allclose(t["nominal"] + t["sobrellenado_L_caja"], t["litros_efectivos_caja"]), "Litros efectivos mal calculados."
    assert tabla["rho_merma"].between(0, 1, inclusive="left").all(), "La merma debe ser una fracción entre 0 y 1."
    assert (tabla[["pronostico_cajas", "sigma_error_cajas"]] >= 0).all().all(), "Demanda o σ̂ negativas."
    assert (inventario["lead_time_jarabe_semanas"] == 1).all(), "El modelo supone una semana de lead time de jarabe."
    assert set(LINEAS) == set(maestro["linea_envasado"])
