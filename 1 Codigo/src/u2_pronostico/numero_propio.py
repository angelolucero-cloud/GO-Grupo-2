"""El segundo número: con qué planificaría alguien que no le cree al pronóstico.

La gerencia dice que Planificación usa "su propio número", pero el caso no dice cuál. Se prueban los dos más comunes
en una planilla, hechos con las ventas tal como vienen, sin corregir quiebres de stock. Aquí se mide cuánto se
equivocan; en la etapa 5, cuánto cuesta planificar con ellos.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import validacion as val


def numeros_propios(ventas: pd.DataFrame, corte: int, h: int, m: int, semanas_promedio: int) -> dict[str, pd.DataFrame]:
    """Pronóstico por SKU con cada número, usando solo las primeras 'corte' semanas. ventas: semanas × SKU."""
    pasado = ventas.iloc[:corte]
    promedio = pasado.tail(semanas_promedio).mean()
    hace_un_ano = pasado.iloc[corte - m : corte - m + h].reset_index(drop=True)
    return {
        f"Promedio de las últimas {semanas_promedio} semanas": pd.DataFrame([promedio] * h).reset_index(drop=True),
        "Mismas semanas del año anterior": hace_un_ano.fillna(hace_un_ano.mean()),
    }


def a_tabla(numeros: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Una fila por número, SKU y semana: el formato que lee la etapa 5."""
    largas = []
    for nombre, t in numeros.items():
        larga = t.assign(Horizonte=range(1, len(t) + 1)).melt("Horizonte", var_name="SKU", value_name="cajas")
        largas.append(larga.assign(numero=nombre))
    return pd.concat(largas, ignore_index=True)


def comparar(
    ventas: pd.DataFrame, elegido: pd.DataFrame, cortes: dict[int, int], h: int, m: int, semanas_promedio: int
) -> pd.DataFrame:
    """Error por SKU del pronóstico elegido y de los dos números propios, en las mismas ventanas y semanas.

    elegido: registros del método elegido (ventana, nodo, horizonte, real, pronostico, observable, escala_mase).
    """
    bloques = [elegido.assign(numero="Pronóstico reconciliado")]
    for v in sorted(elegido["ventana"].unique()):
        d = elegido[elegido["ventana"] == v]
        for nombre, tabla in numeros_propios(ventas, cortes[v], h, m, semanas_promedio).items():
            valores = [tabla.loc[f.horizonte - 1, f.nodo] for f in d.itertuples()]
            bloques.append(d.assign(numero=nombre, pronostico=np.array(valores, dtype=float)))
    todos = pd.concat(bloques, ignore_index=True)
    t = val.medir(todos, ["numero"]).assign(ventanas=", ".join(map(str, sorted(elegido["ventana"].unique()))))
    return t.sort_values("WAPE_pct").reset_index(drop=True)
