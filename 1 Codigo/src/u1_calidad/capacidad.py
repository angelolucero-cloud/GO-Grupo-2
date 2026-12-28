"""Índices de capacidad Cp, Cpk, Pp y Ppk, y su sensibilidad al período base.

Materia: 2_Calidad_II, capacidad de proceso. Sin estabilidad demostrada, los índices son descriptivos.
"""

from __future__ import annotations

import pandas as pd

from .control import PROCESOS, limites_xr, nombre_proceso


def indices(datos: pd.DataFrame, spec: pd.Series, d2: float) -> dict:
    """Corto plazo con R̄/d2 (Cp, Cpk) y largo plazo con la desviación de todas las botellas (Pp, Ppk)."""
    rangos = datos.groupby("subgrupo")["volumen_mL"].agg(lambda v: v.max() - v.min())
    mu, corto, largo = datos["volumen_mL"].mean(), rangos.mean() / d2, datos["volumen_mL"].std(ddof=1)
    lie, lse = spec["LIE_mL"], spec["LSE_mL"]
    centro = min(lse - mu, mu - lie)
    return {
        "subgrupos": rangos.size,
        "media_mL": mu,
        "sigma_corto": corto,
        "sigma_largo": largo,
        "Cp": (lse - lie) / (6 * corto),
        "Cpk": centro / (3 * corto),
        "Pp": (lse - lie) / (6 * largo),
        "Ppk": centro / (3 * largo),
        "botellas_bajo_limite_legal": int((datos["volumen_mL"] < spec["limite_legal_inferior_mL"]).sum()),
    }


def tabla_capacidad(llenado: pd.DataFrame, especificaciones: pd.DataFrame, periodos: dict, d2: float) -> pd.DataFrame:
    """Índices por proceso y período, global y por turno, siempre con la misma función."""
    spec = especificaciones.set_index("formato_L")
    filas = []
    for periodo, semanas in periodos.items():
        for linea, formato in PROCESOS:
            datos = llenado[
                (llenado["linea"] == linea) & (llenado["formato_L"] == formato) & llenado["semana_registro"].isin(semanas)
            ]
            for nivel, grupo in [("Global", datos), *datos.groupby("turno")]:
                filas.append(
                    {
                        "periodo": periodo,
                        "proceso": nombre_proceso(linea, formato),
                        "nivel": nivel,
                        **indices(grupo, spec.loc[formato], d2),
                    }
                )
    return pd.DataFrame(filas)


def sensibilidad_base(
    subgrupos: pd.DataFrame, especificaciones: pd.DataFrame, bases: dict, semanas_comunes: list[int], c: dict
) -> pd.DataFrame:
    """¿Cambia la conclusión si la Fase I se elige distinta? Todas las bases se evalúan en las mismas semanas."""
    spec, filas = especificaciones.set_index("formato_L"), []
    for nombre, semanas in bases.items():
        limites = limites_xr(subgrupos[subgrupos["semana"].isin(semanas)], c)
        for linea, formato in PROCESOS:
            lim, esp = limites.loc[(linea, formato)], spec.loc[formato]
            ev = subgrupos[
                (subgrupos["linea"] == linea) & (subgrupos["formato_L"] == formato) & subgrupos["semana"].isin(semanas_comunes)
            ]
            sigma = lim["LC_R"] / c["d2"]
            filas.append(
                {
                    "proceso": nombre_proceso(linea, formato),
                    "base": nombre,
                    "subgrupos_base": int(lim["subgrupos"]),
                    "pct_medias_fuera": 100 * ((ev["media"] > lim["LSC_X"]) | (ev["media"] < lim["LIC_X"])).mean(),
                    "pct_rangos_fuera": 100 * (ev["rango"] > lim["LSC_R"]).mean(),
                    "Cpk_base": min(esp["LSE_mL"] - lim["LC_X"], lim["LC_X"] - esp["LIE_mL"]) / (3 * sigma),
                }
            )
    return pd.DataFrame(filas)
