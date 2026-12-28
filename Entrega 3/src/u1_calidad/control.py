"""Cartas X̄–R: límites con la Fase I y señales con tres reglas de Nelson.

Materia: 2_Calidad_II, control estadístico de procesos.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

PROCESOS = (("L1", 0.5), ("L2", 1.5), ("L2", 3.0))


def nombre_proceso(linea: str, formato: float) -> str:
    return f"{linea} - {formato} L"


def resumir_subgrupos(llenado: pd.DataFrame, fase_1: list[int], fase_2: list[int]) -> pd.DataFrame:
    """Media y rango de cada subgrupo de 5 botellas, con su fase, turno, SKU y hora."""
    grupos = llenado.groupby("subgrupo")
    tabla = grupos.agg(
        media=("volumen_mL", "mean"),
        maximo=("volumen_mL", "max"),
        minimo=("volumen_mL", "min"),
        linea=("linea", "first"),
        formato_L=("formato_L", "first"),
        fecha=("fecha", "first"),
        semana=("semana_registro", "first"),
        turno=("turno", "first"),
        sku=("sku", "first"),
        hora=("hora", "first"),
    ).reset_index()
    tabla["rango"] = tabla["maximo"] - tabla["minimo"]
    tabla["fase"] = np.select([tabla["semana"].isin(fase_1), tabla["semana"].isin(fase_2)], ["I", "II"], "fuera")
    return tabla.drop(columns=["maximo", "minimo"])


def limites_xr(subgrupos: pd.DataFrame, c: dict) -> pd.DataFrame:
    """Límites de las dos cartas por proceso, calculados solo con los subgrupos recibidos (Fase I)."""
    filas = []
    for linea, formato in PROCESOS:
        base = subgrupos[(subgrupos["linea"] == linea) & (subgrupos["formato_L"] == formato)]
        x, r = base["media"].mean(), base["rango"].mean()
        filas.append(
            {
                "linea": linea,
                "formato_L": formato,
                "subgrupos": len(base),
                "LIC_R": c["D3"] * r,
                "LC_R": r,
                "LSC_R": c["D4"] * r,
                "LIC_X": x - c["A2"] * r,
                "LC_X": x,
                "LSC_X": x + c["A2"] * r,
            }
        )
    return pd.DataFrame(filas).set_index(["linea", "formato_L"])


def buscar_senales(valores: np.ndarray, lic: float, lc: float, lsc: float) -> dict[str, set[int]]:
    """Posiciones que gatillan cada regla: fuera de límites, 9 al mismo lado y 6 en tendencia."""
    fuera = {i for i, v in enumerate(valores) if v > lsc or v < lic}
    racha, tendencia = set(), set()
    for i in range(len(valores) - 8):
        nueve = valores[i : i + 9]
        if (nueve > lc).all() or (nueve < lc).all():
            racha.update(range(i, i + 9))
    for i in range(len(valores) - 5):
        pasos = np.diff(valores[i : i + 6])
        if (pasos > 0).all() or (pasos < 0).all():
            tendencia.update(range(i, i + 6))
    return {"Fuera de límites": fuera, "9 puntos al mismo lado": racha, "Tendencia de 6 puntos": tendencia}


def registrar_senales(subgrupos: pd.DataFrame, limites: pd.DataFrame) -> pd.DataFrame:
    """Una fila por subgrupo y regla, con línea, semana, turno y SKU para poder rastrear la causa."""
    filas = []
    for linea, formato in PROCESOS:
        lim = limites.loc[(linea, formato)]
        for fase in ("I", "II"):
            datos = (
                subgrupos[(subgrupos["linea"] == linea) & (subgrupos["formato_L"] == formato) & (subgrupos["fase"] == fase)]
                .sort_values("subgrupo")
                .reset_index(drop=True)
            )
            for carta, columna in (("R", "rango"), ("X", "media")):
                senales = buscar_senales(datos[columna].to_numpy(), *(lim[f"{k}_{carta}"] for k in ("LIC", "LC", "LSC")))
                for regla, posiciones in senales.items():
                    for i in sorted(posiciones):
                        f = datos.loc[i]
                        filas.append(
                            {
                                "fase": fase,
                                "proceso": nombre_proceso(linea, formato),
                                "carta": "X̄" if carta == "X" else "R",
                                "regla": regla,
                                "subgrupo": int(f["subgrupo"]),
                                "fecha": f["fecha"],
                                "semana": int(f["semana"]),
                                "turno": f["turno"],
                                "sku": f["sku"],
                                "hora": f["hora"],
                                "valor_mL": float(f[columna]),
                            }
                        )
    return pd.DataFrame(filas)
