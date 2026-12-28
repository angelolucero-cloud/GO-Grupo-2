"""Reconciliación: que los pronósticos de SKU, familia y planta sumen lo mismo.

Tres métodos (3_Pronostico, jerarquías):
  Bottom-Up   se pronostica cada SKU y se suma hacia arriba.
  Top-Down    se pronostica la planta y se reparte por participación histórica.
  Middle-Out  se pronostica cada familia, se reparte hacia los SKU y se suma hacia la planta.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .censura import serie_de_entrenamiento
from .modelos import Pronosticador

METODOS = ("Bottom-Up", "Top-Down", "Middle-Out")


class Jerarquia:
    """Nodos de la planta: 1 total, 3 familias y 9 SKU, con su matriz de suma S."""

    def __init__(self, maestro: pd.DataFrame):
        self.familia = maestro.set_index("sku")["familia"].to_dict()
        self.skus = sorted(self.familia)
        self.familias = sorted(set(self.familia.values()))
        self.nodos = ["Planta"] + [f"Familia_{f}" for f in self.familias] + self.skus
        filas = [[1] * len(self.skus)]
        filas += [[int(self.familia[s] == f) for s in self.skus] for f in self.familias]
        filas += np.eye(len(self.skus), dtype=int).tolist()
        self.S = pd.DataFrame(filas, index=self.nodos, columns=self.skus)

    def de_familia(self, familia: str) -> list[str]:
        return [s for s in self.skus if self.familia[s] == familia]

    def nivel(self, nodo: str) -> str:
        return "Planta" if nodo == "Planta" else "Familia" if nodo.startswith("Familia_") else "SKU"

    def sumar(self, por_sku: pd.DataFrame) -> pd.DataFrame:
        """De 9 columnas (SKU) a 13 columnas (todos los nodos). Al sumar siempre, la coherencia es automática."""
        return por_sku[self.skus].dot(self.S.T)


def preparar_entrenamiento(
    demanda: pd.DataFrame, jer: Jerarquia, politicas: pd.DataFrame, corte: int, regla: dict
) -> pd.DataFrame:
    """Series de los 9 SKU con sus primeras 'corte' semanas, cada una con la censura y picos de su política."""
    series = {}
    for sku in jer.skus:
        pol = politicas.loc[sku]
        series[sku] = serie_de_entrenamiento(
            demanda[demanda["sku"] == sku], corte, pol["censura"], regla if pol["picos"] == "Sustituir picos" else None
        )
    return pd.DataFrame(series)


def pronosticar(
    metodo: str, train: pd.DataFrame, jer: Jerarquia, politicas: pd.DataFrame, pron: Pronosticador, semanas_participacion: int
) -> pd.DataFrame:
    """Pronóstico de los 13 nodos para las próximas 13 semanas con el método pedido."""
    totales = train.tail(semanas_participacion).sum(axis=0)
    por_sku = {}
    if metodo == "Bottom-Up":
        por_sku = {s: pron.pronosticar(train[s].to_numpy(), politicas.loc[s, "modelo"]) for s in jer.skus}
    elif metodo == "Top-Down":
        planta = pron.pronosticar(train.sum(axis=1).to_numpy(), "HW aditivo")
        por_sku = {s: planta * (totales[s] / totales.sum()) for s in jer.skus}
    elif metodo == "Middle-Out":
        for familia in jer.familias:
            miembros = jer.de_familia(familia)
            de_familia = pron.pronosticar(train[miembros].sum(axis=1).to_numpy(), "HW aditivo")
            por_sku.update({s: de_familia * (totales[s] / totales[miembros].sum()) for s in miembros})
    else:
        raise ValueError(f"Método de reconciliación desconocido: {metodo}")
    return jer.sumar(pd.DataFrame(por_sku))


def evaluar_ventana(
    demanda: pd.DataFrame, jer: Jerarquia, politicas: pd.DataFrame, ventana: int, corte: int, p: dict, pron: Pronosticador
) -> pd.DataFrame:
    """Compara los tres métodos en una ventana, en los 13 nodos y con las mismas semanas observables."""
    train = preparar_entrenamiento(demanda, jer, politicas, corte, p["regla_pico"])
    sin_ajuste = pd.DataFrame({s: serie_de_entrenamiento(demanda[demanda["sku"] == s], corte, "Sin ajuste") for s in jer.skus})
    escalas = jer.sumar(sin_ajuste).diff().abs().mean()
    ventas = demanda.pivot(index="semana", columns="sku", values="ventas_cajas")[jer.skus]
    dias = demanda.pivot(index="semana", columns="sku", values="dias_sin_stock")[jer.skus]
    prueba = ventas.iloc[corte : corte + pron.h]
    observable = (dias.eq(0) & ventas.notna()).iloc[corte : corte + pron.h]

    bloques = []
    for metodo in METODOS:
        pred = pronosticar(metodo, train, jer, politicas, pron, p["semanas_participacion"])
        for nodo in jer.nodos:
            miembros = jer.S.columns[jer.S.loc[nodo].eq(1)]
            bloques.append(
                pd.DataFrame(
                    {
                        "ventana": ventana,
                        "metodo": metodo,
                        "nivel": jer.nivel(nodo),
                        "nodo": nodo,
                        "horizonte": np.arange(1, pron.h + 1),
                        "semana": prueba.index.to_numpy(),
                        "real": prueba[miembros].sum(axis=1, min_count=len(miembros)).to_numpy(),
                        "pronostico": pred[nodo].to_numpy(),
                        # Un nodo es observable solo si todos sus SKU tuvieron stock y venta registrada.
                        "observable": observable[miembros].all(axis=1).to_numpy(),
                        "escala_mase": float(escalas[nodo]),
                    }
                )
            )
    return pd.concat(bloques, ignore_index=True)
