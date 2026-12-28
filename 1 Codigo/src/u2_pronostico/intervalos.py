"""Intervalos de predicción del 80 % y 95 % a partir de los errores de validación, y su cobertura real."""

from __future__ import annotations

import numpy as np
import pandas as pd

NIVELES = (80, 95)


def margen(errores_abs: np.ndarray, nivel: int) -> float:
    """Cuantil 'higher': toma un error que de verdad ocurrió, sin interpolar."""
    return float(np.quantile(errores_abs, nivel / 100, method="higher"))


def construir_intervalos(pronostico: pd.DataFrame, errores: pd.DataFrame) -> pd.DataFrame:
    """pronostico: columnas nodo, horizonte, pronostico. Un margen por nodo, igual en los 13 horizontes."""
    por_nodo = {nodo: g["abs"].to_numpy() for nodo, g in errores.groupby("nodo")}
    t = pronostico.copy()
    for nivel in NIVELES:
        m = t["nodo"].map({nodo: margen(e, nivel) for nodo, e in por_nodo.items()})
        t[f"LI_{nivel}"], t[f"LS_{nivel}"] = (t["pronostico"] - m).clip(lower=0), t["pronostico"] + m
    return t


def cobertura_progresiva(errores: pd.DataFrame, cortes: dict[int, int], minimo: int) -> pd.DataFrame:
    """¿Cuántas ventas reales cayeron dentro del intervalo? Cada ventana se calibra solo con errores ya conocidos."""
    filas = []
    for ventana, corte in cortes.items():
        previos = errores[(errores["ventana"] < ventana) & (errores["semana"] <= corte)]
        for nodo, actual in errores[errores["ventana"] == ventana].groupby("nodo"):
            conocidos = previos.loc[previos["nodo"] == nodo, "abs"].to_numpy()
            if len(conocidos) < minimo:
                continue
            for nivel in NIVELES:
                filas.append(
                    {
                        "nodo": nodo,
                        "nivel": nivel,
                        "n": len(actual),
                        "dentro": int((actual["abs"] <= margen(conocidos, nivel)).sum()),
                    }
                )
    t = pd.DataFrame(filas).groupby(["nodo", "nivel"])[["n", "dentro"]].sum()
    t["cobertura_pct"] = 100 * t["dentro"] / t["n"]
    return t.reset_index()
