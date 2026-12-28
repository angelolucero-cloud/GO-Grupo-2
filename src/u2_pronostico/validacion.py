"""Validación con origen móvil: se corta la historia, se pronostican 13 semanas y se mide el error.

Ocho cortes, cada 5 semanas. Las ventanas 6, 7 y 8 son EXTERNAS: solo sirven para informar cuánto se
equivoca el procedimiento completo. Ninguna decisión se toma con ellas.
Materia: 3_Pronostico, validación temporal, WAPE, MASE y sesgo.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .censura import ESCENARIOS, serie_de_entrenamiento
from .modelos import MODELOS, Pronosticador

PRIORIDAD_CENSURA = {"Proporcional completo": 0, "Factor limitado a 2": 1, "Sin ajuste": 2}
PRIORIDAD_PICOS = {"Conservar picos": 0, "Sustituir picos": 1}


def cortes_de_ventanas(n_semanas: int, p: dict) -> dict[int, int]:
    """Ventana -> cantidad de semanas de entrenamiento. Se usan los últimos 'ventanas' cortes posibles."""
    posibles = list(range(p["minimo_entrenamiento"], n_semanas - p["horizonte"] + 1, p["paso_entre_ventanas"]))
    if len(posibles) < p["ventanas"]:
        raise ValueError("La historia no alcanza para la cantidad de ventanas pedida.")
    return dict(enumerate(posibles[-p["ventanas"] :], start=1))


def ventanas_previas(ventana: int, cortes: dict[int, int], horizonte: int) -> list[int]:
    """Ventanas cuyas 13 semanas de prueba ya habían terminado cuando empieza esta ventana."""
    return [v for v, corte in cortes.items() if corte + horizonte <= cortes[ventana]]


def validar_modelos(
    demanda: pd.DataFrame, cortes: dict[int, int], p: dict, pron: Pronosticador, skus_con_pico: set[str]
) -> pd.DataFrame:
    """Error de cada modelo por SKU, ventana, escenario de censura y tratamiento de picos.

    Sustituir picos solo se prueba en los SKU que tienen uno, y con la censura proporcional completa.
    """
    regla, bloques = p["regla_pico"], []
    for sku, datos in demanda.groupby("sku"):
        datos = datos.sort_values("semana").reset_index(drop=True)
        opciones = [(e, "Conservar picos") for e in ESCENARIOS]
        if sku in skus_con_pico:
            opciones.append(("Proporcional completo", "Sustituir picos"))
        for ventana, corte in cortes.items():
            prueba = datos.iloc[corte : corte + pron.h]
            escala = np.mean(np.abs(np.diff(serie_de_entrenamiento(datos, corte, "Sin ajuste"))))
            for escenario, picos in opciones:
                y = serie_de_entrenamiento(datos, corte, escenario, regla if picos == "Sustituir picos" else None)
                for modelo in MODELOS:
                    bloques.append(
                        pd.DataFrame(
                            {
                                "sku": sku,
                                "ventana": ventana,
                                "censura": escenario,
                                "picos": picos,
                                "modelo": modelo,
                                "horizonte": np.arange(1, pron.h + 1),
                                "semana": prueba["semana"].to_numpy(),
                                "real": prueba["ventas_cajas"].to_numpy(dtype=float),
                                "pronostico": pron.pronosticar(y, modelo),
                                # Una semana con quiebre no muestra la demanda real: no se usa para medir el error.
                                "observable": (prueba["dias_sin_stock"].eq(0) & prueba["ventas_cajas"].notna()).to_numpy(),
                                "escala_mase": escala,
                            }
                        )
                    )
    return pd.concat(bloques, ignore_index=True)


def medir(registros: pd.DataFrame, claves: list[str]) -> pd.DataFrame:
    """WAPE, MASE y sesgo sobre semanas observables.

    Si en esas semanas no hubo ventas el WAPE no existe (división por cero): queda vacío y decide el MASE.
    """
    d = registros[registros["observable"]].copy()
    d["error"] = d["pronostico"] - d["real"]
    d["abs"] = d["error"].abs()
    d["mase"] = d["abs"] / d["escala_mase"]
    g = d.groupby(claves)
    tabla = g.agg(MASE=("mase", "mean"), sesgo_cajas=("error", "mean"), n=("error", "size")).reset_index()
    ventas = g["real"].sum()
    tabla.insert(len(claves), "WAPE_pct", (100 * g["abs"].sum() / ventas.where(ventas > 0)).to_numpy())
    return tabla


def elegir_politicas(registros: pd.DataFrame, ventanas: list[int]) -> pd.DataFrame:
    """Por SKU, la combinación modelo + censura + picos con menor WAPE en las ventanas indicadas.

    Empates: MASE, luego la censura más completa, luego conservar los datos y por último el nombre.
    """
    m = medir(registros[registros["ventana"].isin(ventanas)], ["sku", "censura", "picos", "modelo"])
    m["p1"], m["p2"] = m["censura"].map(PRIORIDAD_CENSURA), m["picos"].map(PRIORIDAD_PICOS)
    orden = m.sort_values(["sku", "WAPE_pct", "MASE", "p1", "p2", "modelo"])
    return orden.drop_duplicates("sku").drop(columns=["p1", "p2"]).set_index("sku")
