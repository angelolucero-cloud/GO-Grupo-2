"""Prepara la serie de entrenamiento: quiebres de stock, faltantes y picos extremos.

Regla de oro: todo se calcula con semanas anteriores al corte. Nada del futuro entra al entrenamiento.
Materia: 3_Pronostico, ventas observadas contra demanda.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

ESCENARIOS = ("Sin ajuste", "Factor limitado a 2", "Proporcional completo")


def reconstruir_demanda(ventas: pd.Series, dias_sin_stock: pd.Series, escenario: str) -> pd.Series:
    """Si faltó stock d días, se vendió solo 7 − d días: la demanda se estima con el factor 7/(7 − d)."""
    validas = ventas.notna() & dias_sin_stock.ge(0) & dias_sin_stock.lt(7)
    factor = (7 / (7 - dias_sin_stock)).where(validas)
    if escenario == "Sin ajuste":
        factor = factor.where(factor.isna(), 1.0)
    elif escenario == "Factor limitado a 2":
        factor = factor.clip(upper=2)
    elif escenario != "Proporcional completo":
        raise ValueError(f"Escenario de censura desconocido: {escenario}")
    return ventas * factor


def imputar_con_pasado(serie: pd.Series, ventana: int = 13) -> np.ndarray:
    """Rellena faltantes con la mediana de hasta 13 semanas anteriores (nunca posteriores)."""
    y = serie.astype(float).reset_index(drop=True).copy()
    for i in y.index[y.isna()]:
        previos = y.iloc[max(0, i - ventana) : i].dropna()
        if previos.empty:
            raise ValueError("No hay semanas anteriores para rellenar el primer faltante.")
        y.iloc[i] = previos.median()
    return y.to_numpy(dtype=float)


def sustituir_picos(datos: pd.DataFrame, regla: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cambia un pico extremo por la mediana previa. Solo se usa como alternativa de entrenamiento.

    Un pico debe cumplir dos cosas: estar a más de 'puntaje' desviaciones robustas (1,4826·MAD) y ser
    más de 'razon' veces la mediana. Los datos originales no se tocan.
    """
    d = datos.sort_values("semana").reset_index(drop=True).copy()
    d["ventas_cajas"] = d["ventas_cajas"].astype(float)
    cambios = []
    for i in range(len(d)):
        fila = d.loc[i]
        if pd.isna(fila["ventas_cajas"]) or fila["dias_sin_stock"] != 0:
            continue
        previas = d.iloc[max(0, i - regla["semanas_previas"]) : i]
        limpias = previas[previas["ventas_cajas"].notna() & previas["dias_sin_stock"].eq(0)]
        comparables = limpias[limpias["promocion"].eq(fila["promocion"])]
        if len(comparables) < regla["minimo_misma_promocion"]:
            comparables = limpias
        if len(comparables) < regla["minimo_comparables"]:
            continue
        valores = comparables["ventas_cajas"].to_numpy()
        mediana = np.median(valores)
        escala = 1.4826 * np.median(np.abs(valores - mediana))
        if mediana <= 0 or escala <= 0:
            continue
        puntaje, razon = (fila["ventas_cajas"] - mediana) / escala, fila["ventas_cajas"] / mediana
        if puntaje > regla["puntaje"] and razon > regla["razon"]:
            cambios.append(
                {
                    "sku": fila["sku"],
                    "semana": int(fila["semana"]),
                    "venta": fila["ventas_cajas"],
                    "mediana_previa": mediana,
                    "puntaje": puntaje,
                    "veces_la_mediana": razon,
                }
            )
            d.loc[i, "ventas_cajas"] = mediana
    return d, pd.DataFrame(cambios)


def serie_de_entrenamiento(datos_sku: pd.DataFrame, corte: int, escenario: str, regla: dict | None = None) -> np.ndarray:
    """Primeras 'corte' semanas de un SKU, ya reconstruidas e imputadas. Con 'regla' también sustituye picos."""
    train = datos_sku.sort_values("semana").iloc[:corte]
    if regla is not None:
        train, _ = sustituir_picos(train, regla)
    return imputar_con_pasado(reconstruir_demanda(train["ventas_cajas"], train["dias_sin_stock"], escenario))
