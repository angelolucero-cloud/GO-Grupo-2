"""Ejecuta la etapa 1 completa y deja en resultados/1_calidad lo que necesita el plan.

Entrada: datos/calidad_*.csv, especificaciones, demanda y maestro.
Salida para las etapas siguientes: parametros_calidad.csv (merma por línea y sobrellenado por formato).
"""

from __future__ import annotations

import numpy as np

from ..comun.registro import carpeta_limpia
from . import capacidad, cifras, control, figuras, perdidas

CARPETA = "1_calidad"


def ejecutar(cfg: dict, rutas, datos, registro) -> None:
    c = cfg["calidad"]
    salida = carpeta_limpia(rutas.resultados / CARPETA)
    fase_1, fase_2 = c["semanas_fase_1"], c["semanas_fase_2"]

    # 1. Cartas X̄–R: los límites salen solo de la Fase I y no se recalculan con la Fase II.
    subgrupos = control.resumir_subgrupos(datos.llenado, fase_1, fase_2)
    limites = control.limites_xr(subgrupos[subgrupos["fase"] == "I"], c["constantes_xr"])
    senales = control.registrar_senales(subgrupos, limites)
    registro.tabla(limites.reset_index(), salida, "limites_xr")
    registro.tabla(senales, salida, "senales_nelson")
    con_senal = subgrupos["subgrupo"].isin(senales["subgrupo"])
    registro.tabla(
        subgrupos.assign(con_senal=con_senal)
        .groupby("fase")
        .agg(subgrupos=("subgrupo", "size"), con_senal=("con_senal", "sum"))
        .reset_index(),
        salida,
        "resumen_subgrupos",
    )

    # 2. Capacidad por período y sensibilidad al período base.
    periodos = {"Fase I": fase_1, "Fase II": fase_2, "Completo": fase_1 + fase_2}
    tabla_cap = capacidad.tabla_capacidad(datos.llenado, datos.especificaciones, periodos, c["constantes_xr"]["d2"])
    registro.tabla(tabla_cap, salida, "capacidad")
    registro.tabla(
        capacidad.sensibilidad_base(
            subgrupos, datos.especificaciones, c["bases_alternativas"], c["semanas_comparacion_bases"], c["constantes_xr"]
        ),
        salida,
        "sensibilidad_periodo_base",
    )

    # 3. Defectuosas (carta p y Pareto) y sobrellenado con su costo.
    detalle_p, resumen_p = perdidas.carta_p(datos.atributos)
    registro.tabla(resumen_p, salida, "carta_p_resumen")
    registro.tabla(detalle_p, salida, "carta_p_detalle")
    pareto = perdidas.pareto_causas(datos.atributos)
    registro.tabla(pareto, salida, "pareto_defectos")
    sobre = perdidas.sobrellenado_por_formato(datos.llenado, fase_1, fase_2, c["inicio_desplazamiento_L1"])
    tasas = resumen_p.set_index("linea")["tasa_defectuosas"].to_dict()
    por_sku, escenarios = perdidas.costo_sobrellenado(datos.demanda, datos.maestro, datos.inventario, tasas, sobre)
    registro.tabla(por_sku, salida, "sobrellenado_por_sku")
    registro.tabla(escenarios, salida, "sobrellenado_escenarios")

    # 4. Parámetros que pasan al plan. Tasa de defectuosas y merma van en columnas separadas.
    botellas = datos.maestro.drop_duplicates("formato_L").set_index("formato_L")["botellas_por_caja"]
    p = sobre.rename(columns={"linea": "linea_envasado"})[["linea_envasado", "formato_L", "sobrellenado_mL_botella"]].copy()
    p["tasa_defectuosas_p"] = p["linea_envasado"].map(tasas)
    # Defectuosa no es lo mismo que perdida: la merma ρ es solo la parte que se bota. Supuesto: toda.
    p["rho_merma"] = c["fraccion_defectuosas_que_se_bota"] * p["tasa_defectuosas_p"]
    p["factor_produccion_bruta"] = 1 / (1 - p["rho_merma"])
    p["sobrellenado_L_caja"] = p["sobrellenado_mL_botella"] * p["formato_L"].map(botellas) / 1000
    registro.tabla(p, salida, "parametros_calidad")

    _controles(registro, subgrupos, senales, tabla_cap, por_sku, escenarios, p)
    cifras.anotar(registro.citar(salida))
    figuras.xr(subgrupos, limites, salida)
    figuras.p(detalle_p, salida)
    figuras.pareto(pareto, salida)
    figuras.sobrellenado(por_sku, escenarios, salida)


def _controles(registro, subgrupos, senales, tabla_cap, por_sku, escenarios, parametros) -> None:
    registro.controlar(
        "todo subgrupo quedó en Fase I o Fase II",
        subgrupos["fase"].isin(["I", "II"]).all(),
        f"{(subgrupos['fase'] == 'I').sum()} + {(subgrupos['fase'] == 'II').sum()}",
    )
    registro.controlar(
        "cada señal tiene línea, semana, turno y SKU",
        senales.notna().all().all(),
        f"{senales['subgrupo'].nunique()} subgrupos con señal",
    )
    registro.controlar(
        "Cpk ≤ Cp y Ppk ≤ Pp en todos los casos",
        ((tabla_cap["Cpk"] <= tabla_cap["Cp"]) & (tabla_cap["Ppk"] <= tabla_cap["Pp"])).all(),
    )
    registro.controlar(
        "el costo del sobrellenado por SKU suma el total del escenario base",
        np.isclose(por_sku["costo_anual_clp"].sum(), escenarios.loc[0, "costo_anual_clp"]),
    )
    registro.controlar(
        "merma y sobrellenado con valores posibles",
        parametros["rho_merma"].between(0, 0.2).all() and parametros["sobrellenado_mL_botella"].between(0, 25).all(),
    )
