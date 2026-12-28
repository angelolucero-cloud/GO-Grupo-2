"""Cifras del cierre que se pueden citar en el informe."""

from __future__ import annotations

from ..comun.datos import LINEAS
from ..comun.registro import formato_chileno as f
from ..u3_plan.verificador import RECURSOS


def anotar(citas) -> None:
    _brecha(citas)
    _plan_corregido(citas)
    _costos(citas)


def _brecha(citas) -> None:
    tabla = "brecha_semana_12"
    b = citas.leer(tabla, "linea").loc["Planta"]
    citas.cifra("cierre_supuesta", b["supuesta_h"], "h", "Horas de preparación que supuso el plan en la semana 12", tabla, 1)
    citas.cifra("cierre_requerida", b["requerida_h"], "h", "Horas que exige el programa de la semana 12", tabla, 1)
    citas.cifra("cierre_brecha", b["brecha_h"], "h", "Brecha de horas entre plan y programa", tabla, 1)
    citas.cifra("cierre_por_fecha", b["por_fecha_h"], "h", "Horas que pediría programar la semana por fecha", tabla, 1)
    tabla = "limpiezas_del_plan_entregado"
    t = citas.leer(tabla)
    texto = "Preparación que reservó la Entrega 2 en 13 semanas (L1, L2 y mezcladora)"
    citas.cifra("limpieza_reservada_13_semanas", t["horas_reservadas_entrega_2"].sum(), "h", texto, tabla, 1)
    texto = "Preparación necesaria para las mismas cantidades"
    citas.cifra("limpieza_necesaria_13_semanas", t["horas_necesarias"].sum(), "h", texto, tabla, 1)
    for linea in LINEAS:
        no_caben = int((t[t["maquina"] == linea]["cabe_por_fecha"].astype(str) == "False").sum())
        texto = f"Semanas en que {linea} no alcanza si se programa por fecha"
        citas.cifra(f"semanas_que_no_caben_por_fecha_{linea}", no_caben, "semanas", texto, tabla)
    cortas = t[~t["reserva_alcanza"]]
    cuales = "; ".join(f"{x.maquina} semana {x.semana}" for x in cortas.itertuples()) or "ninguna"
    citas.cifra("semanas_con_reserva_corta", len(cortas), "semanas", f"Semanas en que el promedio quedó corto: {cuales}", tabla)


def _plan_corregido(citas) -> None:
    n, texto = citas.leer("iteraciones_cierre")["vuelta"].max(), "Vueltas plan → programa → plan que se dieron"
    citas.cifra("cierre_iteraciones", n, "vueltas", texto, "iteraciones_cierre")
    tabla = "indicadores_plan_corregido"
    i = citas.leer(tabla, "Indicador")["Plan corregido"]
    texto = "Demanda atendida a tiempo con el plan corregido"
    citas.cifra("corregido_atencion", i["Atención oportuna (% del volumen)"], "%", texto, tabla, 2)
    for m in RECURSOS:
        citas.cifra(f"corregido_extra_{m}", i[f"Horas extra {m}"], "h", f"Horas extra de {m} con el plan corregido", tabla, 2)


def _costos(citas) -> None:
    tabla = "costo_de_la_desconexion"
    for x in citas.leer(tabla).itertuples():
        citas.cifra(f"costo {x.plan}", x.costo_total_clp, "CLP", f"Costo total. {x.plan}: {x.nota}", tabla)
    for x in citas.leer("diferencias").itertuples():
        texto = f"{x.concepto} (entre {f(x.minimo_clp)} y {f(x.maximo_clp)})"
        citas.cifra(f"diferencia {x.concepto}", x.valor_clp, "CLP", texto, "diferencias")
    for x in citas.leer("dos_planes").iloc[1:].itertuples():
        texto = f"Costo de planificar {x.semanas_planificadas_asi} semanas con: {x.numero}"
        for valor, cual in ((x.costo_minimo_clp, "menor"), (x.costo_maximo_clp, "mayor")):
            nota = f"{texto} (el {cual} de {x.planes_probados} planes igual de buenos)"
            citas.cifra(f"dos_planes {x.numero}, {cual}", valor, "CLP", nota, "dos_planes")
    tabla = "costo_de_las_defectuosas"
    d = citas.leer(tabla)
    texto = "Costo variable de las cajas que saldrán defectuosas en 13 semanas"
    citas.cifra("costo_defectuosas_13_semanas", d["costo_defectuosas_clp"].sum(), "CLP", texto, tabla)
    texto = "Ahorro en 13 semanas por cada punto menos de defectuosas"
    citas.cifra("un_punto_menos_defectuosas", d["ahorro_un_punto_menos_clp"].sum(), "CLP", texto, tabla)
