"""Plan corregido: vuelve a resolver el plan con las limpiezas reales y con una semana 12 que se puede programar.

El ciclo que la planta no cerraba:
  1. El plan de 13 semanas se resuelve suponiendo lo que exigió el programa de la semana 12.
  2. Con las cantidades nuevas se programa otra vez la semana 12, pedido por pedido, y el plan paga lo que ESE programa pide.
  3. Si no es lo que se había supuesto, se corrige el supuesto y se vuelve a resolver.
Queda el plan más barato de todas las vueltas, siempre medido con su propio programa. Parte del plan entregado, así que
el corregido nunca puede salir más caro.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ..comun.datos import FAMILIAS, LINEAS
from ..comun.solvers import ResultadoSolver, resolver_highs
from ..u3_plan import traspaso
from ..u3_plan.modelo import Solucion, construir_modelo
from ..u3_plan.parametros import Parametros
from ..u3_plan.rutas import LimpiezasNoCaben, SemanaDeRuta, SemanaProgramada, cambios_de_mezcla
from ..u4_programa.exacto import Optimo
from ..u4_programa.programar import Taller, horas_de_espera
from ..u4_programa.simulador import Programa
from .contabilidad import con_rutas, rutas_reales
from .representacion import PreparacionPorSecuencia, punto_de_partida

Exigencia = dict[str, SemanaProgramada]  # por línea: lo que pide la semana 12 según el producto del lunes


def exigencia_inicial(estado_inicial: pd.DataFrame, semana: int) -> Exigencia:
    """Lee de la etapa 4 lo que exige el programa según el producto con que cada línea amanece el lunes."""
    exigencia, d = {}, estado_inicial[(estado_inicial["estado_inicial"] != "lista") & estado_inicial["se_puede"]]
    for linea in LINEAS:
        por_sku = d[d["linea"] == linea].set_index("estado_inicial")
        horas, pesos = por_sku["horas_que_debe_reservar_el_plan"], por_sku["pesos_que_debe_reservar_el_plan"]
        exigencia[linea] = SemanaProgramada(semana, horas.to_dict(), pesos.to_dict(), por_sku["termina_con"].to_dict())
    return exigencia


def cantidades_de_la_semana(p: Parametros, s: Solucion) -> pd.DataFrame:
    """El programa congelado sin las horas promedio de la Entrega 2, que aquí ya no se usan."""
    return traspaso.congelar_programa(p, s).drop(columns=["Horas_preparacion_supuestas", "Costo_preparacion_supuesto_clp"])


@dataclass(frozen=True)
class PlanProgramado:
    """Un plan con la semana 12 que le corresponde: paga las limpiezas de la matriz y las de SU programa."""

    solucion: Solucion
    rutas: dict[str, list[SemanaDeRuta]]
    exigencia: Exigencia
    cantidades: pd.DataFrame
    taller: Taller  # con el producto que el plan deja en cada línea el lunes de la semana 12
    optimos: dict[str, Optimo]

    def lo_exigido(self, linea: str) -> tuple[float, float, str]:
        return self.taller.lo_que_exige(self.optimos[linea].programa)

    def reserva_justa(self, tolerancia: float) -> bool:
        """¿Las horas que el plan gasta en la semana 12 son las que pide su programa?"""
        semana = self.taller.semana - 1
        return all(abs(self.rutas[n][semana].horas - self.lo_exigido(n)[0]) <= tolerancia for n in LINEAS)


def programar_plan(p: Parametros, s: Solucion, taller: Taller, exigencia: Exigencia) -> PlanProgramado:
    """Programa la semana 12 con las cantidades del plan y cobra en cada semana las limpiezas reales.

    Lo que exige el programa depende del producto con que amanece la línea, y ese producto lo decide el recorrido de las
    otras semanas. Se repite hasta que calzan. Como las cantidades están fijas, cada producto se programa una sola vez.
    Lanza LimpiezasNoCaben si el plan no se puede ejecutar.
    """
    cantidades = cantidades_de_la_semana(p, s)
    trabajos, listos = taller.trabajos(cantidades), {}
    while True:
        rutas = rutas_reales(p, s, taller.cambios, exigencia)
        taller = taller.con(lunes={linea: rutas[linea][taller.semana - 1].viene_de for linea in LINEAS})
        faltan = [(linea, lunes) for linea, lunes in taller.lunes.items() if (linea, lunes) not in listos]
        if not faltan:
            optimos = {linea: listos[linea, lunes] for linea, lunes in taller.lunes.items()}
            return PlanProgramado(con_rutas(s, rutas), rutas, exigencia, cantidades, taller, optimos)
        for linea, lunes in faltan:
            o = listos[linea, lunes] = taller.mejor_programa(linea, trabajos[linea])
            e = exigencia[linea]
            exigencia = {**exigencia, linea: e.con(lunes, *taller.lo_que_exige(o.programa)) if o else e.sin(lunes)}


@dataclass
class CicloCerrado:
    """El plan corregido y cómo se llegó a él."""

    elegido: PlanProgramado
    programas: dict[str, Programa]  # los que se recomiendan para su semana 12
    resultados: list[ResultadoSolver]  # uno por vuelta
    iteraciones: pd.DataFrame

    @property
    def cota(self) -> float:
        """La más prudente de todas las vueltas."""
        return min(r.cota for r in self.resultados)


def cerrar(p: Parametros, entregado: PlanProgramado, cfg: dict) -> CicloCerrado:
    """Da vueltas plan → programa → plan hasta que lo supuesto sea lo exigido, y se queda con el plan más barato."""
    c, solver = cfg["cierre"], cfg["solver"]
    opciones = (cfg["semilla"], solver["brecha_plan_corregido"], solver["limite_tiempo_s"], solver["hilos"])
    elegido, exigencia, filas, resultados = entregado, entregado.exigencia, [], []
    cambios = entregado.taller.cambios
    for n in range(1, c["iteraciones_maximas"] + 1):
        m = construir_modelo(p, PreparacionPorSecuencia(cambios, exigencia), "Plan_corregido")
        try:
            partida = punto_de_partida(m, elegido.solucion, rutas_reales(p, elegido.solucion, cambios, exigencia))
        except LimpiezasNoCaben:  # con lo que ahora se exige, esas cantidades ya no caben: el solver parte de cero
            partida = None
        r = resolver_highs(m.problema, *opciones, partida)
        resultados.append(r)
        try:
            nuevo = programar_plan(p, m.valores(r.valores), entregado.taller, exigencia)
        except LimpiezasNoCaben:  # el plan supuso menos de lo que su programa exige y no tiene arreglo: se descarta
            filas.append({"vuelta": n, "linea": "no cabe", "coinciden": False, "costo_con_su_programa_clp": None})
            break
        contraste = _contrastar(exigencia, nuevo, c["tolerancia_horas"])
        filas += [
            {
                "vuelta": n,
                **f,
                "costo_supuesto_clp": r.objetivo,
                "costo_con_su_programa_clp": nuevo.solucion.total,
                "cota_clp": r.cota,
            }
            for f in contraste
        ]
        if nuevo.solucion.total < elegido.solucion.total:
            elegido = nuevo
        if all(f["coinciden"] for f in contraste):
            break
        exigencia = nuevo.exigencia
    iteraciones = pd.DataFrame(filas)
    iteraciones["elegido"] = (iteraciones["costo_con_su_programa_clp"].astype(float) - elegido.solucion.total).abs() < 1
    return CicloCerrado(elegido, recomendar(elegido), resultados, iteraciones)


def _contrastar(supuesta: Exigencia, plan: PlanProgramado, tolerancia: float) -> list[dict]:
    """Por línea: lo que el modelo había supuesto para la semana 12 contra lo que exige el programa."""
    filas = []
    for linea, o in plan.optimos.items():
        (horas, pesos, viernes), lunes, e = plan.lo_exigido(linea), plan.taller.lunes[linea], supuesta[linea]
        antes = e.horas.get(lunes), e.pesos.get(lunes), e.termina.get(lunes)
        iguales = (
            antes[0] is not None and abs(antes[0] - horas) <= tolerancia and abs(antes[1] - pesos) < 1 and antes[2] == viernes
        )
        filas.append(
            {
                "linea": linea,
                "amanece_en": lunes,
                "horas_supuestas": antes[0],
                "horas_exigidas": horas,
                "de_ellas_esperando": horas_de_espera(o.programa),
                "pesos_supuestos": antes[1],
                "pesos_exigidos": pesos,
                "termina_en": viernes,
                "coinciden": iguales,
                "pedidos_atrasados": o.programa.pedidos_atrasados,
                "costo_programa_clp": o.costo,
                "cota_programa_clp": o.cota,
            }
        )
    return filas


def recomendar(plan: PlanProgramado) -> dict[str, Programa]:
    """Entre los programas de igual costo, el más holgado. Si eso cambia lo que el plan reservó, queda el original."""
    trabajos, programas = plan.taller.trabajos(plan.cantidades), {}
    for linea, o in plan.optimos.items():
        holgado = plan.taller.desempatar(linea, trabajos[linea], o)
        (h1, c1, v1), (h2, c2, v2) = plan.taller.lo_que_exige(holgado), plan.lo_exigido(linea)
        programas[linea] = holgado if abs(h1 - h2) < 1e-6 and abs(c1 - c2) < 1 and v1 == v2 else o.programa
    return programas


def revisar_rutas(p: Parametros, s: Solucion, cambios, exigencia: Exigencia) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Recalcula las limpiezas del plan corregido desde el orden de cada semana, sin usar las variables del modelo.

    Devuelve la tabla de limpiezas por máquina y semana, y las revisiones de coherencia.
    """
    continua, contiene = (
        "Cada semana parte con el producto que dejó la anterior",
        "Todo lo que se produce está en el orden de su semana",
    )
    filas, problemas = [], {continua: [], contiene: []}
    for maquina, ruta in s.rutas.items():
        horas, pesos = cambios_de_mezcla(p) if maquina == "mezcla" else cambios.matrices(p.de_linea(maquina))
        cantidad, productos = (s.V, FAMILIAS) if maquina == "mezcla" else (s.x, p.de_linea(maquina))
        anterior, fija = None, exigencia.get(maquina)
        for t in p.semanas:
            orden, activos = ruta[t], {a for a in productos if cantidad[a, t] > 1e-3}
            if anterior and orden[0] != anterior:
                problemas[continua].append(f"{maquina} semana {t}")
            if fija and t == fija.semana:
                h, c, texto = fija.horas[orden[0]], fija.pesos[orden[0]], "según el programa detallado"
            else:
                pares, texto = list(zip(orden, orden[1:])), " → ".join(orden)
                h, c = sum(horas[q] for q in pares), sum(pesos[q] for q in pares)
                if not activos <= set(orden):
                    problemas[contiene].append(f"{maquina} semana {t}: {activos - set(orden)}")
            filas.append(
                {
                    "maquina": maquina,
                    "semana": t,
                    "viene_de": orden[0],
                    "orden": texto,
                    "queda_en": orden[-1],
                    "produce": ", ".join(a for a in productos if a in activos) or "nada",
                    "horas_limpieza": h,
                    "costo_limpieza_clp": c,
                }
            )
            anterior = orden[-1]
    revisiones = pd.DataFrame([{"restriccion": n, "cumple": not v, "detalle": "; ".join(v)} for n, v in problemas.items()])
    return pd.DataFrame(filas), revisiones
