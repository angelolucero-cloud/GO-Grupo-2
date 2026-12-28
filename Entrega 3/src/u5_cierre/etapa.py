"""Ejecuta la etapa 5: contraste plan–programa, diagnóstico, plan corregido, costo de la desconexión y recomendaciones.

Entrada: 2_pronostico (tabla de traspaso y número propio), 3_plan (plan completo y sensibilidad) y 4_programa (horas que
exige la semana 12). Salida: 5_cierre, con el plan corregido y las tablas que responden las tres quejas de la gerencia.
"""

from __future__ import annotations

import pandas as pd

from ..comun.datos import FAMILIAS, LINEAS
from ..comun.registro import carpeta_limpia, formato_chileno, leer_tabla
from ..comun.solvers import en_paralelo
from ..u3_plan import indicadores, modelo as md, parametros, verificador as vf
from ..u3_plan.rutas import LimpiezasNoCaben
from ..u4_programa import gantt
from ..u4_programa.calendario import Calendario
from ..u4_programa.comprobar import comprobar
from ..u4_programa.exacto import tabla_optimos
from ..u4_programa.programar import Taller
from ..u4_programa.simulador import tabla_bloques, tabla_trabajos
from ..u4_programa.trabajos import a_ms
from ..u4_programa.verificador import VerificadorDePrograma
from . import cifras, contabilidad, desconexion as dc, diagnostico, dos_planes, figuras, plan_corregido as pc, recomendaciones

CARPETA = "5_cierre"


def ejecutar(cfg: dict, rutas, datos, registro) -> None:
    c, solver, semilla = cfg["cierre"], cfg["solver"], cfg["semilla"]
    leer = lambda tabla: leer_tabla(rutas.resultados / f"{tabla}.csv")
    requerida, propio = leer("4_programa/preparacion_requerida"), leer("2_pronostico/numero_propio")
    salida = carpeta_limpia(rutas.resultados / CARPETA)
    p = parametros.construir(leer("2_pronostico/tabla_traspaso"), datos, cfg["plan"])
    entregado = _leer_plan(p, leer("3_plan/plan_completo"))
    taller = Taller.desde_config(cfg, datos)
    exigencia = pc.exigencia_inicial(leer("4_programa/estado_inicial"), taller.semana)

    # 1. Contraste y diagnóstico: qué supuso el plan, qué exige el programa y dónde se equivocaba el promedio.
    contraste = diagnostico.contraste(requerida)
    registro.tabla(contraste, salida, "brecha_semana_12")
    detalle = diagnostico.promedio_contra_matriz(requerida, leer("3_plan/programa_semana_12"), taller.cambios)
    registro.tabla(detalle, salida, "diagnostico_promedio_contra_matriz")
    try:
        real = pc.programar_plan(p, entregado, taller, exigencia)
    except LimpiezasNoCaben as error:  # con los datos del caso no pasa
        raise LimpiezasNoCaben(f"El plan de la etapa 3 no se puede ejecutar con las limpiezas reales. {error}") from error
    por_fecha = (requerida.set_index("linea")["por_fecha_h"] / requerida.set_index("linea")["sku_activos"]).to_dict()
    limpiezas = contabilidad.tabla_de_limpiezas(p, entregado, real.rutas, por_fecha)
    registro.tabla(limpiezas, salida, "limpiezas_del_plan_entregado")

    # 2. Se resuelven a la vez: el plan corregido (iterando con su programa), los dos promedios y los dos números propios.
    semillas = range(semilla, semilla + c["planes_por_numero"])
    casos = [(nombre, d, s) for nombre, d in propio.groupby("numero", sort=False) for s in semillas]
    tareas = [
        lambda: pc.cerrar(p, real, cfg),
        lambda: dc.resolver_con_promedios(p, requerida, "requerida", solver, semilla),
        lambda: dc.resolver_con_promedios(p, requerida, "por_fecha", solver, semilla),
        *(lambda caso=caso: dos_planes.costo_de_no_creer(p, *caso, cfg) for caso in casos),
    ]
    ciclo, promedios, fecha, *propios = en_paralelo(tareas, solver["resoluciones_simultaneas"])
    for n, resultado in enumerate(ciclo.resultados, start=1):
        registro.corrida(f"Plan corregido, vuelta {n}", resultado)
    registro.corrida("Modelo de la Entrega 2 con promedios corregidos", promedios.resultado)
    registro.corrida("Modelo de la Entrega 2 con horas de programar por fecha", fecha.resultado)
    for x in propios:
        registro.corrida(f"{x.numero}: su plan", x.su_plan)
        registro.corrida(f"{x.numero}: corrigiendo después", x.corregido)

    # 3. El plan corregido pasa por los mismos verificadores que el original, y su semana 12 se programa y se revisa.
    limpieza_corregida = _comprobar_plan(p, ciclo, c["tolerancia_horas"], salida, registro)
    _comprobar_semana(p, ciclo, cfg, datos, salida, registro)

    # 4. Todos los planes con la misma vara, y el costo de la desconexión.
    con_promedios = pc.programar_plan(p, promedios.solucion, taller, exigencia)
    reservadas = vf.horas_promedio(p, entregado)
    extra = lambda s: {m: sum(s.extra[m, t] for t in p.semanas) for m in vf.RECURSOS}
    nota_promedios = "solo se cambian los promedios por los medidos en la semana 12; se evalúa con las limpiezas reales"
    nota_corregido = "el modelo elige el orden y arrastra el producto de una semana a otra"
    nota_fecha = "supone en las 13 semanas las horas por producto que dejó la regla EDD en la semana 12"
    s, reserva = ciclo.elegido.solucion, {m: sum(reservadas(m, t) for t in p.semanas) for m in vf.RECURSOS}
    medidos = [
        dc.PlanMedido(dc.INFORMADO, entregado.costo, reserva, extra(entregado), "reserva un promedio por producto"),
        dc.PlanMedido.desde_rutas(dc.REAL, real.solucion.costo, real.rutas, "mismas cantidades, limpiezas de la matriz"),
        dc.PlanMedido.desde_rutas(dc.PROMEDIOS, con_promedios.solucion.costo, con_promedios.rutas, nota_promedios),
        dc.PlanMedido(dc.CORREGIDO, s.costo, limpieza_corregida, extra(s), nota_corregido, ciclo.cota),
        dc.PlanMedido(
            dc.POR_FECHA, fecha.solucion.costo, fecha.limpieza(p), extra(fecha.solucion), nota_fecha, fecha.resultado.cota
        ),
    ]
    costos = pd.DataFrame([m.fila() for m in medidos])
    registro.tabla(costos, salida, "costo_de_la_desconexion")
    diferencias = dc.diferencias(costos)
    registro.tabla(diferencias, salida, "diferencias")
    asegurado = diferencias.set_index("concepto").loc["Ahorro por volver a planificar", "minimo_clp"]
    texto = "con las limpiezas reales, el plan corregido no cuesta más que el entregado"
    registro.controlar(texto, asegurado > -1, f"${formato_chileno(asegurado)} menos, sin contar la brecha del solver")

    # 5. Las otras dos quejas: qué cuesta planificar con otro número y qué cuestan las cajas defectuosas.
    base = leer("3_plan/sensibilidad").set_index("escenario").loc["Plan base"]
    detalle_numeros = dos_planes.uno_por_uno(p, base, propios)
    registro.tabla(detalle_numeros, salida, "dos_planes_detalle")
    numero = dos_planes.resumir(detalle_numeros, base, leer("2_pronostico/dos_numeros"), c["semanas_con_numero_propio"])
    registro.tabla(numero, salida, "dos_planes")
    registro.tabla(contabilidad.costo_de_las_defectuosas(p, entregado), salida, "costo_de_las_defectuosas")

    # 6. Respuestas a la gerencia, acciones por impacto, figuras y cifras.
    n = recomendaciones.reunir(rutas.resultados, len(p.semanas))
    registro.tabla(recomendaciones.respuestas(n), salida, "respuestas_a_la_gerencia")
    acciones = recomendaciones.acciones(n)
    registro.tabla(acciones, salida, "recomendaciones")
    figuras.brecha(contraste, salida)
    figuras.limpiezas(limpiezas, salida)
    figuras.desconexion(costos, diferencias, salida)
    figuras.dos_numeros(numero, salida)
    figuras.acciones(acciones, salida)
    cifras.anotar(registro.citar(salida))


def _leer_plan(p, completo: pd.DataFrame) -> md.Solucion:
    """El plan entregado, desde el archivo con el valor de cada variable."""
    return md.construir_modelo(p).valores(dict(zip(completo["variable"], completo["valor"].astype(float))))


def _comprobar_plan(p, ciclo: pc.CicloCerrado, tolerancia: float, salida, registro) -> dict[str, float]:
    """Restricciones y costo del plan corregido, recalculados por fuera del modelo. Devuelve sus horas de limpieza."""
    elegido, s = ciclo.elegido, ciclo.elegido.solucion
    registro.tabla(ciclo.iteraciones, salida, "iteraciones_cierre")
    texto = "el ciclo se cerró: las horas que reserva el plan en la semana 12 son las que exige su programa"
    registro.controlar(texto, elegido.reserva_justa(tolerancia), f"{len(ciclo.resultados)} vueltas")

    limpiezas, revision_rutas = pc.revisar_rutas(p, s, elegido.taller.cambios, elegido.exigencia)
    registro.tabla(limpiezas, salida, "limpiezas_del_plan_corregido")
    por_semana = limpiezas.set_index(["maquina", "semana"])["horas_limpieza"].to_dict()
    horas = lambda recurso, t: por_semana[recurso, t]
    revision = vf.verificar(p, s, horas)
    todas = pd.concat([revision, revision_rutas], ignore_index=True)
    registro.tabla(todas, salida, "verificacion_plan_corregido")
    texto = "el plan corregido cumple todas las restricciones (verificador independiente)"
    registro.controlar(texto, todas["cumple"].all(), f"{revision['revisadas'].sum()} comprobaciones")

    pesos = limpiezas.groupby("maquina")["costo_limpieza_clp"].sum()
    recalculado = sum(vf.recalcular_costos(p, s, pesos[list(LINEAS)].sum(), pesos["mezcla"]).values())
    texto = "el costo recalculado del plan corregido coincide con el del modelo"
    registro.controlar(texto, abs(recalculado - s.total) < 1, f"${formato_chileno(s.total)}")

    resumen = pd.Series(indicadores.resumen(p, s), name="Plan corregido").rename_axis("Indicador").reset_index()
    registro.tabla(resumen, salida, "indicadores_plan_corregido")
    registro.tabla(md.a_tabla(p, s), salida, "plan_corregido_por_sku")
    registro.tabla(indicadores.uso_de_recursos(p, s, horas), salida, "uso_de_recursos_corregido")
    return limpiezas.groupby("maquina")["horas_limpieza"].sum().to_dict()


def _comprobar_semana(p, ciclo: pc.CicloCerrado, cfg, datos, salida, registro) -> None:
    """La semana 12 del plan corregido, programada pedido por pedido y revisada desde su carta Gantt."""
    elegido, programas = ciclo.elegido, [ciclo.programas[linea] for linea in LINEAS]
    s, taller, t = elegido.solucion, elegido.taller, elegido.taller.semana
    registro.tabla(elegido.cantidades, salida, "programa_semana_12_corregido")
    registro.tabla(tabla_bloques(programas), salida, "semana_12_corregida_bloques")
    registro.tabla(tabla_trabajos(programas), salida, "semana_12_corregida_orden")
    registro.tabla(tabla_optimos(elegido.optimos), salida, "semana_12_corregida_optimo")
    por_ganar = sum(o.costo - o.cota for o in elegido.optimos.values())
    if por_ganar > 1:  # no cambia ninguna conclusión, pero se dice
        texto = f"podría haber otro hasta ${formato_chileno(por_ganar)} más barato, en un plan de ${formato_chileno(s.total)}"
        registro.avisar("no se demostró que la semana 12 corregida sea la de menor costo", texto)
    verificador = VerificadorDePrograma(datos, cfg["plan"], cfg["programa"], elegido.cantidades)
    trabajos = taller.trabajos(elegido.cantidades)
    comprobar("semana_12_corregida", programas, trabajos, taller, verificador, salida, registro)

    turno = Calendario.desde_config("mezcla", cfg["programa"]["calendario_mezcla"]).con_extra(a_ms(s.extra["mezcla", t]))
    orden, mezclando = s.rutas["mezcla"][t], {f: s.V[f, t] / p.tasa_mezcla[t] for f in FAMILIAS}
    fila = gantt.fila_de_mezcla(turno, orden, orden[0], mezclando, p.cip_mezcla_h[t])
    conclusion = (
        "El plan ya reserva lo que el programa exige: "
        f"{formato_chileno(sum(q.horas_preparacion for q in programas), 1)} h de limpiezas y cambios. "
        f"Pedidos atrasados: {sum(q.pedidos_atrasados for q in programas)}. "
        f"Horas extra: {formato_chileno(sum(q.horas_extra for q in programas), 1)}."
    )
    gantt.dibujar(programas, taller, "Semana 12 del plan corregido", conclusion, salida, "fig_gantt_semana_12_corregida", fila)
