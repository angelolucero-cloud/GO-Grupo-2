"""Las dos pérdidas que pasan al plan: cajas defectuosas (carta p) y producto regalado (sobrellenado).

Ojo con los nombres: la carta p mide TASA DE DEFECTUOSAS. El caso no trae la merma física, así que se
usa esa tasa como aproximación (supuesto: toda caja defectuosa se bota). Las dos quedan en columnas distintas.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def carta_p(atributos: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Carta p con límites variables por línea. Devuelve el detalle por inspección y el resumen."""
    detalle, resumen = [], []
    for linea, datos in atributos.groupby("linea"):
        datos = datos.sort_values(["fecha", "turno"]).reset_index(drop=True)
        n, p = datos["n_inspeccionadas"], datos["n_defectuosas"].sum() / datos["n_inspeccionadas"].sum()
        error = np.sqrt(p * (1 - p) / n)
        datos = datos.assign(
            orden=range(1, len(datos) + 1),
            p=datos["n_defectuosas"] / n,
            LC=p,
            LSC=p + 3 * error,
            LIC=(p - 3 * error).clip(lower=0),
        )
        datos["fuera_de_control"] = (datos["p"] > datos["LSC"]) | (datos["p"] < datos["LIC"])
        detalle.append(datos)
        resumen.append(
            {
                "linea": linea,
                "inspecciones": len(datos),
                "inspeccionadas": int(n.sum()),
                "defectuosas": int(datos["n_defectuosas"].sum()),
                "tasa_defectuosas": p,
                "puntos_fuera_de_control": int(datos["fuera_de_control"].sum()),
            }
        )
    return pd.concat(detalle, ignore_index=True), pd.DataFrame(resumen)


def pareto_causas(atributos: pd.DataFrame) -> pd.DataFrame:
    """Causas ordenadas de mayor a menor, con porcentaje y porcentaje acumulado."""
    total = atributos.groupby("causa_principal")["n_defectuosas"].sum().sort_values(ascending=False)
    total = total[total > 0]
    pct = 100 * total / total.sum()
    return pd.DataFrame(
        {"causa": total.index, "defectuosas": total.to_numpy(), "pct": pct.to_numpy(), "pct_acumulado": pct.cumsum().to_numpy()}
    )


def sobrellenado_por_formato(
    llenado: pd.DataFrame, fase_1: list[int], fase_2: list[int], inicio_desplazamiento_l1: int
) -> pd.DataFrame:
    """mL de más por botella. En L1 se usa el tramo desde que la media se desplazó; en L2, la Fase II."""
    filas = []
    for (linea, formato), datos in llenado.groupby(["linea", "formato_L"]):
        nominal = 1000 * formato
        reciente = (
            datos["semana_registro"] >= inicio_desplazamiento_l1 if linea == "L1" else datos["semana_registro"].isin(fase_2)
        )
        filas.append(
            {
                "linea": linea,
                "formato_L": formato,
                "sobrellenado_fase_1_mL": round(
                    datos.loc[datos["semana_registro"].isin(fase_1), "volumen_mL"].mean() - nominal, 3
                ),
                "sobrellenado_mL_botella": round(datos.loc[reciente, "volumen_mL"].mean() - nominal, 3),
                "semanas_usadas": f"{datos.loc[reciente, 'semana_registro'].min()} a {datos.loc[reciente, 'semana_registro'].max()}",
            }
        )
    return pd.DataFrame(filas)


def costo_sobrellenado(
    demanda: pd.DataFrame, maestro: pd.DataFrame, inventario: pd.DataFrame, tasas: dict, sobre: pd.DataFrame, semanas: int = 52
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Litros y pesos regalados al año, por SKU, y cuánto cambia la cifra con cada supuesto.

    Las ventas del último año se usan como aproximación de la producción. El litro se valora con el
    costo variable de la caja dividido por sus litros, porque el caso no trae el costo del jarabe.
    """
    ultimas = demanda[demanda["semana"] > demanda["semana"].max() - semanas].copy()
    dias = ultimas["dias_sin_stock"].fillna(0)
    ultimas["reconstruida"] = ultimas["ventas_cajas"] * np.where((dias > 0) & (dias < 7), 7 / (7 - dias), 1.0)
    cajas = ultimas.groupby("sku")[["ventas_cajas", "reconstruida"]].sum()

    d = maestro.merge(cajas, left_on="sku", right_index=True).merge(sobre, on="formato_L")
    d["litros_caja"] = d["sobrellenado_mL_botella"] * d["botellas_por_caja"] / 1000
    d["litros_caja_f1"] = d["sobrellenado_fase_1_mL"] * d["botellas_por_caja"] / 1000
    d["clp_litro"] = d["costo_variable_caja_clp"] / d["litros_por_caja"]
    d["merma"] = 1 / (1 - d["linea_envasado"].map(tasas))
    d["inicial"] = d["sku"].map(inventario.set_index("sku")["inventario_inicial_cajas"])
    d["litros_anuales"] = d["ventas_cajas"] * d["litros_caja"]
    d["costo_anual_clp"] = d["litros_anuales"] * d["clp_litro"]

    recentrado = np.where(d["linea_envasado"] == "L1", d["litros_caja_f1"], d["litros_caja"])
    escenarios = {
        "Base (ventas de 52 semanas)": (d["ventas_cajas"], d["litros_caja"]),
        "Con quiebres reconstruidos": (d["reconstruida"], d["litros_caja"]),
        "Con cajas defectuosas (producción bruta)": (d["ventas_cajas"] * d["merma"], d["litros_caja"]),
        "Combinado alto": ((d["reconstruida"] + d["inicial"]) * d["merma"], d["litros_caja"]),
        "Combinado bajo": ((d["ventas_cajas"] - d["inicial"]), d["litros_caja"]),
        "L1 recentrada al nivel de Fase I": (d["ventas_cajas"], recentrado),
    }
    base = d["costo_anual_clp"].sum()
    filas = []
    for nombre, (q, litros) in escenarios.items():
        costo = (q * litros * d["clp_litro"]).sum()
        filas.append(
            {
                "escenario": nombre,
                "litros_anuales": (q * litros).sum(),
                "costo_anual_clp": costo,
                "variacion_pct": 100 * (costo / base - 1),
            }
        )
    columnas = [
        "sku",
        "familia",
        "linea_envasado",
        "formato_L",
        "ventas_cajas",
        "litros_caja",
        "litros_anuales",
        "costo_anual_clp",
    ]
    return d[columnas].sort_values("sku").reset_index(drop=True), pd.DataFrame(filas)
