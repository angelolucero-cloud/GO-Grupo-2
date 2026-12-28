"""Ejecuta la etapa 2 completa y deja en resultados/2_pronostico la tabla de traspaso de 117 filas.

Entrada: datos/demanda_semanal.csv, maestro, inventario y 1_calidad/parametros_calidad.csv.
Salida para el plan: tabla_traspaso.csv. Salida para el cierre: numero_propio.csv.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..comun.registro import carpeta_limpia, leer_tabla
from . import cifras, figuras, intervalos, jerarquia as jq, numero_propio as propio, traspaso, validacion as val
from .censura import sustituir_picos
from .modelos import Pronosticador

CARPETA = "2_pronostico"


def ejecutar(cfg: dict, rutas, datos, registro) -> None:
    p, demanda = cfg["pronostico"], datos.demanda.sort_values(["sku", "semana"]).reset_index(drop=True)
    calidad = leer_tabla(rutas.resultados / "1_calidad" / "parametros_calidad.csv")
    salida = carpeta_limpia(rutas.resultados / CARPETA)
    pron, jer = Pronosticador(p["horizonte"], p["periodo_estacional"]), jq.Jerarquia(datos.maestro)
    n_semanas = demanda["semana"].nunique()
    cortes = val.cortes_de_ventanas(n_semanas, p)
    externas = p["ventanas_externas"]
    registro.tabla(_describir_ventanas(cortes, externas, pron.h), salida, "ventanas")

    # 1. Picos extremos: se detectan con una regla fija; los datos no se cambian.
    picos = pd.concat([sustituir_picos(d, p["regla_pico"])[1] for _, d in demanda.groupby("sku")], ignore_index=True)
    registro.tabla(picos, salida, "picos_detectados")

    # 2. Modelos por SKU en las ocho ventanas.
    registros = val.validar_modelos(demanda, cortes, p, pron, set(picos["sku"]))
    registro.tabla(val.medir(registros, ["sku", "censura", "picos", "modelo"]), salida, "metricas_modelos")
    politicas = val.elegir_politicas(registros, list(cortes))
    registro.tabla(politicas.reset_index(), salida, "politicas_por_sku")

    # 3. Método de reconciliación: se elige con las ventanas internas y se informa con las externas.
    metodo, eleccion, de_externas = _elegir_reconciliacion(demanda, jer, registros, politicas, cortes, externas, p, pron)
    externa = val.medir(de_externas, ["nivel", "nodo", "metodo"])
    registro.tabla(eleccion, salida, "eleccion_reconciliacion")
    registro.tabla(externa, salida, "evaluacion_externa")
    por_ventana = pd.concat(
        [jq.evaluar_ventana(demanda, jer, politicas, v, c, p, pron) for v, c in cortes.items()], ignore_index=True
    )
    registro.tabla(val.medir(por_ventana, ["nivel", "nodo", "metodo"]), salida, "metricas_por_nodo")
    registro.controlar(
        "ningún pronóstico cambia si se alteran las ventas posteriores al corte",
        _sin_fuga(demanda, jer, politicas, cortes, p, pron),
        f"{len(cortes) * len(jq.METODOS) * pron.h} comparaciones",
    )
    if pron.sin_convergencia:  # no invalida nada: esos modelos compiten igual y ganan solo si se equivocan menos
        cuales = ", ".join(sorted(set(pron.sin_convergencia)))
        registro.avisar("ajustes que no convergieron", f"{len(pron.sin_convergencia)} de {pron.ajustes}: {cuales}")
    else:
        registro.controlar("todos los ajustes de los modelos convergieron", True, f"{pron.ajustes} ajustes")

    # 4. Pronóstico final con toda la historia, intervalos y cobertura.
    train = jq.preparar_entrenamiento(demanda, jer, politicas, n_semanas, p["regla_pico"])
    final = jq.pronosticar(metodo, train, jer, politicas, pron, p["semanas_participacion"])
    fechas = pd.date_range(demanda["fecha_lunes"].max() + pd.Timedelta(weeks=1), periods=pron.h, freq="7D")
    errores = por_ventana[(por_ventana["metodo"] == metodo) & por_ventana["observable"]].copy()
    errores["abs"] = (errores["pronostico"] - errores["real"]).abs()
    largo = final.assign(horizonte=range(1, pron.h + 1), fecha=fechas).melt(
        id_vars=["horizonte", "fecha"], var_name="nodo", value_name="pronostico"
    )
    con_intervalos = intervalos.construir_intervalos(largo, errores)
    registro.tabla(con_intervalos, salida, "pronostico_con_intervalos")
    cobertura = intervalos.cobertura_progresiva(errores, cortes, p["minimo_errores_cobertura"])
    registro.tabla(cobertura, salida, "cobertura_intervalos")
    familias = [f"Familia_{f}" for f in jer.familias]
    registro.controlar(
        "SKU, familias y planta suman lo mismo en las 13 semanas",
        np.allclose(final["Planta"], final[familias].sum(axis=1)) and np.allclose(final["Planta"], final[jer.skus].sum(axis=1)),
    )

    # 5. σ̂ por SKU y horizonte, con la auditoría de CIT-L05, y tabla de traspaso.
    de_sku = errores[errores["nivel"] == "SKU"]
    semana, alternativas, hechos = traspaso.auditar_sigma(de_sku, demanda, datos.maestro, datos.inventario, p)
    registro.tabla(alternativas, salida, "auditoria_sigma")
    registro.tabla(pd.DataFrame([hechos]), salida, "auditoria_sigma_registro")
    sigma = traspaso.calcular_sigma(de_sku, hechos["sku"], semana)
    pronostico = largo[largo["nodo"].isin(jer.skus)].rename(
        columns={"nodo": "SKU", "horizonte": "Horizonte", "fecha": "Fecha", "pronostico": "pronostico_cajas"}
    )
    tabla = traspaso.armar_tabla(pronostico, sigma, calidad, datos.maestro, politicas, metodo)
    _entregar_tabla(tabla, rutas, registro, salida, p["tolerancia_traspaso"], len(jer.skus) * pron.h)

    # 6. Los dos números de la segunda queja: cuánto se equivoca cada uno donde nadie los ajustó.
    ventas = demanda.pivot(index="semana", columns="sku", values="ventas_cajas")[jer.skus]
    elegido = de_externas[(de_externas["metodo"] == metodo) & (de_externas["nivel"] == "SKU")]
    dos_numeros = propio.comparar(ventas, elegido, cortes, pron.h, pron.m, p["semanas_numero_propio"])
    registro.tabla(dos_numeros, salida, "dos_numeros")
    futuros = propio.numeros_propios(ventas, n_semanas, pron.h, pron.m, p["semanas_numero_propio"])
    registro.tabla(propio.a_tabla(futuros), salida, "numero_propio")

    cifras.anotar(registro.citar(salida))
    figuras.eleccion(eleccion, metodo, salida)
    figuras.pronostico(demanda, con_intervalos, jer, salida)


def _describir_ventanas(cortes: dict[int, int], externas: list[int], h: int) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "ventana": v,
                "semanas_entrenamiento": c,
                "prueba_desde": c + 1,
                "prueba_hasta": c + h,
                "uso": "externa: solo informar el error" if v in externas else "interna: elegir",
                "ventanas_ya_terminadas": ", ".join(map(str, val.ventanas_previas(v, cortes, h))) or "ninguna",
            }
            for v, c in cortes.items()
        ]
    )


def _elegir_reconciliacion(demanda, jer, registros, politicas, cortes, externas, p, pron):
    """Elige el método sin mirar las ventanas externas.

    Para cada ventana interna, los modelos por SKU se eligen solo con ventanas ya terminadas. Y de esas
    ventanas se usan solo las semanas anteriores al inicio de la primera externa. Criterio fijado antes de
    ver los resultados: menor WAPE a nivel SKU; el MASE desempata.
    """
    limite = cortes[min(externas)]
    anidada = pd.concat(
        [
            jq.evaluar_ventana(demanda, jer, val.elegir_politicas(registros, previas), v, c, p, pron)
            for v, c in cortes.items()
            if (previas := val.ventanas_previas(v, cortes, pron.h))
        ],
        ignore_index=True,
    )
    es_externa = anidada["ventana"].isin(externas)
    internas = [v for v in cortes if v not in externas]
    con_reuso = pd.concat(
        [jq.evaluar_ventana(demanda, jer, val.elegir_politicas(registros, internas), v, cortes[v], p, pron) for v in internas],
        ignore_index=True,
    )
    criterios = {
        f"INTERNA, semanas hasta la {limite} (usada para elegir)": anidada[~es_externa & (anidada["semana"] <= limite)],
        "Interna, con todas sus semanas": anidada[~es_externa],
        "Interna reutilizando las mismas ventanas para elegir modelos": con_reuso,
        "EXTERNA (solo informe, no decide)": anidada[es_externa],
    }
    tablas = [
        val.medir(d[d["nivel"] == "SKU"], ["metodo"]).assign(
            criterio=nombre, ventanas=", ".join(map(str, sorted(d["ventana"].unique())))
        )
        for nombre, d in criterios.items()
    ]
    eleccion = pd.concat(tablas, ignore_index=True)[["criterio", "ventanas", "metodo", "WAPE_pct", "MASE", "sesgo_cajas", "n"]]
    usada = eleccion[eleccion["criterio"].str.startswith("INTERNA")].sort_values(["WAPE_pct", "MASE"])
    return usada["metodo"].iloc[0], eleccion, anidada[es_externa]


def _sin_fuga(demanda, jer, politicas, cortes, p, pron) -> bool:
    """Se inventa un futuro absurdo después de cada corte: si algún pronóstico cambia, había fuga de información."""
    for corte in cortes.values():
        otra, despues = demanda.copy(), demanda["semana"] > corte
        otra.loc[despues, "ventas_cajas"] = otra.loc[despues, "ventas_cajas"] * 10 + 1000
        otra.loc[despues, "dias_sin_stock"] = 3
        aparte = Pronosticador(pron.h, pron.m)  # sin memoria, para que recalcule de verdad
        for metodo in jq.METODOS:
            real, alterado = (
                jq.pronosticar(
                    metodo,
                    jq.preparar_entrenamiento(d, jer, politicas, corte, p["regla_pico"]),
                    jer,
                    politicas,
                    q,
                    p["semanas_participacion"],
                )
                for d, q in ((demanda, pron), (otra, aparte))
            )
            if not np.allclose(real.to_numpy(), alterado.to_numpy(), rtol=1e-9):
                return False
    return True


def _entregar_tabla(tabla, rutas, registro, salida, tolerancia, filas_esperadas):
    """Revisa la tabla, la compara con la que ya se entregó y guarda la que usará el plan."""
    registro.controlar(
        "traspaso completo: 9 SKU × 13 semanas, sin duplicados ni faltantes",
        len(tabla) == filas_esperadas and not tabla.duplicated(["SKU", "Horizonte"]).any() and tabla.notna().all().all(),
        f"{len(tabla)} filas",
    )
    registro.controlar(
        "litros efectivos = nominales + sobrellenado, y factor bruto = 1/(1 − merma)",
        np.allclose(tabla["litros_efectivos_caja"], tabla["litros_por_caja"] + tabla["sobrellenado_L_caja"])
        and np.allclose(tabla["factor_produccion_bruta"] * (1 - tabla["rho_merma"]), 1),
    )
    if not rutas.traspaso_e1.is_file():
        registro.avisar("no está la tabla ya entregada", "se usa la recalculada")
        return registro.tabla(tabla, salida, "tabla_traspaso")
    entregada = pd.read_csv(rutas.traspaso_e1, encoding="utf-8-sig")
    comparacion = traspaso.comparar_con_entregada(tabla, entregada)
    registro.tabla(comparacion, salida, "comparacion_con_traspaso_entregado")
    peor = comparacion["diferencia_relativa_max"].max()
    if peor <= tolerancia:
        # Mismos números salvo el último decimal: se pasa la entregada, que es la que usó la Entrega 2.
        registro.controlar("la tabla recalculada reproduce la ya entregada", True, f"diferencia relativa máxima {peor:.1e}")
        registro.tabla(tabla, salida, "tabla_traspaso_recalculada")
        return registro.tabla(entregada, salida, "tabla_traspaso")
    registro.avisar(
        "la tabla recalculada es distinta de la entregada", f"diferencia relativa máxima {peor:.2%}; el plan usará la recalculada"
    )
    return registro.tabla(tabla, salida, "tabla_traspaso")
