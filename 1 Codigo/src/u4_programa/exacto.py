"""Método exacto por línea: programación dinámica sobre subconjuntos (la idea de Held y Karp).

Para cada conjunto de trabajos ya hechos y cada último producto, lo único que importa del pasado es a qué hora
se terminó, cuánto atraso se lleva y cuánto se ha gastado en limpiezas. Se guardan solo las combinaciones que no
son peores que otra en las tres cosas.

Orden de objetivos: 1) menor ∑w_j·T_j; 2) menor costo de limpiezas y horas extra. Junto con el programa se entrega una
cota: si el costo es igual a la cota, está demostrado que no existe otro mejor.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, replace

import pandas as pd

from ..comun.cambios import Cambios
from .busqueda_local import pulir
from .calendario import Calendario
from .horas_extra import extra_minima
from .simulador import Programa, simular
from .trabajos import HORA, Trabajo

MINUTO = 60_000
MAXIMO_DE_BUSQUEDAS = 40  # para que una semana difícil no demore minutos; pasado el tope, la cota queda más floja pero vale igual


def mejor_secuencia(
    trabajos: list[Trabajo],
    cal: Calendario,
    cambios: Cambios,
    estado: str | None = None,
    desde: int = 0,
    tope_atraso: float = 0.0,
) -> list[Trabajo] | None:
    """Secuencia que minimiza (∑w·T, costo de preparación) para un calendario dado.

    'tope_atraso' (en horas ponderadas) poda: no se siguen caminos con más atraso que ese. Con 0 busca solo
    programas sin ningún atraso. Devuelve None si no existe ninguno que termine todo dentro de la semana.
    """
    n, acum, total = len(trabajos), cal.acum, cal.total
    skus = sorted({j.sku for j in trabajos} | ({estado} if estado else set()))
    s_h = {(a, b): round(cambios.horas(a, b) * HORA) for a in [None, *skus] for b in skus}
    s_c = {(a, b): cambios.costo(a, b) for a in [None, *skus] for b in skus}
    # Hasta qué instante de trabajo se llega a tiempo a cada fecha comprometida.
    limite = [cal.trabajo_hasta(j.vence) if j.es_pedido else total for j in trabajos]
    tope = tope_atraso * HORA + 1e-6

    def atraso(i: int, t: int) -> float:
        if t <= limite[i]:
            return 0.0
        d = bisect_left(acum, t) - 1
        return trabajos[i].peso * (cal.abre(d) + t - acum[d] - trabajos[i].vence)

    # etiqueta = (término, atraso, costo, trabajo, etiqueta anterior)
    capa = {0: {estado: [(desde, 0.0, 0.0, -1, None)]}}
    for _ in range(n):
        nueva: dict[int, dict] = {}
        for hechos, por_sku in capa.items():
            for i in range(n):
                if hechos >> i & 1:
                    continue
                sku, dura, destino = trabajos[i].sku, trabajos[i].duracion, None
                for anterior, etiquetas in por_sku.items():
                    prep, costo = s_h[anterior, sku], s_c[anterior, sku]
                    for et in etiquetas:
                        t = et[0]
                        if prep:  # la limpieza no se parte entre dos días
                            d = bisect_right(acum, t)
                            if d >= len(acum):
                                continue
                            if t + prep > acum[d]:
                                t = acum[d]
                                if d + 1 >= len(acum) or t + prep > acum[d + 1]:
                                    continue
                            t += prep
                        t += dura
                        if t > total:
                            continue
                        w = et[1] + (0.0 if t <= limite[i] else atraso(i, t))
                        if w > tope:
                            continue
                        if destino is None:
                            destino = nueva.setdefault(hechos | 1 << i, {}).setdefault(sku, [])
                        _guardar(destino, (t, w, et[2] + costo, i, et))
        capa = nueva
        if not capa:
            return None
    finales = [et for por_sku in capa.values() for etiquetas in por_sku.values() for et in etiquetas]
    if not finales:
        return None
    et = min(finales, key=lambda e: (e[1], e[2], e[0]))
    orden = []
    while et[4] is not None:
        orden.append(trabajos[et[3]])
        et = et[4]
    return orden[::-1]


def _guardar(lista: list, nueva: tuple) -> None:
    """Agrega la etiqueta solo si ninguna la supera en todo, y saca las que ella supera."""
    t, w, c = nueva[:3]
    for e in lista:
        if e[0] <= t and e[1] <= w and e[2] <= c:
            return
    lista[:] = [e for e in lista if not (t <= e[0] and w <= e[1] and c <= e[2])]
    lista.append(nueva)


@dataclass
class Optimo:
    """Mejor programa de la línea y la demostración de que no hay otro mejor."""

    programa: Programa
    costo: float  # preparación + horas extra, en CLP
    cota: float  # ningún programa con el mismo ∑w·T puede costar menos que esto
    pruebas: int  # cuántas veces se corrió la programación dinámica

    @property
    def demostrado(self) -> bool:
        return self.costo - self.cota < 1.0


def tabla_optimos(optimos: dict[str, Optimo]) -> pd.DataFrame:
    """Costo de cada programa contra su cota: si son iguales, está demostrado que no hay otro más barato."""
    return pd.DataFrame(
        [
            {
                "linea": linea,
                "atraso_ponderado_h": o.programa.atraso_ponderado,
                "costo_clp": o.costo,
                "cota_clp": o.cota,
                "demostrado": o.demostrado,
                "busquedas": o.pruebas,
            }
            for linea, o in optimos.items()
        ]
    )


def optimizar(
    trabajos: list[Trabajo],
    cal: Calendario,
    cambios: Cambios,
    tarifa_extra: float,
    estado: str | None = None,
    desde: int = 0,
    tope_atraso: float = 0.0,
) -> Optimo | None:
    """Menor ∑w·T y, con ese atraso, menor costo de preparación más horas extra. Devuelve también una cota.

    Cómo se demuestra que es el mejor. Sea P(E) la preparación más barata cuando cada día se puede trabajar hasta E
    horas extra. Un programa que usa en total entre A y B horas extra tiene cada día B o menos, así que cuesta al menos
    P(B) + tarifa·A. Si eso ya iguala al mejor programa encontrado, en ese tramo no hay nada mejor. Si no, el tramo se
    parte por la mitad y se mira cada parte.
    """
    pruebas, mejor, vistos = 0, None, set()

    def variable(p: Programa) -> float:
        return p.costo_preparacion + p.horas_extra * tarifa_extra

    def clave(p: Programa) -> tuple:
        return round(p.atraso_ponderado, 6), round(variable(p))

    def evaluar(orden: list[Trabajo]) -> Programa:
        return extra_minima(orden, cal, cambios, estado, desde)

    def buscar(c: Calendario, tope: float) -> Programa | None:
        """Preparación más barata en el calendario c. De paso, prueba ese orden (y sus vecinos) con las horas extra justas."""
        nonlocal pruebas, mejor
        pruebas += 1
        orden = mejor_secuencia(trabajos, c, cambios, estado, desde, tope)
        if orden is None:
            return None
        ids = tuple(j.id for j in orden)
        if ids not in vistos:
            vistos.add(ids)
            real = evaluar(orden)
            if real.completo:
                real = pulir(real, evaluar, clave)
                mejor = real if mejor is None or clave(real) < clave(mejor) else mejor
        return simular(orden, c, cambios, estado, desde)

    def cota_del_tramo(a: int, b: int) -> float:
        relajado = buscar(cal.con_tope_diario(b), atraso)
        if relajado is None:
            return float("inf")  # con tan pocas horas extra no se puede
        valor = relajado.costo_preparacion + a / HORA * tarifa_extra
        if valor >= variable(mejor) - 1 or b - a <= MINUTO or pruebas >= MAXIMO_DE_BUSQUEDAS:
            return valor
        medio = (a + b) // 2
        return min(cota_del_tramo(a, medio), cota_del_tramo(medio, b))

    con_todo = buscar(cal, 0.0) or (buscar(cal, tope_atraso) if tope_atraso > 0 else None)
    if con_todo is None:
        return None
    atraso, prep_minima = con_todo.atraso_ponderado, con_todo.costo_preparacion
    buscar(cal.con_extra(0), atraso)  # ¿y sin ninguna hora extra?
    # Horas extra inevitables: el trabajo más la preparación más corta posible no caben en las horas regulares.
    hoy = cal.dia_de_inicio(desde)
    regulares = sum(cal.regular[hoy + 1 :]) + max(0, cal.regular[hoy] - (desde - cal.acum[hoy]))
    prep_h = prep_minima / cambios.mayor_costo_por_hora([j.sku for j in trabajos])  # con esos pesos, al menos estas horas
    piso = max(0, round(sum(j.duracion for j in trabajos) + prep_h * HORA) - regulares)
    # Con más horas extra que estas, ni la preparación más barata compensa.
    techo = round((variable(mejor) - prep_minima) / tarifa_extra * HORA)
    cota = prep_minima + piso / HORA * tarifa_extra
    if techo > piso + HORA // 1000:
        cota = max(cota, min(cota_del_tramo(piso, techo), variable(mejor)))
    else:
        cota = min(max(cota, variable(mejor) - 1e-3), variable(mejor))
    return Optimo(mejor, variable(mejor), cota, pruebas)


def con_mas_holgura(
    trabajos: list[Trabajo], optimo: Optimo, cambios: Cambios, estado: str | None = None, desde: int = 0
) -> Programa:
    """Entre los programas que cuestan lo mismo, el que deja más lejos de su fecha al pedido más apretado.

    Se adelantan todas las fechas en h horas y se busca la mayor h con la que todavía existe un programa sin atrasos
    y con la misma preparación. Solo tiene sentido si el óptimo no tiene atrasos.
    """
    mejor = optimo.programa
    if mejor.atraso_ponderado > 0:
        return mejor
    por_id, bajo, alto = {j.id: j for j in trabajos}, 0, 120 * HORA
    while alto - bajo > MINUTO:
        medio = (bajo + alto) // 2
        adelantados = [replace(j, vence=j.vence - medio) if j.es_pedido else j for j in trabajos]
        orden = mejor_secuencia(adelantados, mejor.calendario, cambios, estado, desde)
        programa = orden and simular([por_id[j.id] for j in orden], mejor.calendario, cambios, estado, desde)
        if programa and programa.costo_preparacion <= mejor.costo_preparacion + 1e-6:
            mejor, bajo = programa, medio
        else:
            alto = medio
    return mejor
