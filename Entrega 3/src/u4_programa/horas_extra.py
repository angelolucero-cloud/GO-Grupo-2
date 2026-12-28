"""Para un orden ya decidido: cuántas horas extra hacen falta y qué días conviene ponerlas.

Una hora extra rinde lo mismo cualquier día, salvo en un caso: cuando permite terminar una limpieza que no cabía antes
del cierre. Ahí evita que la línea quede parada hasta la mañana siguiente. Por eso importa el día, y no solo el total.

El cálculo es exacto. Se mira el orden como un camino (limpiezas y producción, una tras otra) y se avanza día por día
anotando hasta qué punto del camino se puede llegar y cuántas horas extra costó.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..comun.cambios import Cambios
from .calendario import Calendario
from .simulador import Programa, simular
from .trabajos import HORA, Trabajo


@dataclass(frozen=True)
class Tramo:
    """Puntos del camino donde puede terminar un día: de 'desde' a 'hasta'.

    Llegar a 'desde' cuesta 'extra'; cada milisegundo más allá cuesta uno más.
    """

    desde: int
    hasta: int
    extra: int
    antes: "Tramo | None" = None  # tramo del día anterior
    partida: int = 0  # primer punto útil del día anterior: el más barato que cumple las fechas de este día

    def domina(self, otro: "Tramo") -> bool:
        """Llega al menos igual de lejos que el otro, sin costar más."""
        return self.hasta >= otro.hasta and self.extra - self.desde <= otro.extra - otro.desde and self.extra <= otro.extra


def extra_minima(orden: list[Trabajo], cal: Calendario, cambios: Cambios, estado: str | None = None, desde: int = 0) -> Programa:
    """El programa de este orden con las menos horas extra que mantienen el atraso que tendría usando todas las permitidas."""
    completo = simular(orden, cal, cambios, estado, desde)
    if not completo.completo or not orden:
        return completo
    limpiezas, terminos = _camino(orden, cambios, estado)
    largo, hoy, dias = terminos[-1], cal.dia_de_inicio(desde), range(len(cal.regular))
    al_abrir, al_cerrar = _puntos_exigidos(orden, terminos, completo, cal)
    # Lo ya trabajado hoy cuenta como camino recorrido antes del punto cero.
    al_cerrar[hoy] = max(al_cerrar[hoy], 0)
    tramos, finales = [Tramo(cal.acum[hoy] - desde, cal.acum[hoy] - desde, 0)], []
    for d in dias[hoy:]:
        nuevos: list[Tramo] = []
        for s in tramos:
            partida = max(s.desde, al_abrir[d])
            if partida > s.hasta:
                continue
            extra, natural = s.extra + partida - s.desde, partida + cal.regular[d]  # hasta dónde se llega sin horas extra
            tope = s.hasta + cal.regular[d] + cal.extra_max[d]
            if tope >= largo:
                finales.append((extra + max(0, largo - natural), d, s, partida))
            llega = max(natural, al_cerrar[d])
            for inicio, fin in limpiezas:
                if inicio >= tope or llega >= fin:
                    continue
                if llega <= inicio:
                    nuevos.append(Tramo(llega, inicio, extra + llega - natural, s, partida))
                elif natural > inicio >= al_cerrar[d]:  # no cabe: la línea espera hasta mañana
                    nuevos.append(Tramo(inicio, inicio, extra, s, partida))
                llega = fin
            if llega <= min(tope, largo - 1):
                nuevos.append(Tramo(llega, min(tope, largo - 1), extra + llega - natural, s, partida))
        tramos = _sin_dominados(nuevos)
    _, ultimo, tramo, partida = min(finales, key=lambda f: f[:2])
    extra = cal.extra[:hoy] + _repartir(cal, largo, ultimo, tramo, partida)[hoy:]  # los días que ya pasaron no se tocan
    return simular(orden, replace(cal, extra=extra), cambios, estado, desde)


def _sin_dominados(tramos: list[Tramo]) -> list[Tramo]:
    """Saca los tramos que nunca convienen. Si dos son equivalentes, queda el primero."""
    utiles: list[Tramo] = []
    for t in tramos:
        if not any(u.domina(t) for u in utiles):
            utiles = [u for u in utiles if not t.domina(u)] + [t]
    return utiles


def _camino(orden: list[Trabajo], cambios: Cambios, estado: str | None) -> tuple[list[tuple[int, int]], list[int]]:
    """Dónde empieza y termina cada limpieza, y en qué punto queda listo cada trabajo."""
    limpiezas, terminos, punto, anterior = [], [], 0, estado
    for j in orden:
        prep = sum(round(h * HORA) for h in cambios.partes(anterior, j.sku))
        if prep:
            limpiezas.append((punto, punto + prep))
        punto += prep + j.duracion
        terminos.append(punto)
        anterior = j.sku
    return limpiezas, terminos


def _puntos_exigidos(
    orden: list[Trabajo], terminos: list[int], completo: Programa, cal: Calendario
) -> tuple[list[int], list[int]]:
    """Las fechas comprometidas, dichas como puntos del camino que hay que haber pasado al abrir y al cerrar cada día.

    Un pedido que se atrasa aun con todas las horas extra debe terminar igual de pronto: así el atraso no crece.
    """
    dias = len(cal.regular)
    al_abrir, al_cerrar = [-(10**12)] * dias, [-(10**12)] * dias
    for j, punto in zip(orden, terminos):
        if not j.es_pedido:
            continue
        limite = max(j.vence, completo.termino[j.id])
        d = limite // (24 * HORA)
        if d >= dias:
            continue
        queda = limite - cal.abre(d)  # tiempo entre la apertura de ese día y la hora límite
        if queda > 0:
            al_abrir[d] = max(al_abrir[d], punto - queda)
            al_cerrar[d] = max(al_cerrar[d], punto)
        elif d > 0:
            al_cerrar[d - 1] = max(al_cerrar[d - 1], punto)
    return al_abrir, al_cerrar


def _repartir(cal: Calendario, largo: int, ultimo: int, tramo: Tramo, partida: int) -> tuple[int, ...]:
    """Horas extra de cada día, volviendo desde el final. Entre repartos iguales, se prefiere usarlas antes."""
    extra = [0] * len(cal.regular)
    punto = max(partida, min(tramo.hasta, largo - cal.regular[ultimo]))
    extra[ultimo] = max(0, largo - punto - cal.regular[ultimo])
    for d in range(ultimo - 1, -1, -1):
        if tramo.antes is None:
            break
        if punto < tramo.partida + cal.regular[d]:  # ese día una limpieza no cupo y la línea esperó
            punto, tramo = tramo.partida, tramo.antes
            continue
        anterior = max(tramo.partida, min(tramo.antes.hasta, punto - cal.regular[d]))
        extra[d], punto, tramo = punto - anterior - cal.regular[d], anterior, tramo.antes
    return tuple(extra)
