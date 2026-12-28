"""Cifras del plan que se pueden citar en el informe."""

from __future__ import annotations

from ..comun.registro import formato_chileno as f
from .heuristica import NOMBRE
from .verificador import RECURSOS


def anotar(citas) -> None:
    _plan(citas)
    _semana_focal(citas)
    _sensibilidad(citas)
    _jarabe(citas)


def _plan(citas) -> None:
    total = citas.leer("costos", "Componente").loc["TOTAL"]
    citas.cifra("plan_costo_total", total["Plan"], "CLP", "Costo del plan de la Entrega 2", "costos")
    if NOMBRE in total:
        citas.cifra("heuristica_costo_total", total[NOMBRE], "CLP", "Costo de la política lote por lote ajustada", "costos")
        texto = "Lo que cuesta de más planificar lote por lote"
        citas.cifra("heuristica_diferencia", total["Diferencia"], "CLP", texto, "costos")
    i = citas.leer("indicadores", "Indicador")["Plan"]
    citas.cifra(
        "plan_atencion_oportuna", i["Atención oportuna (% del volumen)"], "%", "Demanda atendida a tiempo", "indicadores", 2
    )
    citas.cifra(
        "plan_inventario_promedio", i["Inventario promedio (cajas)"], "cajas", "Inventario promedio semanal", "indicadores"
    )
    citas.cifra("plan_rotacion", i["Rotación (vueltas en 13 semanas)"], "vueltas", "Rotación en 13 semanas", "indicadores", 2)
    for r in RECURSOS:
        citas.cifra(f"plan_extra_{r}", i[f"Horas extra {r}"], "h", f"Horas extra de {r} en 13 semanas", "indicadores", 2)


def _semana_focal(citas) -> None:
    for linea, h in citas.leer("programa_semana_12").groupby("Linea")["Horas_preparacion_supuestas"].sum().items():
        texto = f"Horas de preparación que supuso el plan para {linea} en la semana 12"
        citas.cifra(f"preparacion_supuesta_{linea}", h, "h", texto, "programa_semana_12", 1)
    tabla = "limpiezas_mezcladora"
    m = citas.leer(tabla)
    texto = "Limpieza de mezcladora reservada en 13 semanas, a 1,2 h por familia activa"
    citas.cifra("mezcla_limpieza_reservada", m["horas_reservadas_entrega_2"].sum(), "h", texto, tabla, 1)
    texto = "Limpieza de mezcladora necesaria contando cada cambio"
    citas.cifra("mezcla_limpieza_necesaria", m["horas_necesarias"].sum(), "h", texto, tabla, 1)
    texto = "De esas, las que caen entre una semana y la siguiente"
    citas.cifra("mezcla_limpieza_entre_semanas", m["horas_entre_semanas"].sum(), "h", texto, tabla, 1)
    tabla = "factibilidad_programa_congelado"
    r = citas.leer(tabla)
    holgura = r[r["revision"].str.startswith("Mezcladora")]["holgura_sin_horas_extra"].iloc[0]
    citas.cifra("mezcla_holgura_semana_12", holgura, "h", "Horas regulares libres de la mezcladora en la semana 12", tabla, 2)


def _sensibilidad(citas) -> None:
    s = citas.leer("sensibilidad")
    base = s.iloc[0]
    texto = f"El mismo modelo resuelto con menos brecha ({f(base['brecha_pct'], 2)} %): referencia de la sensibilidad"
    citas.cifra("plan_costo_mejor_resuelto", base["costo_total_clp"], "CLP", texto, "sensibilidad")
    for e in s.iloc[1:].itertuples():
        nota = "signo seguro" if e.signo_seguro else "menor que la brecha: su signo no se puede afirmar"
        citas.cifra(
            f"sensibilidad {e.escenario}", e.variacion_clp, "CLP", f"Cambio del costo: {e.escenario} ({nota})", "sensibilidad"
        )
    m = citas.leer("costos_marginales").max(numeric_only=True)
    for clave, columna, texto in (
        ("marginal_adelantar", "adelantar_una_semana_clp", "Adelantar una caja una semana"),
        ("marginal_extra_mezcla", "hora_extra_mezcla_clp", "Hacer una caja con hora extra de mezcla (SKU más caro)"),
        ("marginal_extra_linea", "hora_extra_linea_clp", "Hacer una caja con hora extra de línea (SKU más caro)"),
        ("marginal_atrasar", "atrasar_una_semana_clp", "Atrasar una caja una semana"),
    ):
        citas.cifra(clave, m[columna], "CLP/caja", texto, "costos_marginales")


def _jarabe(citas) -> None:
    tabla = "escenarios_jarabe_inicial"
    j = citas.leer(tabla, "escenario")
    justo, retro = j.loc["Justo para no atrasar la semana 1"], j.loc["Cifra de la retroalimentación, por confirmar"]
    texto = "Jarabe inicial que evitaría todo atraso en la semana 1, respetando los lotes mínimos"
    citas.cifra("jarabe_minimo_semana_1", justo["disponible_L"], "L", texto, tabla, 1)
    citas.cifra("jarabe_minimo_ahorro", justo["ahorro_vs_sin_jarabe_clp"], "CLP", "Baja del costo si existiera ese jarabe", tabla)
    texto = f"Baja del costo si existieran {f(retro['disponible_L'], 1)} L iniciales (escenario, por confirmar)"
    citas.cifra("jarabe_por_confirmar_ahorro", retro["ahorro_vs_sin_jarabe_clp"], "CLP", texto, tabla)
    texto = "Horas de mezcladora que habría tomado prepararlos"
    citas.cifra("jarabe_por_confirmar_horas", retro["horas_de_mezcladora"], "h", texto, tabla, 1)
