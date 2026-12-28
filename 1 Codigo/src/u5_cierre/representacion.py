"""Preparaciones que dependen del orden, dentro del plan de 13 semanas.

La Entrega 2 cobraba un tiempo promedio por SKU. Aquí cada máquina tiene un ESTADO (el último producto que pasó por
ella) y paga la limpieza real de cada cambio, tomada de la matriz asimétrica. El estado se arrastra de una semana a la
otra, así que las limpiezas entre semanas quedan contadas de forma explícita.

En la literatura es el problema de lotes con capacidad y preparación dependiente de la secuencia (CLSD).
"""

from __future__ import annotations

from itertools import combinations, permutations

import pulp

from ..comun.cambios import Cambios
from ..comun.datos import FAMILIAS, LINEAS
from ..u3_plan.modelo import ModeloPlan, Solucion
from ..u3_plan.rutas import SemanaDeRuta, SemanaProgramada, cambios_de_mezcla


class RutaDeMaquina:
    """El recorrido de una máquina en cada semana: producto heredado, cambios y producto con que termina.

    w[a, t] = 1 si la máquina termina la semana t en el producto a.   q[a, b, t] = 1 si en la semana t cambia de a a b.
    El estado antes de la semana 1 queda libre, porque el caso no lo entrega.
    """

    def __init__(
        self,
        modelo: pulp.LpProblem,
        nombre: str,
        estados: list[str],
        horas: dict,
        pesos: dict,
        semanas: list[int],
        programada: SemanaProgramada | None = None,
    ):
        self.nombre, self.estados, self.semanas, self.h, self.k, self.fija = nombre, estados, semanas, horas, pesos, programada
        libres = [t for t in semanas if not programada or t != programada.semana]
        self.q = {
            (a, b, t): pulp.LpVariable(f"cambio_{nombre}_{a}_{b}_{t}", cat="Binary")
            for a, b in permutations(estados, 2)
            for t in libres
        }
        self.w = {(a, t): pulp.LpVariable(f"estado_{nombre}_{a}_{t}", cat="Binary") for a in estados for t in [0, *semanas]}
        for t in [0, *semanas]:
            modelo += pulp.lpSum(self.w[a, t] for a in estados) == 1, f"un_estado_{nombre}_{t}"
        for t in libres:
            for a in estados:
                # Lo que llega a un producto sale de él, o la semana termina ahí.
                salidas = pulp.lpSum(self.q[a, b, t] for b in estados if b != a)
                modelo += self.w[a, t - 1] + self.entradas(a, t) == self.w[a, t] + salidas, f"flujo_{nombre}_{a}_{t}"
                # Se entra una vez a cada producto, o dos si es donde termina la semana (se vuelve a él para dejarlo listo).
                modelo += self.entradas(a, t) <= 1 + self.w[a, t], f"una_entrada_{nombre}_{a}_{t}"
            self._sin_vueltas_sueltas(modelo, t)
        if programada:
            self._usar_programa_detallado(modelo, programada)

    def _sin_vueltas_sueltas(self, modelo: pulp.LpProblem, t: int) -> None:
        """Para pasar por un grupo de productos hay que haber amanecido en él o llegar desde afuera.

        Sin esto el modelo podría inventar un ciclo A → B → A que no se conecta con el producto que está en la máquina. El
        término w no abre ninguna puerta: por el flujo, un ciclo suelto nunca puede contener el producto donde termina la semana.
        """
        for tamano in range(2, len(self.estados)):
            for grupo in combinations(self.estados, tamano):
                afuera = [c for c in self.estados if c not in grupo]
                llega = pulp.lpSum(self.q[c, a, t] for c in afuera for a in grupo) + pulp.lpSum(self.w[a, t - 1] for a in grupo)
                for a in grupo:
                    modelo += self.entradas(a, t) <= llega + self.w[a, t], f"grupo_{self.nombre}_{'_'.join(grupo)}_{a}_{t}"

    def _usar_programa_detallado(self, modelo: pulp.LpProblem, programada: SemanaProgramada) -> None:
        """La semana focal no elige orden: toma el que ya calculó el programa, según el producto del lunes."""
        t = programada.semana
        for a in self.estados:
            if a not in programada.horas:
                modelo += self.w[a, t - 1] == 0, f"lunes_imposible_{self.nombre}_{a}"
        for b in self.estados:
            llegan = [a for a in programada.termina if programada.termina[a] == b]
            modelo += self.w[b, t] == pulp.lpSum(self.w[a, t - 1] for a in llegan), f"viernes_{self.nombre}_{b}"

    def entradas(self, a: str, t: int):
        return pulp.lpSum(self.q[b, a, t] for b in self.estados if b != a)

    def disponible(self, a: str, t: int):
        """Al menos 1 si en la semana t la máquina está preparada para a: venía así o se limpió para eso."""
        if self.fija and t == self.fija.semana:
            return 1  # el programa detallado pasa por todos los productos que tienen pedidos
        return self.w[a, t - 1] + self.entradas(a, t)

    def horas(self, t: int):
        if self.fija and t == self.fija.semana:
            return pulp.lpSum(h * self.w[a, t - 1] for a, h in self.fija.horas.items())
        return pulp.lpSum(h * self.q[a, b, t] for (a, b), h in self.h.items())

    def costo(self):
        total = pulp.lpSum(self.k[a, b] * q for (a, b, _), q in self.q.items())
        if self.fija:
            total += pulp.lpSum(k * self.w[a, self.fija.semana - 1] for a, k in self.fija.pesos.items())
        return total

    def leer(self, solucion: dict) -> dict[int, list[str]]:
        """Orden de productos de cada semana, partiendo por el heredado."""
        recorrido = {}
        for t in self.semanas:
            inicio = self.estado(solucion, t - 1)
            if self.fija and t == self.fija.semana:
                recorrido[t] = [inicio, self.fija.termina[inicio]]
                continue
            cambios = [(a, b) for a, b in permutations(self.estados, 2) if solucion[self.q[a, b, t].name] > 0.5]
            recorrido[t] = recorrer(inicio, cambios)
        return recorrido

    def estado(self, solucion: dict, t: int) -> str:
        return max(self.estados, key=lambda a: solucion[self.w[a, t].name])

    def valores_desde(self, ruta: list[SemanaDeRuta]) -> dict[str, float]:
        """Las variables de esta máquina para un recorrido ya conocido."""
        valores = {v.name: 0.0 for v in (*self.q.values(), *self.w.values())}
        valores[self.w[ruta[0].viene_de, 0].name] = 1.0
        for s in ruta:
            valores[self.w[s.queda_en, s.semana].name] = 1.0
            if self.fija and s.semana == self.fija.semana:
                continue
            paradas = [s.viene_de, *s.orden, s.queda_en]
            for a, b in zip(paradas, paradas[1:]):
                if a != b:
                    valores[self.q[a, b, s.semana].name] = 1.0
        return valores


def recorrer(inicio: str, cambios: list[tuple[str, str]]) -> list[str]:
    """Ordena los cambios de una semana en un solo recorrido que parte de 'inicio' y usa cada uno una vez.

    Es un camino de Euler (algoritmo de Hierholzer). Hace falta porque la línea puede volver al producto que heredó.
    """
    salen: dict[str, list[str]] = {}
    for a, b in sorted(cambios, reverse=True):
        salen.setdefault(a, []).append(b)
    pila, camino = [inicio], []
    while pila:
        if salen.get(pila[-1]):
            pila.append(salen[pila[-1]].pop())
        else:
            camino.append(pila.pop())
    camino.reverse()
    assert sorted(zip(camino, camino[1:])) == sorted(cambios), f"Cambios sin conectar con {inicio}: {cambios}"
    return camino


class PreparacionPorSecuencia:
    """Reemplaza el promedio de la Entrega 2 por la matriz de limpiezas, en L1, L2 y la mezcladora."""

    def __init__(self, cambios: Cambios, programadas: dict[str, SemanaProgramada] | None = None):
        """'programadas': por línea, lo que exige la semana que ya tiene programa detallado."""
        self.cambios, self.programadas = cambios, programadas or {}

    def preparar(self, modelo: pulp.LpProblem, v: dict, p) -> None:
        self.rutas = {}
        for linea in LINEAS:
            horas, pesos = self.cambios.matrices(p.de_linea(linea))
            ruta = self.rutas[linea] = RutaDeMaquina(
                modelo, linea, p.de_linea(linea), horas, pesos, p.semanas, self.programadas.get(linea)
            )
            for i in p.de_linea(linea):
                for t in p.semanas:
                    modelo += v["y"][i, t] <= ruta.disponible(i, t), f"solo_si_preparada_{linea}_{i}_{t}"
        ruta = self.rutas["mezcla"] = RutaDeMaquina(modelo, "mezcla", list(FAMILIAS), *cambios_de_mezcla(p), p.semanas)
        for f in FAMILIAS:
            for t in p.semanas:
                modelo += v["z"][f, t] <= ruta.disponible(f, t), f"solo_si_preparada_mezcla_{f}_{t}"

    def horas(self, recurso: str, t: int):
        return self.rutas[recurso].horas(t)

    def costo_envasado(self):
        return pulp.lpSum(self.rutas[linea].costo() for linea in LINEAS)

    def costo_mezcla(self):
        return self.rutas["mezcla"].costo()

    def leer(self, solucion: dict) -> dict:
        return {maquina: ruta.leer(solucion) for maquina, ruta in self.rutas.items()}


def punto_de_partida(m: ModeloPlan, s: Solucion, rutas: dict[str, list[SemanaDeRuta]]) -> dict[str, float]:
    """Traduce un plan conocido (cantidades y recorridos) a valores de este modelo, para que el solver parta de él.

    Así el plan corregido nunca puede salir peor que el que se le entrega.
    """
    valores = {}
    for variables, conocidos in ((m.x, s.x), (m.I, s.I), (m.B, s.B), (m.u, s.u), (m.y, s.y), (m.z, s.z), (m.V, s.V), (m.J, s.J)):
        valores.update({v.name: float(conocidos[k]) for k, v in variables.items()})
    for maquina, ruta in rutas.items():
        valores.update(m.preparacion.rutas[maquina].valores_desde(ruta))
        valores.update({m.extra[maquina, w.semana].name: w.extra for w in ruta})
    return valores
