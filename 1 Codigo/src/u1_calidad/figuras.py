"""Figuras de calidad: cartas X̄–R, carta p, Pareto de defectos y costo del sobrellenado."""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np

from ..comun import graficos as g
from ..comun.registro import formato_chileno
from . import control


def xr(subgrupos, limites, salida) -> None:
    fig, ejes = plt.subplots(3, 2, figsize=(12, 8.6), sharex="row")
    for fila, (linea, formato) in enumerate(control.PROCESOS):
        d = subgrupos[(subgrupos["linea"] == linea) & (subgrupos["formato_L"] == formato)].sort_values("subgrupo")
        lim, orden, corte = limites.loc[(linea, formato)], np.arange(1, len(d) + 1), (d["fase"] == "I").sum() + 0.5
        for eje, columna, carta, nombre in (
            (ejes[fila, 0], "media", "X", "medias (X-barra)"),
            (ejes[fila, 1], "rango", "R", "rangos (R)"),
        ):
            valores = d[columna].to_numpy()
            fuera = (valores > lim[f"LSC_{carta}"]) | (valores < lim[f"LIC_{carta}"])
            eje.plot(orden, valores, color="#84b9f3", linewidth=0.9, zorder=2)
            eje.scatter(orden[fuera], valores[fuera], s=16, color=g.ALERTA, zorder=3)
            for clave in ("LIC", "LC", "LSC"):
                eje.axhline(
                    lim[f"{clave}_{carta}"],
                    color=g.TINTA_SUAVE,
                    linewidth=1.2 if clave == "LC" else 1.0,
                    linestyle="-" if clave == "LC" else (0, (6, 4)),
                    zorder=1,
                )
                eje.annotate(
                    clave,
                    (1, lim[f"{clave}_{carta}"]),
                    xycoords=("axes fraction", "data"),
                    xytext=(3, 0),
                    textcoords="offset points",
                    va="center",
                    fontsize=8,
                    color=g.TINTA_SUAVE,
                )
            eje.axvspan(0.5, corte, color=g.GRILLA, alpha=0.6, linewidth=0, zorder=0)
            eje.margins(x=0.01, y=0.08)
            eje.set_xlim(0.5, len(d) + 0.5)
            bajo, alto = min(valores.min(), lim[f"LIC_{carta}"]), max(valores.max(), lim[f"LSC_{carta}"])
            eje.set_ylim(bajo - 0.06 * (alto - bajo), alto + 0.06 * (alto - bajo))
            eje.set_title(f"{linea}, {str(formato).replace('.', ',')} L: carta de {nombre}")
            eje.set_ylabel("mL")
            g.eje_chileno(eje, 0)
    for eje in ejes[-1]:
        eje.set_xlabel("Subgrupo de 5 botellas, en orden de tiempo")
    g.titular(
        fig,
        "Cartas de control del llenado",
        "En rojo, puntos fuera de los límites: la media de L1 se corrió hacia "
        "arriba y no volvió.\nFranja gris: Fase I (semanas 1 y 2), de donde salen los límites.",
        derecha=0.985,
    )
    g.guardar(fig, salida, "fig_cartas_xr")


def p(detalle, salida) -> None:
    fig, ejes = plt.subplots(1, 2, figsize=(12, 4.3), sharey=True)
    for eje, (linea, d) in zip(ejes, detalle.groupby("linea")):
        fuera = d["fuera_de_control"]
        eje.plot(d["orden"], 100 * d["p"], color="#84b9f3", linewidth=1.0, zorder=2)
        eje.scatter(d.loc[fuera, "orden"], 100 * d.loc[fuera, "p"], s=22, color=g.ALERTA, zorder=3)
        eje.step(d["orden"], 100 * d["LSC"], where="mid", color=g.TINTA_SUAVE, linewidth=0.9)
        eje.axhline(100 * d["LC"].iloc[0], color=g.TINTA_SUAVE, linewidth=1.2)
        eje.set_title(f"{linea}: {formato_chileno(100 * d['LC'].iloc[0], 2)} % en promedio, {fuera.sum()} puntos fuera")
        eje.set_xlabel("Inspección, en orden de tiempo")
        g.eje_chileno(eje, 0)
    ejes[0].set_ylabel("Cajas defectuosas (%)")
    g.titular(
        fig,
        "Carta p por línea",
        "La línea quebrada es el límite superior (cambia con el tamaño de cada muestra). "
        "L1 está en control; en L2 las señales se concentran en la semana 8.",
    )
    g.guardar(fig, salida, "fig_carta_p")


def pareto(pareto, salida) -> None:
    fig, eje = plt.subplots(figsize=(8, 4.2))
    causas = pareto["causa"].replace({"Cuerpo extranio": "Cuerpo extraño"})
    eje.bar(causas, pareto["pct"], width=0.5, color="#257de0", zorder=2)
    eje.plot(
        causas,
        pareto["pct_acumulado"],
        color=g.TINTA,
        marker="o",
        markersize=7,
        markeredgecolor=g.PAPEL,
        markeredgewidth=1.5,
        zorder=3,
        clip_on=False,
    )
    for x, (pct, acumulado) in enumerate(zip(pareto["pct"], pareto["pct_acumulado"])):
        cabe = pct > 15  # en las barras altas el valor va adentro, para no chocar con la línea
        eje.annotate(
            f"{formato_chileno(pct, 1)} %",
            (x, pct),
            xytext=(0, -14 if cabe else 4),
            ha="center",
            textcoords="offset points",
            color=g.PAPEL if cabe else g.TINTA,
        )
        if x:
            eje.annotate(
                f"{formato_chileno(acumulado, 1)} %",
                (x, acumulado),
                xytext=(0, 8),
                textcoords="offset points",
                ha="center",
                color=g.TINTA_SUAVE,
            )
    eje.set_ylim(0, 112)
    eje.set_ylabel("% de las defectuosas")
    eje.grid(axis="x", visible=False)
    g.titular(
        fig,
        "Pareto de causas de defecto",
        "Barras: cada causa. Línea: acumulado. Etiqueta y sello/tapa explican más de la mitad.",
    )
    g.guardar(fig, salida, "fig_pareto_defectos")


def sobrellenado(por_sku, escenarios, salida) -> None:
    d = por_sku.sort_values("costo_anual_clp")
    fig, eje = plt.subplots(figsize=(8, 4.4))
    barras = eje.barh(
        d["sku"], d["costo_anual_clp"] / 1e6, height=0.55, color=[g.COLOR_FAMILIA[f] for f in d["familia"]], zorder=2
    )
    for barra, valor in zip(barras, d["costo_anual_clp"] / 1e6):
        eje.annotate(
            formato_chileno(valor, 1),
            (valor, barra.get_y() + barra.get_height() / 2),
            xytext=(4, 0),
            textcoords="offset points",
            va="center",
        )
    eje.set_xlabel("Millones de CLP al año")
    eje.grid(axis="y", visible=False)
    eje.legend(
        handles=[plt.Rectangle((0, 0), 1, 1, color=g.COLOR_FAMILIA[f], label=g.NOMBRE_FAMILIA[f]) for f in g.COLOR_FAMILIA],
        loc="lower right",
    )
    total, l1 = escenarios.loc[0, "costo_anual_clp"] / 1e6, d[d["linea_envasado"] == "L1"]["costo_anual_clp"].sum() / 1e6
    g.titular(
        fig,
        "Lo que cuesta llenar de más",
        f"${formato_chileno(total, 1)} millones al año; "
        f"${formato_chileno(l1, 1)} millones son del formato de 0,5 L, que se envasa en L1.",
    )
    g.guardar(fig, salida, "fig_sobrellenado")
