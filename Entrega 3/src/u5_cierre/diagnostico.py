"""Por qué el plan no vio lo que después encontró el programa: un promedio por producto contra una matriz asimétrica."""

from __future__ import annotations

from itertools import permutations

import pandas as pd

from ..comun.cambios import Cambios


def contraste(requerida: pd.DataFrame) -> pd.DataFrame:
    """Semana 12: lo que supuso el plan, lo que exige el programa y lo que pediría programar por fecha."""
    columnas = ["linea", "supuesta_h", "requerida_h", "brecha_h", "por_fecha_h", "supuesta_clp", "requerida_clp", "por_fecha_clp"]
    t = requerida[columnas]
    planta = {"linea": "Planta", **t.drop(columns="linea").sum().to_dict()}
    return pd.concat([t, pd.DataFrame([planta])], ignore_index=True)


def promedio_contra_matriz(requerida: pd.DataFrame, cantidades: pd.DataFrame, cambios: Cambios) -> pd.DataFrame:
    """Para los productos de la semana 12: qué cobra el promedio y qué cuesta cada forma de ordenarlos."""
    filas = []
    for f in requerida.itertuples():
        skus = sorted(cantidades.loc[cantidades["Linea"] == f.linea, "SKU"])
        ordenes = {o: sum(cambios.horas(a, b) for a, b in zip(o, o[1:])) for o in permutations(skus)}
        mejor, peor = min(ordenes, key=ordenes.get), max(ordenes, key=ordenes.get)
        cip, formato = (sum(cambios.partes(a, b)[k] for a, b in zip(mejor, mejor[1:])) for k in (0, 1))
        motivos = [
            texto
            for sobra, texto in (
                (f.requerida_cip_h - cip, "volver a una familia que ya se había envasado"),
                (f.requerida_formato_h - formato, "cambiar de formato una vez más"),
            )
            if sobra > 1e-6
        ]
        filas.append(
            {
                "linea": f.linea,
                "productos": len(skus),
                "promedio_por_producto_h": f.supuesta_h / len(skus),
                "supuso_el_plan_h": f.supuesta_h,
                "mejor_orden_h": ordenes[mejor],
                "mejor_orden": " → ".join(mejor),
                "exige_el_programa_h": f.requerida_h,
                "peor_orden_una_vez_h": ordenes[peor],
                "peor_orden_una_vez": " → ".join(peor),
                "por_fecha_h": f.por_fecha_h,
                "por_que_exige_mas_que_el_mejor_orden": f"las fechas obligan a {' y a '.join(motivos)}"
                if motivos
                else "no exige más",
            }
        )
    return pd.DataFrame(filas)
