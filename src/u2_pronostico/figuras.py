"""Figuras del pronóstico: cómo se eligió el método de reconciliación y el pronóstico por SKU."""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd

from ..comun import graficos as g
from ..comun.registro import formato_chileno
from . import jerarquia as jq


def eleccion(eleccion, metodo, salida) -> None:
    fig, ejes = plt.subplots(1, 2, figsize=(9.5, 3.9), sharey=True)
    for eje, prefijo, titulo in (
        (ejes[0], "INTERNA", "Ventanas internas: con estas se elige"),
        (ejes[1], "EXTERNA", "Ventanas externas: solo se informa"),
    ):
        d = eleccion[eleccion["criterio"].str.startswith(prefijo)].set_index("metodo").loc[list(jq.METODOS)]
        eje.bar(d.index, d["WAPE_pct"], width=0.5, zorder=2, color=["#257de0" if m == metodo else "#b8b8b8" for m in d.index])
        for x, v in enumerate(d["WAPE_pct"]):
            eje.annotate(f"{formato_chileno(v, 1)} %", (x, v), xytext=(0, 4), textcoords="offset points", ha="center")
        eje.set_title(titulo)
        eje.grid(axis="x", visible=False)
        eje.margins(y=0.14)
    ejes[0].set_ylabel("WAPE a nivel SKU (%)")
    externo = eleccion[eleccion["criterio"].str.startswith("EXTERNA")].sort_values("WAPE_pct")["metodo"].iloc[0]
    g.titular(
        fig,
        "Elección del método de reconciliación",
        f"{metodo} se eligió sin mirar las ventanas externas. Al probarlo en ellas, "
        + (
            "sigue siendo el de menor error."
            if externo == metodo
            else f"{externo} tuvo menos error; se informa y no se cambia la elección."
        ),
    )
    g.guardar(fig, salida, "fig_eleccion_reconciliacion")


def pronostico(demanda, pronostico, jer, salida) -> None:
    fig, ejes = plt.subplots(3, 3, figsize=(12, 7.6), sharex=True)
    desde = demanda["fecha_lunes"].max() - pd.Timedelta(weeks=51)
    for eje, sku in zip(ejes.T.flat, jer.skus):
        color = g.COLOR_FAMILIA[jer.familia[sku]]
        h = demanda[(demanda["sku"] == sku) & (demanda["fecha_lunes"] >= desde)]
        f = pronostico[pronostico["nodo"] == sku]
        eje.plot(h["fecha_lunes"], h["ventas_cajas"], color="#9c9c9c", linewidth=1.1)
        eje.fill_between(f["fecha"], f["LI_95"], f["LS_95"], color=color, alpha=0.12, linewidth=0)
        eje.fill_between(f["fecha"], f["LI_80"], f["LS_80"], color=color, alpha=0.22, linewidth=0)
        eje.plot(f["fecha"], f["pronostico"], color=color)
        eje.set_title(sku)
        # Un pico aislado no debe aplastar el resto de la serie: se recorta y se anota.
        tope = 1.15 * max(h["ventas_cajas"].quantile(0.98), f["LS_95"].max())
        pico = h["ventas_cajas"].max()
        eje.set_ylim(0, tope)
        if pico > tope:
            x = h.loc[h["ventas_cajas"].idxmax(), "fecha_lunes"]
            eje.annotate(
                f"{formato_chileno(pico)} ↑",
                (x, tope),
                xytext=(4, -10),
                textcoords="offset points",
                fontsize=8,
                color=g.TINTA_SUAVE,
            )
        g.eje_chileno(eje)
    for eje in ejes[-1]:
        eje.xaxis.set_major_locator(plt.matplotlib.dates.MonthLocator(bymonth=(1, 7)))
        eje.xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%m-%Y"))
    for eje in ejes[:, 0]:
        eje.set_ylabel("Cajas por semana")
    g.titular(
        fig,
        "Pronóstico de 13 semanas por SKU",
        "Gris: ventas del último año. Color: pronóstico, con sus intervalos del 80 % (banda oscura) y del 95 % (banda clara).",
    )
    g.guardar(fig, salida, "fig_pronostico_sku")
