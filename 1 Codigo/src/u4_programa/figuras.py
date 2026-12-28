"""Figura de reglas contra método exacto. La carta Gantt está en gantt.py."""

from __future__ import annotations

import matplotlib.pyplot as plt

from ..comun import graficos as g
from ..comun.registro import formato_chileno


def metodos(comparacion, salida) -> None:
    d = comparacion[comparacion["linea"] == "Planta"].set_index("metodo").iloc[::-1]
    fig, ejes = plt.subplots(1, 3, figsize=(12.5, 3.7), sharey=True)
    paneles = (
        ("preparacion_h", "Limpiezas y cambios (h)", 1),
        ("horas_sin_terminar", "Producción que no alcanza a hacerse (h)", 1),
        ("atraso_ponderado", "Atraso ponderado ∑w·T (h)", 1),
    )
    for eje, (columna, titulo, dec) in zip(ejes, paneles):
        eje.barh(d.index, d[columna], height=0.5, color=["#257de0" if m == "Exacto" else "#b8b8b8" for m in d.index], zorder=2)
        for y, v in enumerate(d[columna]):
            eje.annotate(formato_chileno(v, dec), (v, y), xytext=(4, 0), textcoords="offset points", va="center", fontsize=9)
        eje.set_title(titulo, fontsize=10)
        eje.grid(axis="y", visible=False)
        eje.set_xlim(0, max(d[columna].max() * 1.18, 1))
    edd, ex = d.loc["EDD"], d.loc["Exacto"]
    g.titular(
        fig,
        "Reglas de despacho contra el método exacto",
        f"Programar solo por fecha (EDD) gasta {formato_chileno(edd['preparacion_h'], 1)} h en limpiezas y deja "
        f"{formato_chileno(edd['horas_sin_terminar'], 1)} h de producción sin hacer. El método exacto termina todo, a tiempo, con {formato_chileno(ex['preparacion_h'], 1)} h.",
    )
    g.guardar(fig, salida, "fig_comparacion_metodos")
