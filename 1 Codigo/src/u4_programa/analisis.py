"""Tablas que salen del programa: comparación de métodos, horas que exige, campaña natural y qué tan firme es."""

from __future__ import annotations

from dataclasses import replace
from itertools import permutations

import pandas as pd

from ..comun.cambios import Cambios
from ..comun.datos import FAMILIAS, LINEAS
from .programar import Taller
from .simulador import CIP, FORMATO, Programa, preparacion_de_la_secuencia, simular
from .trabajos import HORA, Trabajo, texto_reloj

SE_SUMAN = (
    "atraso_ponderado",
    "multas_clp",
    "pedidos_atrasados",
    "trabajos_sin_terminar",
    "horas_sin_terminar",
    "preparacion_h",
    "costo_preparacion_clp",
    "extra_h",
    "costo_extra_clp",
)


def comparar(evaluados: dict[str, dict[str, Programa]], taller: Taller) -> pd.DataFrame:
    """Mismos indicadores para todos los métodos, por línea y para la planta. evaluados: método -> línea -> programa."""
    filas = []
    for metodo, por_linea in evaluados.items():
        propias = []
        for linea, p in por_linea.items():
            horas, costo_prep = preparacion_de_la_secuencia(p.orden, taller.cambios, taller.lunes[linea])
            propias.append(
                {
                    "metodo": metodo,
                    "linea": linea,
                    "atraso_ponderado": p.atraso_ponderado,
                    "multas_clp": p.multas,
                    "pedidos_atrasados": p.pedidos_atrasados,
                    "cmax_h": p.cmax / HORA,
                    "cmax": texto_reloj(p.cmax),
                    "trabajos_sin_terminar": len(p.pendiente),
                    "horas_sin_terminar": sum(p.pendiente.values()) / HORA,
                    "preparacion_h": horas,
                    "costo_preparacion_clp": costo_prep,
                    "extra_h": p.horas_extra,
                    "costo_extra_clp": p.horas_extra * taller.tarifa[linea],
                    "holgura_minima_h": p.holgura_minima,
                }
            )
        ultimo = max(propias, key=lambda f: f["cmax_h"])
        planta = {"metodo": metodo, "linea": "Planta", **{k: sum(f[k] for f in propias) for k in SE_SUMAN}}
        planta |= {
            "cmax_h": ultimo["cmax_h"],
            "cmax": ultimo["cmax"],
            "holgura_minima_h": min(f["holgura_minima_h"] for f in propias),
        }
        filas += [*propias, planta]
    t = pd.DataFrame(filas)
    t["costo_clp"] = t["costo_preparacion_clp"] + t["costo_extra_clp"] + t["multas_clp"]
    t["se_termina"] = t["trabajos_sin_terminar"] == 0
    return t


def preparacion_requerida(congelado: pd.DataFrame, evaluados: dict[str, dict[str, Programa]], taller: Taller) -> pd.DataFrame:
    """Lo que supuso el plan contra lo que exige el programa, por línea. Es el dato que cierra el ciclo."""
    filas = []
    for linea, p in evaluados["Exacto"].items():
        del_plan = congelado[congelado["Linea"] == linea]
        supuesta_h, supuesta_clp = del_plan["Horas_preparacion_supuestas"].sum(), del_plan["Costo_preparacion_supuesto_clp"].sum()
        edd_h, edd_clp = preparacion_de_la_secuencia(evaluados["EDD"][linea].orden, taller.cambios, taller.lunes[linea])
        filas.append(
            {
                "linea": linea,
                "supuesta_h": supuesta_h,
                "requerida_h": p.horas_preparacion,
                "requerida_cip_h": p.horas(CIP),
                "requerida_formato_h": p.horas(FORMATO),
                "brecha_h": supuesta_h - p.horas_preparacion,
                "por_fecha_h": edd_h,
                "supuesta_clp": supuesta_clp,
                "requerida_clp": p.costo_preparacion,
                "por_fecha_clp": edd_clp,
                "sku_activos": len(del_plan),
            }
        )
    return pd.DataFrame(filas)


def campana_natural(cambios: Cambios) -> pd.DataFrame:
    """Costo de pasar por las tres familias en cada orden, y de volver a la primera para repetir la semana siguiente."""
    filas = []
    for o in permutations(FAMILIAS):
        ida, vuelta = sum(cambios.cip_h[a, b] for a, b in zip(o, o[1:])), cambios.cip_h[o[-1], o[0]]
        filas.append(
            {
                "orden": " → ".join(o),
                "limpieza_ida_h": ida,
                "ida_clp": ida * cambios.costo_cip_hora,
                "limpieza_ciclo_h": ida + vuelta,
                "ciclo_clp": (ida + vuelta) * cambios.costo_cip_hora,
            }
        )
    return pd.DataFrame(filas).sort_values(["limpieza_ida_h", "limpieza_ciclo_h"]).reset_index(drop=True)


def segun_el_lunes(trabajos: dict[str, list[Trabajo]], taller: Taller) -> pd.DataFrame:
    """El mejor programa según el producto con que amanece la línea, y si además se cobrara el formato junto con el CIP.

    Las tres últimas columnas son las que lee la etapa 5: cuánto debe reservar el plan en cada caso.
    """
    filas = []
    for linea in LINEAS:
        productos = sorted({j.sku for j in trabajos[linea]})
        lista = taller.con(lunes={linea: None})
        casos = [("línea lista para el primer trabajo", lista)]
        casos += [(f"la línea quedó en {s}", taller.con(lunes={linea: s})) for s in productos]
        if linea != "L1" and not taller.cambios.formato_con_cip:  # L1 tiene un solo formato
            casos.append(("cobrando también el formato al cambiar de familia", lista.con(cambios=taller.estrictos)))
        for caso, este in casos:
            o = este.mejor_programa(linea, trabajos[linea])
            fila = {"linea": linea, "caso": caso, "estado_inicial": este.lunes[linea] or "lista", "se_puede": o is not None}
            if o:
                p = o.programa
                horas, pesos, viernes = este.lo_que_exige(p)
                fila |= {
                    "atraso_ponderado": p.atraso_ponderado,
                    "multas_clp": p.multas,
                    "preparacion_h": p.horas_preparacion,
                    "costo_preparacion_clp": p.costo_preparacion,
                    "extra_h": p.horas_extra,
                    "costo_clp": p.costo(este.tarifa[linea]),
                    "cota_clp": o.cota + p.multas,
                    "cmax": texto_reloj(p.cmax),
                    "horas_que_debe_reservar_el_plan": horas,
                    "pesos_que_debe_reservar_el_plan": pesos,
                    "termina_con": viernes,
                }
            filas.append(fila)
    return pd.DataFrame(filas)


def robustez(programas: dict[str, Programa], taller: Taller) -> pd.DataFrame:
    """¿Cuánto pueden alargarse los tiempos de producción antes de atrasar un pedido o no terminar la semana?"""

    def aguanta(p: Programa, turno, factor: float) -> bool:
        alargado = [replace(j, duracion=round(j.duracion * factor)) for j in p.orden]
        q = simular(alargado, turno, taller.cambios, taller.lunes[p.linea])
        return q.completo and q.pedidos_atrasados == 0

    filas = []
    for linea, p in programas.items():
        libres = (taller.turnos[linea].total - sum(j.duracion for j in p.orden)) / HORA - p.horas_preparacion
        apretado = min((j for j in p.orden if j.es_pedido), key=lambda j: j.vence - p.termino[j.id])
        opciones = {"con los turnos del programa": p.calendario, "usando todo el turno extra permitido": taller.turnos[linea]}
        for nombre, turno in opciones.items():
            bajo, alto = 1.0, 2.0
            while alto - bajo > 1e-5:
                medio = (bajo + alto) / 2
                bajo, alto = (medio, alto) if aguanta(p, turno, medio) else (bajo, medio)
            filas.append(
                {
                    "linea": linea,
                    "turnos": nombre,
                    "alargue_maximo_pct": 100 * (bajo - 1),
                    "pedido_mas_apretado": apretado.id,
                    "holgura_minima_h": p.holgura_minima,
                    "horas_libres_de_la_semana": libres,
                }
            )
    return pd.DataFrame(filas)
