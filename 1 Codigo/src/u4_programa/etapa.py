"""Ejecuta la etapa 4: programa detallado de la semana 12, comparación con reglas y pedido urgente.

Entrada: el programa congelado de resultados/3_plan. Salida: 4_programa, con el programa, su Gantt y
preparacion_requerida.csv, que es lo que la etapa 5 contrasta con el plan.
"""

from __future__ import annotations

import pandas as pd

from ..comun.datos import LINEAS
from ..comun.registro import carpeta_limpia, formato_chileno, leer_tabla
from ..comun.solvers import en_paralelo
from . import analisis, cifras, figuras, gantt, segunda_opinion, urgente as urg
from .calendario import Calendario
from .comprobar import comprobar
from .exacto import tabla_optimos
from .programar import Taller
from .simulador import Programa, tabla_bloques, tabla_trabajos
from .trabajos import a_ms, a_tabla, texto_reloj
from .verificador import VerificadorDePrograma

CARPETA = "4_programa"


def ejecutar(cfg: dict, rutas, datos, registro) -> None:
    del_plan = lambda nombre: leer_tabla(rutas.resultados / "3_plan" / f"{nombre}.csv")
    congelado, mezcla = del_plan("programa_semana_12"), del_plan("mezcla_semana_12")
    limpieza_mezcla = del_plan("limpiezas_mezcladora").set_index("semana").loc[cfg["plan"]["semana_focal"]]
    salida = carpeta_limpia(rutas.resultados / CARPETA)
    c, taller = cfg["programa"], Taller.desde_config(cfg, datos)
    capacidad = datos.capacidad.set_index("t").loc[taller.semana]
    turno_mezcla = Calendario.desde_config("mezcla", c["calendario_mezcla"])

    # 1. Trabajos y turnos.
    trabajos = taller.trabajos(congelado)
    registro.tabla(a_tabla(trabajos), salida, "trabajos")
    registro.tabla(taller.cambios.como_tabla(), salida, "matriz_de_cambios")
    texto = "los turnos supuestos suman las horas regulares y extra del caso"
    registro.controlar(texto, _turnos_suman(capacidad, {**taller.turnos, "mezcla": turno_mezcla}))

    # 2. Reglas de despacho como línea base, y el método exacto.
    por_linea = {linea: taller.reglas(linea, trabajos[linea], c["atcs"]) for linea in LINEAS}
    evaluados = {regla: {linea: por_linea[linea][regla] for linea in LINEAS} for regla in por_linea["L1"]}
    optimos = {linea: taller.mejor_programa(linea, trabajos[linea]) for linea in LINEAS}
    imposibles = [linea for linea, o in optimos.items() if o is None]
    registro.controlar("existe un programa que termina todo en la semana", not imposibles, ", ".join(imposibles))
    for linea, o in optimos.items():
        detalle = f"${formato_chileno(o.costo)} contra ${formato_chileno(o.cota)}"
        if o.demostrado:
            registro.controlar(f"{linea}: el programa es el mejor posible (costo igual a su cota)", True, detalle)
        else:  # no es un error: el programa sirve, pero no se puede afirmar que sea el mejor
            registro.avisar(f"{linea}: no se demostró que el programa sea el de menor costo", detalle)
    registro.tabla(tabla_optimos(optimos), salida, "optimo_por_linea")
    elegidos = {linea: taller.desempatar(linea, trabajos[linea], optimos[linea]) for linea in LINEAS}
    evaluados["Exacto"] = elegidos
    comparacion = analisis.comparar(evaluados, taller)
    registro.tabla(comparacion, salida, "comparacion_metodos")
    pedir = lambda linea: lambda: segunda_opinion.pedir(linea, trabajos[linea], taller, cfg["solver"], cfg["semilla"])
    opiniones = en_paralelo([pedir(linea) for linea in LINEAS], cfg["solver"]["resoluciones_simultaneas"])
    registro.tabla(segunda_opinion.comparar(opiniones, optimos, "semana 12", registro), salida, "modelo_disyuntivo")

    # 3. Programa recomendado, revisado desde la carta Gantt por un verificador aparte.
    programas = list(elegidos.values())
    registro.tabla(tabla_bloques(programas), salida, "programa_bloques")
    registro.tabla(tabla_trabajos(programas), salida, "programa_orden")
    verificador = VerificadorDePrograma(datos, cfg["plan"], c, congelado)
    comprobar("programa", programas, trabajos, taller, verificador, salida, registro)
    litros = congelado.set_index("SKU")["Litros_por_caja"]
    consumo = sum(j.cajas_brutas * litros[j.sku] for lista in trabajos.values() for j in lista)
    texto = "el jarabe que gasta el programa es el que dejó mezclado el plan"
    registro.controlar(texto, abs(consumo - mezcla["Consumo_L"].sum()) < 1, f"{formato_chileno(consumo)} L")

    # 4. Horas de preparación reales, campaña natural y qué tan firme es el programa.
    requerida = analisis.preparacion_requerida(congelado, evaluados, taller)
    registro.tabla(requerida, salida, "preparacion_requerida")
    registro.tabla(analisis.campana_natural(taller.cambios), salida, "campana_natural")
    registro.tabla(analisis.segun_el_lunes(trabajos, taller), salida, "estado_inicial")
    registro.tabla(analisis.robustez(elegidos, taller), salida, "robustez_tiempos")

    # 5. Pedido urgente del miércoles.
    jarabe = urg.Jarabe(
        congelado=congelado,
        mezcla=mezcla,
        horas_libres=float(capacidad["horas_mezcla_regular"])
        - mezcla["Horas_mezclando"].sum()
        - limpieza_mezcla["horas_necesarias"],
        litros_por_hora=float(capacidad["tasa_mezcla_L_h"]),
        costo_deficit=float(cfg["plan"]["penalizacion_deficit_reserva"]),
    )
    pedido = urg.Pedido.desde_config(c["urgente"], congelado)
    _atender_urgente(pedido, elegidos, trabajos, taller, jarabe, verificador, salida, registro)

    # 6. Figuras y cifras.
    fila_mezcla = gantt.fila_de_mezcla(
        turno_mezcla.con_extra(a_ms(limpieza_mezcla["horas_extra"])),
        limpieza_mezcla["orden"].split(" → "),
        limpieza_mezcla["viene_de"],
        mezcla.set_index("Familia")["Horas_mezclando"].to_dict(),
        float(capacidad["cip_mezcla_horas"]),
    )
    atrasados, pedidos = sum(p.pedidos_atrasados for p in programas), len(datos.compromisos)
    a_tiempo = f"{atrasados} de {pedidos} pedidos salen atrasados" if atrasados else f"Los {pedidos} pedidos salen a tiempo"
    conclusion = (
        f"{a_tiempo} con {formato_chileno(requerida['requerida_h'].sum(), 1)} h de limpiezas y cambios; el plan había supuesto "
        f"{formato_chileno(requerida['supuesta_h'].sum(), 1)} h. S- es producción para bodega."
    )
    gantt.dibujar(
        programas, taller, "Programa recomendado de la semana 12", conclusion, salida, "fig_gantt_semana_12", fila_mezcla
    )
    figuras.metodos(comparacion, salida)
    cifras.anotar(registro.citar(salida))


def _turnos_suman(capacidad: pd.Series, turnos: dict[str, Calendario]) -> bool:
    """El caso entrega horas por semana. El reparto por día es nuestro, pero la suma tiene que ser la del caso."""
    return all(
        sum(t.regular) == a_ms(capacidad[f"horas_{n}_regular"]) and sum(t.extra_max) == a_ms(capacidad[f"horas_{n}_extra_max"])
        for n, t in turnos.items()
    )


def _atender_urgente(
    pedido: urg.Pedido, elegidos: dict[str, Programa], trabajos, taller: Taller, jarabe, verificador, salida, registro
) -> None:
    """Reprograma desde el estado real del miércoles, revisa el resultado y mira con qué jarabe se haría."""
    urgente, base = pedido.trabajo, elegidos[pedido.trabajo.linea]
    tarifa = taller.tarifa[base.linea]
    foto = urg.tomar_foto(base, taller.turnos[base.linea], pedido.llega)
    respuestas = urg.reprogramar(base, foto, urgente, taller)
    elegida, tabla = respuestas.get(urg.OPTIMA), urg.tabla_respuestas(base, respuestas, urgente, tarifa)
    registro.tabla(tabla, salida, "urgente_respuestas")
    registro.tabla(urg.opciones(base, elegida, pedido, taller, jarabe), salida, "urgente_opciones")
    if elegida is None:
        falta = f"quedarían {formato_chileno(tabla['horas_sin_terminar'].min(), 1)} h de {base.linea} sin hacer"
        registro.avisar("el pedido urgente no cabe en la semana", f"{falta}; ver urgente_opciones.csv")
        return
    simples = [(r.atraso_ponderado, r.costo(tarifa)) for r in respuestas.values() if r.completo]
    optima = (elegida.atraso_ponderado - 1e-6, elegida.costo(tarifa) - 1)
    registro.controlar("volver a optimizar no es peor que las respuestas simples", optima <= min(simples))

    programas = [elegida if linea == base.linea else p for linea, p in elegidos.items()]
    con_urgente = {**trabajos, base.linea: [*trabajos[base.linea], urgente]}
    fechas = {urgente.id: (urgente.vence, urgente.peso, urgente.multa_hora)}
    comprobar("programa_con_urgente", programas, con_urgente, taller, verificador, salida, registro, fechas)
    antes = {b for b in base.bloques if b.fin <= pedido.llega}
    texto = f"lo que ya estaba hecho el {texto_reloj(pedido.llega)} no cambia"
    registro.controlar(texto, antes <= set(elegida.bloques), f"{len(antes)} bloques")

    movidos = urg.desplazados(base, elegida)
    registro.tabla(movidos, salida, "urgente_desplazados")
    registro.tabla(tabla_trabajos(programas), salida, "urgente_orden")
    n = int(movidos["Se_movio"].sum())
    conclusion = (
        f"El urgente termina el {texto_reloj(elegida.termino[urgente.id])} y vence el {texto_reloj(urgente.vence)}. "
        f"La interrupción cuesta ${formato_chileno(elegida.costo(tarifa) - base.costo(tarifa))}, "
        f"{f'mueve {n} trabajos' if n else 'no mueve ningún otro trabajo'} y deja {elegida.pedidos_atrasados} pedidos atrasados."
    )
    marca = (pedido.llega, f"{texto_reloj(pedido.llega)}, llega el pedido")
    titulo = "Semana 12 con el pedido urgente del miércoles"
    gantt.dibujar(programas, taller, titulo, conclusion, salida, "fig_gantt_urgente", marca=marca, destacar=urgente.id)
