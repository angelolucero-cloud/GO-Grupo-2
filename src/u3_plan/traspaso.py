"""Congela el programa de la semana focal, lo compara con el ya entregado y revisa que se pueda secuenciar."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..comun.datos import FAMILIAS, LINEAS
from .modelo import Solucion
from .parametros import Parametros


def congelar_programa(p: Parametros, s: Solucion) -> pd.DataFrame:
    """Qué SKU se producen en la semana focal, cuánto, dónde y con cuántas horas de preparación supuestas."""
    t = p.semana_focal
    return pd.DataFrame(
        [
            {
                "SKU": i,
                "Familia": p.familia[i],
                "Linea": p.linea[i],
                "Formato_L": p.formato[i],
                "Produccion_bruta_cajas": s.x[i, t],
                "Rendimiento": p.rendimiento[i],
                "Produccion_vendible_cajas": p.rendimiento[i] * s.x[i, t],
                "Comprometido_cajas": p.compromiso.get(i, 0.0),
                "Tasa_cajas_h": p.tasa[i],
                "Horas_produccion": s.x[i, t] / p.tasa[i],
                "Horas_preparacion_supuestas": p.preparacion_h[i] * round(s.y[i, t]),
                "Costo_preparacion_supuesto_clp": p.preparacion_clp[i] * round(s.y[i, t]),
                "Litros_por_caja": p.litros[i],
                "Inventario_final_cajas": s.I[i, t],
                "Atraso_final_cajas": s.B[i, t],
                "Stock_seguridad_cajas": p.ss[i, t],
            }
            for i in p.skus
        ]
    )


def congelar_mezcla(p: Parametros, s: Solucion) -> pd.DataFrame:
    """Jarabe disponible, usado y preparado en la semana focal, por familia."""
    t = p.semana_focal
    return pd.DataFrame(
        [
            {
                "Familia": f,
                "Disponible_inicio_L": s.J[f, t - 1] + s.V[f, t - 1],
                "Consumo_L": sum(p.litros[i] * s.x[i, t] for i in p.de_familia(f)),
                "Inventario_cierre_L": s.J[f, t],
                "Preparado_semana_anterior_L": s.V[f, t - 1],
                "Preparado_en_la_semana_L": s.V[f, t],
                "Horas_mezclando": s.V[f, t] / p.tasa_mezcla[t],
                "Activa_en_mezcla": round(s.z[f, t]),
            }
            for f in FAMILIAS
        ]
    )


def comparar_con_entregado(programa: pd.DataFrame, carpeta: Path) -> pd.DataFrame:
    """Diferencia, SKU por SKU, contra el paquete de traspaso que se entregó con la Entrega 2."""
    entregado = pd.read_csv(carpeta / "programa_semana_12.csv", encoding="utf-8-sig").set_index("SKU")
    t = programa.set_index("SKU")[["Produccion_bruta_cajas", "Inventario_final_cajas", "Horas_preparacion_supuestas"]]
    t = t.join(
        entregado[["Produccion_bruta_cajas", "Inventario_final_cajas", "Preparacion_supuesta_h"]].rename(
            columns={"Preparacion_supuesta_h": "Horas_preparacion_supuestas"}
        ),
        rsuffix="_entregado",
    )
    for c in ("Produccion_bruta_cajas", "Inventario_final_cajas", "Horas_preparacion_supuestas"):
        t[f"diferencia_{c}"] = (t[c] - t[f"{c}_entregado"]).abs()
    return t.reset_index()


def revisar_factibilidad(p: Parametros, programa: pd.DataFrame, mezcla: pd.DataFrame, limpiezas_mezcla_h: float) -> pd.DataFrame:
    """¿El programa congelado se puede secuenciar? Se responde ANTES de secuenciarlo.

    Para cada recurso compara lo necesario con lo disponible y deja la holgura escrita.
    """
    t, filas = p.semana_focal, []

    def fila(
        revision: str, necesario: float, disponible: float, unidad: str, nota: str = "", regulares: float | None = None
    ) -> None:
        filas.append(
            {
                "revision": revision,
                "necesario": necesario,
                "disponible": disponible,
                "holgura": disponible - necesario,
                "holgura_sin_horas_extra": None if regulares is None else regulares - necesario,
                "unidad": unidad,
                "cumple": necesario <= disponible + 0.01,
                "nota": nota,
            }
        )

    def horas_del_recurso(recurso: str) -> str:
        return f"{p.regular_h[recurso, t]:.0f} h regulares y hasta {p.extra_max_h[recurso, t]:.0f} extra"

    for linea in LINEAS:
        d = programa[programa["Linea"] == linea]
        producir, preparar = d["Horas_produccion"].sum(), d["Horas_preparacion_supuestas"].sum()
        maximo = p.regular_h[linea, t] + p.extra_max_h[linea, t]
        fila(
            f"{linea}: horas de producción más preparación supuesta",
            producir + preparar,
            maximo,
            "h",
            horas_del_recurso(linea),
            p.regular_h[linea, t],
        )
        fila(
            f"{linea}: horas que quedan para limpiar y cambiar formato",
            preparar,
            maximo - producir,
            "h",
            "lo disponible es el máximo que podrán gastar las preparaciones reales",
        )
    for f in mezcla.itertuples():
        fila(
            f"Jarabe {f.Familia} disponible el lunes (mezclado antes)",
            f.Consumo_L,
            f.Disponible_inicio_L,
            "L",
            "la mezcladora no frena a las líneas en la semana 12",
        )
    horas_mezcla = mezcla["Horas_mezclando"].sum()
    fila(
        "Mezcladora: litros de la semana 13 más limpiezas contadas una a una",
        horas_mezcla + limpiezas_mezcla_h,
        p.regular_h["mezcla", t] + p.extra_max_h["mezcla", t],
        "h",
        horas_del_recurso("mezcla"),
        p.regular_h["mezcla", t],
    )
    for d in programa.itertuples():
        fila(f"{d.SKU}: cajas vendibles cubren los pedidos en firme", d.Comprometido_cajas, d.Produccion_vendible_cajas, "cajas")
        fila(f"{d.SKU}: lote mínimo", p.lote_minimo[d.SKU], d.Produccion_bruta_cajas, "cajas brutas")
    return pd.DataFrame(filas)
