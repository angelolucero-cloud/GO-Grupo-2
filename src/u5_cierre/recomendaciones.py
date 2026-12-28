"""Respuesta a las tres quejas de la gerencia y acciones ordenadas por impacto, con el supuesto que sostiene a cada una.

Aquí no se inventa ningún número: cada texto se arma con cifras leídas de resultados/. La recomendación ejecutiva del
informe se escribe a partir de estas dos tablas.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..comun.registro import formato_chileno as f, leer_tabla

SEMANAS_DEL_ANO = 52


def millones(clp: float) -> str:
    return f"${f(clp / 1e6, 1)} millones"


def reunir(resultados: Path, semanas_del_plan: int) -> dict:
    """Junta las cifras que se usan aquí, leyéndolas de los archivos que las otras etapas ya guardaron."""

    def leer(tabla: str, indice=None) -> pd.DataFrame:
        t = leer_tabla(resultados / f"{tabla}.csv")
        return t.set_index(indice) if indice else t

    llenado = leer("1_calidad/sobrellenado_escenarios", "escenario")
    base, recentrada = llenado.loc["Base (ventas de 52 semanas)"], llenado.loc["L1 recentrada al nivel de Fase I"]
    fase_2, defectos = leer("1_calidad/resumen_subgrupos", "fase").loc["II"], leer("5_cierre/costo_de_las_defectuosas")
    planes = leer("5_cierre/dos_planes", "numero")
    propios, contraste = planes.drop(index="Pronóstico reconciliado"), leer("5_cierre/brecha_semana_12", "linea").loc["Planta"]
    diferencias, reglas = leer("5_cierre/diferencias", "concepto"), leer("4_programa/comparacion_metodos", ["metodo", "linea"])
    lunes, firmeza = leer("4_programa/estado_inicial", "linea").loc["L1"], leer("4_programa/robustez_tiempos", "linea").loc["L1"]
    jarabe = leer("3_plan/escenarios_jarabe_inicial", "escenario").loc["Justo para no atrasar la semana 1"]
    por_trimestre = semanas_del_plan / SEMANAS_DEL_ANO
    return {
        "senales": fase_2["con_senal"],
        "subgrupos": fase_2["subgrupos"],
        "litros_regalados": base["litros_anuales"],
        "costo_sobrellenado": base["costo_anual_clp"],
        "sobrellenado_horizonte": base["costo_anual_clp"] * por_trimestre,
        "ahorro_recentrar": base["costo_anual_clp"] - recentrada["costo_anual_clp"],
        "recentrar_horizonte": (base["costo_anual_clp"] - recentrada["costo_anual_clp"]) * por_trimestre,
        "costo_defectuosas": defectos["costo_defectuosas_clp"].sum(),
        "un_punto_defectuosas": defectos["ahorro_un_punto_menos_clp"].sum(),
        "causas": " y ".join(leer("1_calidad/pareto_defectos")["causa"].head(2)).lower(),
        "error_pronostico": planes.loc["Pronóstico reconciliado", "error_por_sku_pct"],
        "error_propio_min": propios["error_por_sku_pct"].min(),
        "error_propio_max": propios["error_por_sku_pct"].max(),
        "no_creer_min": propios["costo_minimo_clp"].min(),
        "no_creer_max": propios["costo_maximo_clp"].max(),
        "semanas_propias": propios["semanas_planificadas_asi"].max(),
        "sigma_sin_auditar": leer("3_plan/sensibilidad", "escenario")["variacion_clp"].get("σ̂ de CIT-L05 sin auditar"),
        "registro_auditado": leer("2_pronostico/auditoria_sigma_registro").loc[0, "venta_cajas"],
        "supuesta": contraste["supuesta_h"],
        "requerida": contraste["requerida_h"],
        "por_fecha": contraste["por_fecha_h"],
        "sin_hacer": reglas.loc[("EDD", "Planta"), "horas_sin_terminar"],
        "desconexion_min": diferencias.loc["Desconexión completa", "minimo_clp"],
        "desconexion_max": diferencias.loc["Desconexión completa", "maximo_clp"],
        "por_fecha_costo": diferencias.loc["Programar por fecha en vez de por campañas", "valor_clp"],
        "multas_peor_lunes": lunes["multas_clp"].max(),
        "margen_L1": firmeza["horas_libres_de_la_semana"].iloc[0],
        "litros_jarabe": jarabe["disponible_L"],
        "ahorro_jarabe": jarabe["ahorro_vs_sin_jarabe_clp"],
    }


def respuestas(n: dict) -> pd.DataFrame:
    """Una fila por queja: qué se responde, con qué evidencia y entre cuánto y cuánto cuesta equivocarse."""
    merma = n["sobrellenado_horizonte"] + n["costo_defectuosas"]
    return pd.DataFrame(
        [
            {
                "queja": "1. Calidad dice que está bajo control, pero Finanzas ve una merma que no cuadra",
                "respuesta": "Calidad mira si el proceso es estable, no si cumple. Y ni siquiera es estable.",
                "evidencia": f"{f(n['senales'])} de {f(n['subgrupos'])} controles de llenado con señal de alarma. Se regalan "
                f"{f(n['litros_regalados'])} L al año ({millones(n['costo_sobrellenado'])}). Y en 13 semanas se gastan "
                f"{millones(n['costo_defectuosas'])} en cajas que salen defectuosas.",
                "cuesta_al_menos_clp": merma,
                "cuesta_hasta_clp": merma,
                "que_se_cuenta": "13 semanas: sobrellenado (la parte del año que corresponde) más cajas defectuosas",
            },
            {
                "queja": "2. Comercial y Planificación usan números distintos",
                "respuesta": "Un solo número: el pronóstico por familia, repartido a cada producto.",
                "evidencia": f"Se equivoca {f(n['error_pronostico'], 1)} % por producto. Los números que usaría Planificación por su "
                f"cuenta se equivocan entre {f(n['error_propio_min'], 1)} % y {f(n['error_propio_max'], 1)} %.",
                "cuesta_al_menos_clp": n["no_creer_min"],
                "cuesta_hasta_clp": n["no_creer_max"],
                "que_se_cuenta": f"un ciclo de {f(n['semanas_propias'])} semanas planificado con el número propio y corregido después",
            },
            {
                "queja": "3. El plan dice que alcanza y el programa dice que no",
                "respuesta": "Alcanza si la semana se ordena por familias. No alcanza si se ordena por fecha.",
                "evidencia": f"Semana 12: el plan reservó {f(n['supuesta'], 1)} h de limpiezas. Ordenando por familias se necesitan "
                f"{f(n['requerida'], 1)} h. Por fecha, {f(n['por_fecha'], 1)} h, y quedan {f(n['sin_hacer'], 1)} h de producción sin hacer.",
                "cuesta_al_menos_clp": n["desconexion_min"],
                "cuesta_hasta_clp": n["desconexion_max"],
                "que_se_cuenta": "13 semanas: no replanificar y, como máximo, contratar además todo lo que el plan reservaba de más",
            },
        ]
    )


def acciones(n: dict) -> pd.DataFrame:
    """Acciones de mayor a menor impacto en 13 semanas."""
    filas = [
        {
            "accion": "Programar cada semana por campañas de familia, no por fecha de entrega",
            "responsable": "Jefatura de Planta",
            "impacto_13_semanas_clp": n["por_fecha_costo"],
            "que_mide": "costo que se evita (escenario)",
            "supuesto": "todas las semanas tienen pedidos con fechas parecidas a los de la semana 12",
            "deja_de_valer_si": "los pedidos llegan tan apretados que ya no se pueden juntar por familia, o L1 parte la semana con el "
            f"producto equivocado (en la semana 12 eso cuesta hasta {millones(n['multas_peor_lunes'])} en multas)",
            "archivo": "resultados/5_cierre/diferencias.csv",
        },
        {
            "accion": "Revisar los registros de venta extremos antes de calcular la reserva de seguridad",
            "responsable": "Planificación",
            "impacto_13_semanas_clp": n["sigma_sin_auditar"],
            "que_mide": "costo que ya se evitó",
            "supuesto": f"la venta de {f(n['registro_auditado'])} cajas de CIT-L05 en una semana fue un hecho aislado",
            "deja_de_valer_si": "Comercial confirma que esa venta fue real y se puede repetir: entonces la reserva alta es necesaria",
            "archivo": "resultados/3_plan/sensibilidad.csv",
        },
        {
            "accion": "Planificar con un solo pronóstico, el reconciliado por familia",
            "responsable": "Comercial y Planificación",
            "impacto_13_semanas_clp": n["no_creer_min"],
            "que_mide": f"lo mínimo que se evita por ciclo de {f(n['semanas_propias'])} semanas (máximo: {f(n['no_creer_max'] / 1e6, 1)})",
            "supuesto": "la demanda se parece a la pronosticada",
            "deja_de_valer_si": "en la revisión mensual, el error por producto pasa a ser mayor que el del número propio",
            "archivo": "resultados/5_cierre/dos_planes.csv",
        },
        {
            "accion": f"Bajar en un punto las cajas defectuosas, partiendo por {n['causas']}",
            "responsable": "Calidad",
            "impacto_13_semanas_clp": n["un_punto_defectuosas"],
            "que_mide": "ahorro por cada punto porcentual menos",
            "supuesto": "toda caja defectuosa se bota",
            "deja_de_valer_si": "parte de esas cajas se recupera o se vende con descuento; además falta el costo de la mejora",
            "archivo": "resultados/5_cierre/costo_de_las_defectuosas.csv",
        },
        {
            "accion": "No partir el trimestre sin jarabe preparado",
            "responsable": "Jefatura de Planta",
            "impacto_13_semanas_clp": n["ahorro_jarabe"],
            "que_mide": f"ahorro con {f(n['litros_jarabe'])} L listos el primer lunes",
            "supuesto": "queda tiempo de mezcladora la semana anterior para prepararlo",
            "deja_de_valer_si": "ya existía jarabe al inicio: el caso no trae el dato y hay que confirmarlo",
            "archivo": "resultados/3_plan/escenarios_jarabe_inicial.csv",
        },
        {
            "accion": "Actualizar el plan con las limpiezas reales cada vez que se programa una semana",
            "responsable": "Planificación",
            "impacto_13_semanas_clp": n["desconexion_min"],
            "que_mide": "ahorro asegurado",
            "supuesto": "los tiempos de limpieza de la matriz son los de la planta",
            "deja_de_valer_si": f"los tiempos de producción se alargan: a L1 le sobran solo {f(n['margen_L1'], 1)} h en la semana 12",
            "archivo": "resultados/5_cierre/diferencias.csv",
        },
        {
            "accion": "Volver a centrar el llenado de L1",
            "responsable": "Mantención y Calidad",
            "impacto_13_semanas_clp": n["recentrar_horizonte"],
            "que_mide": f"la parte de 13 semanas de un ahorro anual de {millones(n['ahorro_recentrar'])}",
            "supuesto": "L1 puede volver al llenado de las semanas 1 y 2",
            "deja_de_valer_si": "la variación no baja: al centrar la media, más botellas pueden quedar bajo el mínimo",
            "archivo": "resultados/1_calidad/sobrellenado_escenarios.csv",
        },
    ]
    t = (
        pd.DataFrame(filas)
        .dropna(subset="impacto_13_semanas_clp")
        .sort_values("impacto_13_semanas_clp", ascending=False)
        .reset_index(drop=True)
    )
    t.insert(0, "prioridad", range(1, len(t) + 1))
    return t
