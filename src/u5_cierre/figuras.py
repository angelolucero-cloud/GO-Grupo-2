"""Figuras del cierre. Cada una con una sola idea, sus unidades y la conclusión escrita arriba."""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch

from ..comun import graficos as g
from ..comun.registro import formato_chileno as f

PLAN, PROGRAMA, POR_FECHA = "#b8b8b8", "#257de0", "#f47230"


def _valor(eje, x: float, y: float, texto: str) -> None:
    eje.annotate(texto, (x, y), xytext=(4, 0), textcoords="offset points", va="center", fontsize=9)


def brecha(contraste, salida) -> None:
    """Lo que supuso el plan, lo que exige el programa y lo que pediría programar por fecha."""
    d = contraste.set_index("linea").loc[["L1", "L2"]]
    fig, eje = plt.subplots(figsize=(9, 3.9))
    series = (
        ("supuesta_h", "Supuso el plan", PLAN),
        ("requerida_h", "Exige el programa", PROGRAMA),
        ("por_fecha_h", "Pediría programar por fecha", POR_FECHA),
    )
    for k, (columna, nombre, color) in enumerate(series):
        y = np.arange(2)[::-1] + 0.26 * (1 - k)
        eje.barh(y, d[columna], height=0.23, color=color, label=nombre, zorder=2)
        for yy, v in zip(y, d[columna]):
            _valor(eje, v, yy, f"{f(v, 1)} h")
    eje.set_yticks(np.arange(2)[::-1], ["Línea L1", "Línea L2"])
    eje.set_xlabel("Horas de limpiezas y cambios de formato en la semana 12")
    g.eje_chileno(eje, 0, "x")
    eje.xaxis.set_major_locator(plt.MultipleLocator(5))
    eje.grid(axis="y", visible=False)
    eje.margins(x=0.1)
    fig.legend(ncol=3, loc="lower center", fontsize=9)
    p = contraste.set_index("linea").loc["Planta"]
    g.titular(
        fig,
        "El plan reservó un promedio; la semana 12 pide otra cosa",
        f"Ordenando por familias sobran {f(p['brecha_h'], 1)} h de las {f(p['supuesta_h'], 1)} reservadas. "
        f"Ordenando por fecha faltan {f(p['por_fecha_h'] - p['supuesta_h'], 1)} h.",
        abajo=0.3,
    )
    g.guardar(fig, salida, "fig_brecha_semana_12")


def limpiezas(tabla, salida) -> None:
    """Horas reservadas contra necesarias, máquina por máquina, en las 13 semanas."""
    fig, ejes = plt.subplots(3, 1, figsize=(10, 7.2), sharex=True)
    nombres = {"L1": "Línea L1", "L2": "Línea L2", "mezcla": "Mezcladora"}
    for eje, (maquina, d) in zip(ejes, tabla.groupby("maquina", sort=False)):
        eje.bar(d["semana"] - 0.19, d["horas_reservadas_entrega_2"], width=0.34, color=PLAN, zorder=2)
        eje.bar(
            d["semana"] + 0.19,
            d["horas_necesarias"],
            width=0.34,
            zorder=2,
            color=[PROGRAMA if ok else g.ALERTA for ok in d["reserva_alcanza"]],
        )
        for s in d[~d["reserva_alcanza"]].itertuples():
            eje.annotate(
                f"faltan {f(-s.horas_de_sobra, 1)} h",
                (s.semana + 0.19, s.horas_necesarias),
                xytext=(0, 4),
                ha="center",
                textcoords="offset points",
                fontsize=9,
            )
        eje.set_title(
            f"{nombres[maquina]}: {f(d['horas_reservadas_entrega_2'].sum(), 1)} h reservadas, {f(d['horas_necesarias'].sum(), 1)} h necesarias"
        )
        eje.set_ylabel("Horas")
        eje.grid(axis="x", visible=False)
        eje.margins(y=0.2)
    ejes[-1].set_xticks(sorted(tabla["semana"].unique()))
    ejes[-1].set_xlabel("Semana del plan")
    colores = [
        Patch(color=PLAN, label="Reservó el plan"),
        Patch(color=PROGRAMA, label="Se necesita"),
        Patch(color=g.ALERTA, label="Se necesita y no alcanzaba"),
    ]
    fig.legend(handles=colores, ncol=3, loc="lower center", fontsize=9)
    total, real = tabla["horas_reservadas_entrega_2"].sum(), tabla["horas_necesarias"].sum()
    cortas = "; ".join(
        f"{s.maquina.replace('mezcla', 'la mezcladora')} (semana {s.semana})"
        for s in tabla[~tabla["reserva_alcanza"]].itertuples()
    )
    g.titular(
        fig,
        "Limpiezas del plan entregado, contadas una a una",
        f"En total sobraban {f(total - real)} de {f(total)} h."
        + (
            f" Pero el promedio también falla al revés: quedó corto en {cortas},\ndonde cae la limpieza que deja lista la semana siguiente."
            if cortas
            else ""
        ),
        abajo=0.3,
    )
    g.guardar(fig, salida, "fig_limpiezas_13_semanas")


def desconexion(costos, diferencias, salida) -> None:
    """Costo que el plan puede mover, con todos los planes medidos con la misma vara."""
    d = costos.iloc[::-1].reset_index(drop=True)
    fig, eje = plt.subplots(figsize=(10.5, 4.2))
    color = {
        "Entrega 2, como se informó": PLAN,
        "Entrega 2, con sus limpiezas reales": PLAN,
        "Mismo modelo con promedios corregidos": "#84b9f3",
        "Plan corregido": PROGRAMA,
    }
    valores = d["costo_que_el_plan_puede_mover_clp"] / 1e6
    eje.barh(d.index, valores, height=0.55, color=[color.get(n, POR_FECHA) for n in d["plan"]], zorder=2)
    for y, (v, total) in enumerate(zip(valores, d["costo_total_clp"] / 1e6)):
        _valor(eje, v, y, f"{f(v, 1)}  (total {f(total, 1)})")
    eje.set_yticks(d.index, [_partir(n, 38) for n in d["plan"]])
    eje.set_xlabel(
        f"Millones de CLP en 13 semanas, sin los {f(d['Producción (CLP)'].iloc[0] / 1e6, 1)} de producción, que son iguales en todos"
    )
    eje.grid(axis="y", visible=False)
    eje.margins(x=0.2)
    x = diferencias.set_index("concepto")["valor_clp"] / 1e6
    g.titular(
        fig,
        "Cuánto costaba que el plan y el programa no conversaran",
        f"El plan presupuestaba ${f(x['Costo presupuestado de más'], 1)} millones que no hacían falta, y replanificar ahorra otros ${f(x['Ahorro por volver a planificar'], 1)}. "
        f"Programar siempre por fecha\ncostaría ${f(x['Programar por fecha en vez de por campañas'], 1)} millones más que el plan corregido.",
    )
    g.guardar(fig, salida, "fig_costo_desconexion")


def dos_numeros(planes, salida) -> None:
    """Segunda queja: error de cada número y costo de planificar un ciclo con él."""
    d = planes.iloc[::-1].reset_index(drop=True)
    fig, (izquierda, derecha) = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    color = [PROGRAMA if n == "Pronóstico reconciliado" else PLAN for n in d["numero"]]
    izquierda.barh(d.index, d["error_por_sku_pct"], height=0.5, color=color, zorder=2)
    menor, mayor = d["costo_minimo_clp"] / 1e6, d["costo_maximo_clp"] / 1e6
    derecha.barh(d.index, menor, height=0.5, color=color, zorder=2)
    derecha.barh(d.index, mayor - menor, left=menor, height=0.5, color="#dcdcdc", zorder=2)
    for y, (error, a, b) in enumerate(zip(d["error_por_sku_pct"], menor, mayor)):
        _valor(izquierda, error, y, f"{f(error, 1)} %")
        _valor(derecha, b, y, f"{f(a, 1)} a {f(b, 1)}" if b > 0 else "0")
    izquierda.set_title("Error por producto")
    izquierda.set_xlabel("WAPE (%)")
    derecha.set_title(f"Costo de planificar {int(d['semanas_planificadas_asi'].max())} semanas con ese número")
    derecha.set_xlabel("Millones de CLP")
    for eje in (izquierda, derecha):
        eje.grid(axis="y", visible=False)
        eje.margins(x=0.3)
    izquierda.set_yticks(d.index, d["numero"])
    g.titular(
        fig,
        "Un solo número: cuánto cuesta no creerle al pronóstico",
        f"Un mes planificado con el número propio cuesta entre ${f(menor.iloc[:-1].min(), 1)} y ${f(mayor.max(), 1)} millones, aunque "
        f"después se corrija.\nEn gris claro, lo que cambia entre {int(d['planes_probados'].max())} planes igual de buenos para quien usa ese número.",
    )
    g.guardar(fig, salida, "fig_dos_planes")


def acciones(tabla, salida) -> None:
    """Acciones ordenadas por impacto."""
    d = tabla.iloc[::-1].reset_index(drop=True)
    fig, eje = plt.subplots(figsize=(11.5, 4.6))
    valores = d["impacto_13_semanas_clp"] / 1e6
    eje.barh(d.index, valores, height=0.55, color=PROGRAMA, zorder=2)
    for y, (v, nota) in enumerate(zip(valores, d["que_mide"])):
        _valor(eje, v, y, f"{f(v, 1)}  {nota}")
    eje.set_yticks(d.index, [_partir(f"{p}. {a}") for p, a in zip(d["prioridad"], d["accion"])])
    eje.set_xlabel("Millones de CLP en 13 semanas")
    eje.grid(axis="y", visible=False)
    eje.margins(x=0.5)
    g.titular(
        fig,
        "Qué hacer primero",
        "Los impactos no se suman: varios miden lo que se evita, no un ahorro sobre la situación actual.",
    )
    g.guardar(fig, salida, "fig_recomendaciones")


def _partir(texto: str, ancho: int = 52) -> str:
    """Corta un texto largo en dos o más líneas para el eje."""
    lineas, actual = [], ""
    for palabra in texto.split():
        if len(actual) + len(palabra) > ancho:
            lineas.append(actual)
            actual = palabra
        else:
            actual = f"{actual} {palabra}".strip()
    return "\n".join([*lineas, actual])
