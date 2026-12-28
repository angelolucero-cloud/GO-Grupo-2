"""Incertidumbre del pronóstico (σ̂ por SKU y horizonte), su auditoría y la tabla que recibe el plan."""

from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd

COLUMNAS_TRASPASO = [
    "Fecha",
    "Horizonte",
    "SKU",
    "familia",
    "linea_envasado",
    "formato_L",
    "pronostico_cajas",
    "sigma_error_cajas",
    "n_errores",
    "sigma_error_cajas_original",
    "ajuste_sigma",
    "tasa_defectuosas_p",
    "rho_merma",
    "factor_produccion_bruta",
    "sobrellenado_mL_botella",
    "sobrellenado_L_caja",
    "litros_por_caja",
    "litros_efectivos_caja",
    "modelo_sku",
    "preparacion_entrenamiento",
    "metodo_reconciliacion",
]


def auditar_sigma(
    errores: pd.DataFrame, demanda: pd.DataFrame, maestro: pd.DataFrame, inventario: pd.DataFrame, p: dict
) -> tuple[int, pd.DataFrame, dict]:
    """Busca qué registro infla la σ̂ del SKU auditado y mide cuatro formas de tratarlo.

    Devuelve la semana culpable, la tabla de alternativas con su stock de seguridad y los hechos del registro.
    """
    sku, horizontes = p["auditoria_sigma"]["sku"], p["auditoria_sigma"]["horizontes"]
    e = errores[(errores["nodo"] == sku) & errores["horizonte"].isin(horizontes)]
    semana = int(e.loc[e["real"].idxmax(), "semana"])
    serie = demanda[demanda["sku"] == sku].set_index("semana")
    venta = float(serie.loc[semana, "ventas_cajas"])
    vecinas = serie.loc[[s for s in range(semana - 4, semana + 5) if s != semana and s in serie.index]]
    mediana = float(vecinas.loc[vecinas["promocion"] == 0, "ventas_cajas"].median())
    botellas = int(maestro.set_index("sku").loc[sku, "botellas_por_caja"])
    z = NormalDist().inv_cdf(float(inventario.set_index("sku").loc[sku, "nivel_servicio_objetivo"]))

    filas = []
    for h in horizontes:
        d = e[e["horizonte"] == h]
        culpable, error = d["semana"] == semana, d["pronostico"] - d["real"]
        en_cajas = error.where(~culpable, d["pronostico"] - d["real"] / botellas)
        for nombre, sigma in {
            "Original (todos los errores)": error.std(),
            "Sin el registro auditado (usada)": error[~culpable].std(),
            "Registro dividido por botellas/caja": en_cajas.std(),
            "Robusta: 1,4826 por MAD": 1.4826 * np.median(np.abs(error - np.median(error))),
        }.items():
            filas.append(
                {
                    "sku": sku,
                    "horizonte": h,
                    "alternativa": nombre,
                    "sigma_cajas": sigma,
                    "stock_seguridad_cajas": int(np.ceil(z * sigma)),
                }
            )
    hechos = {
        "sku": sku,
        "semana": semana,
        "venta_cajas": venta,
        "mediana_vecinas": mediana,
        "veces_la_mediana": venta / mediana,
        "venta_dividida_por_botellas": venta / botellas,
        "promocion": int(serie.loc[semana, "promocion"]),
        "dias_sin_stock": float(serie.loc[semana, "dias_sin_stock"]),
    }
    return semana, pd.DataFrame(filas), hechos


def calcular_sigma(errores: pd.DataFrame, sku_auditado: str, semana_auditada: int) -> pd.DataFrame:
    """Desviación estándar del error por SKU y horizonte. Solo se quita UN error: el del registro auditado."""
    d = errores.assign(error=errores["pronostico"] - errores["real"]).rename(columns={"nodo": "SKU", "horizonte": "Horizonte"})
    culpable = (d["SKU"] == sku_auditado) & (d["semana"] == semana_auditada)
    claves = ["SKU", "Horizonte"]
    original = d.groupby(claves)["error"].agg(sigma_error_cajas_original="std", n_original="size")
    usada = d[~culpable].groupby(claves)["error"].agg(sigma_error_cajas="std", n_errores="size")
    tabla = usada.join(original).reset_index()
    tabla["ajuste_sigma"] = np.where(
        tabla["n_errores"] < tabla["n_original"],
        f"Excluye el error del registro auditado {sku_auditado} semana {semana_auditada}",
        "Sin ajuste",
    )
    return tabla.drop(columns="n_original")


def armar_tabla(
    pronostico: pd.DataFrame,
    sigma: pd.DataFrame,
    calidad: pd.DataFrame,
    maestro: pd.DataFrame,
    politicas: pd.DataFrame,
    metodo: str,
) -> pd.DataFrame:
    """Une demanda, incertidumbre y calidad: una fila por SKU y semana, 9 × 13 = 117."""
    t = pronostico.merge(sigma, on=["SKU", "Horizonte"], validate="one_to_one")
    t = t.merge(
        maestro[["sku", "familia", "linea_envasado", "formato_L", "litros_por_caja"]],
        left_on="SKU",
        right_on="sku",
        validate="many_to_one",
    )
    t = t.merge(calidad, on=["linea_envasado", "formato_L"], validate="many_to_one")
    t["litros_efectivos_caja"] = t["litros_por_caja"] + t["sobrellenado_L_caja"]
    descripcion = {
        "Middle-Out": "HW aditivo de la familia × participación del SKU (52 semanas)",
        "Top-Down": "HW aditivo de la planta × participación del SKU (52 semanas)",
    }
    t["modelo_sku"] = descripcion.get(metodo) or t["SKU"].map(politicas["modelo"])
    t["preparacion_entrenamiento"] = t["SKU"].map("Censura: " + politicas["censura"] + "; picos: " + politicas["picos"])
    t["metodo_reconciliacion"] = metodo
    t["Fecha"] = pd.to_datetime(t["Fecha"]).dt.strftime("%Y-%m-%d")
    return t[COLUMNAS_TRASPASO].sort_values(["SKU", "Horizonte"]).reset_index(drop=True)


def comparar_con_entregada(nueva: pd.DataFrame, entregada: pd.DataFrame) -> pd.DataFrame:
    """Diferencia máxima, columna por columna, entre la tabla recalculada y la que ya entregó el grupo."""
    a = nueva.set_index(["SKU", "Horizonte"]).sort_index()
    b = entregada.set_index(["SKU", "Horizonte"]).sort_index()
    if not a.index.equals(b.index) or set(a.columns) != set(b.columns):
        raise ValueError("La tabla recalculada y la entregada no tienen las mismas filas o columnas.")
    filas = []
    for columna in a.columns:
        if pd.api.types.is_numeric_dtype(a[columna]):
            dif = (a[columna] - b[columna]).abs()
            filas.append(
                {
                    "columna": columna,
                    "diferencia_max": dif.max(),
                    "diferencia_relativa_max": (dif / b[columna].abs().clip(lower=1e-9)).max(),
                }
            )
        else:
            distintas = (a[columna].astype(str) != b[columna].astype(str)).sum()
            filas.append({"columna": columna, "diferencia_max": float(distintas), "diferencia_relativa_max": float(distintas)})
    return pd.DataFrame(filas)
