"""Figuras del plan: uso de recursos, comparación con la regla simple, jarabe inicial y sensibilidad."""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np

from ..comun import graficos as g
from ..comun.registro import formato_chileno
from .heuristica import NOMBRE


def recursos(p, uso, salida) -> None:
    fig, ejes = plt.subplots(3, 1, figsize=(10, 7.6), sharex=True)
    nombres = {"L1": "Línea L1 (0,5 L)", "L2": "Línea L2 (1,5 y 3,0 L)", "mezcla": "Mezcladora"}
    for eje, (recurso, d) in zip(ejes, uso.groupby("Recurso", sort=False)):
        eje.bar(d["Semana"], d["Horas_produccion"], width=0.55, color="#257de0", edgecolor=g.PAPEL, label="Producción", zorder=2)
        eje.bar(
            d["Semana"],
            d["Horas_preparacion"],
            width=0.55,
            bottom=d["Horas_produccion"],
            color=g.LIMPIEZA_CIP,
            edgecolor=g.PAPEL,
            label="Preparación supuesta",
            zorder=2,
        )
        eje.step(
            d["Semana"], d["Horas_regulares"], where="mid", color=g.TINTA_SUAVE, linewidth=1.4, label="Horas regulares", zorder=3
        )
        eje.step(
            d["Semana"],
            d["Horas_regulares"] + d["Extra_maxima_h"],
            where="mid",
            color=g.ALERTA,
            linewidth=1.4,
            label="Máximo con horas extra",
            zorder=3,
        )
        eje.set_title(nombres[recurso])
        eje.set_ylabel("Horas")
        eje.grid(axis="x", visible=False)
        eje.set_ylim(0, 72)
    ejes[-1].set_xticks(p.semanas)
    ejes[-1].set_xlabel("Semana del plan")
    ejes[0].legend(ncol=4, loc="upper right", bbox_to_anchor=(1, 1.24), fontsize=9)
    topes = uso.assign(tope=uso["Uso_sobre_maxima_pct"] > 99.9).groupby("Recurso")["tope"].sum()
    g.titular(
        fig,
        "Uso de los recursos en las 13 semanas",
        f"L1 llega a su máximo en {topes['L1']} semanas. La parte oscura es el tiempo de preparación que el plan supuso, "
        "sin mirar el orden de producción.",
    )
    g.guardar(fig, salida, "fig_uso_recursos")


def costos(costos, salida) -> None:
    d = costos.drop(index=["Producción", "TOTAL"])[["Plan", NOMBRE]] / 1e6
    fig, eje = plt.subplots(figsize=(9, 4.6))
    y = np.arange(len(d))[::-1]
    for desfase, columna, color in ((0.2, "Plan", "#257de0"), (-0.2, NOMBRE, "#b8b8b8")):
        eje.barh(y + desfase, d[columna], height=0.34, color=color, label=columna, zorder=2)
        for yy, v in zip(y + desfase, d[columna]):
            eje.annotate(formato_chileno(v, 1), (v, yy), xytext=(4, 0), textcoords="offset points", va="center", fontsize=9)
    eje.set_yticks(y, d.index)
    eje.set_xlabel("Millones de CLP en 13 semanas")
    eje.grid(axis="y", visible=False)
    eje.legend(loc="lower right")
    dif = (costos.loc["TOTAL", "Diferencia"]) / 1e6
    g.titular(
        fig,
        "En qué se diferencia el plan de la regla lote por lote",
        f"El plan cuesta ${formato_chileno(dif, 1)} millones menos, casi todo por horas extra y preparaciones. No se muestra la producción,\n"
        "que es prácticamente igual en los dos.",
    )
    g.guardar(fig, salida, "fig_costos_plan_vs_regla")


def jarabe(jarabe, salida) -> None:
    d = jarabe.sort_values("usado_semana_1_L").reset_index(drop=True)
    fig, eje = plt.subplots(figsize=(8.5, 4.2))
    x, y = d["usado_semana_1_L"] / 1000, d["costo_total_clp"] / 1e6
    eje.plot(x, y, color="#257de0", marker="o", markersize=8, markeredgecolor=g.PAPEL, markeredgewidth=1.5)
    for i, f in d.iterrows():
        nota = " (por confirmar)" if "por confirmar" in f["escenario"] else " (sin tope)" if f["escenario"] == "Sin tope" else ""
        ultimo = i == len(d) - 1  # el último va debajo de la línea para no chocar con el anterior
        eje.annotate(
            f"{formato_chileno(1000 * x[i])} L{nota}\n${formato_chileno(y[i], 1)} mill.",
            (x[i], y[i]),
            xytext=(8, -28) if ultimo else (8, 8),
            textcoords="offset points",
            fontsize=9,
        )
    eje.set_xlabel("Jarabe inicial usado en la semana 1 (miles de litros)")
    eje.set_ylabel("Costo del plan (millones de CLP)")
    alto = y.max() - y.min()
    eje.set_ylim(y.min() - 0.32 * alto, y.max() + 0.22 * alto)  # deja sitio a los textos
    eje.set_xlim(-4, 1.25 * x.max())
    g.eje_chileno(eje)
    justo = jarabe.set_index("escenario").loc["Justo para no atrasar la semana 1"]
    g.titular(
        fig,
        "Cuánto vale partir con jarabe preparado",
        "El plan base parte con cero, porque el caso no trae el dato. "
        f"Con {formato_chileno(justo['usado_semana_1_L'])} L ya no se atrasa la semana 1\ny el costo baja "
        f"${formato_chileno(justo['ahorro_vs_sin_jarabe_clp'] / 1e6, 1)} millones.",
    )
    g.guardar(fig, salida, "fig_jarabe_inicial")


def sensibilidad(sensibilidad, salida) -> None:
    d = sensibilidad.iloc[1:].iloc[::-1].reset_index(drop=True)
    fig, eje = plt.subplots(figsize=(9.5, 4.6))
    valores = d["variacion_clp"] / 1e6
    eje.barh(d.index, valores, height=0.5, zorder=2, color=["#257de0" if s else "#b8b8b8" for s in d["signo_seguro"]])
    for y, v in enumerate(valores):
        eje.annotate(
            f"{'+' if v > 0 else ''}{formato_chileno(v, 1)}",
            (v, y),
            xytext=(4 if v >= 0 else -4, 0),
            va="center",
            ha="left" if v >= 0 else "right",
            textcoords="offset points",
            fontsize=9,
        )
    eje.set_yticks(d.index, d["escenario"])
    eje.axvline(0, color=g.TINTA_SUAVE, linewidth=1)
    eje.set_xlabel("Cambio del costo total (millones de CLP en 13 semanas)")
    eje.grid(axis="y", visible=False)
    eje.margins(x=0.12)
    peor = sensibilidad.set_index("escenario")["variacion_clp"]
    menos = next((n for n in peor.index if n.startswith("Mezcla −")), None)
    primero = (
        f"Perder {menos.removeprefix('Mezcla −')} de mezcla cuesta ${formato_chileno(peor[menos] / 1e6, 1)} millones. "
        if menos
        else "Con menos mezcla no existe ningún plan posible. "
    )
    g.titular(
        fig,
        "Qué mueve el costo del plan",
        primero
        + "En gris, cambios más chicos que la brecha del solver:\nno se puede afirmar su signo. Quitar la reserva final parece "
        "barato, pero deja la bodega vacía justo antes del verano.",
    )
    g.guardar(fig, salida, "fig_sensibilidad")
