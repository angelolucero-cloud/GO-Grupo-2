"""Turnos de una línea.

Idea: se trabaja en TIEMPO DE TRABAJO, donde las horas cerradas no existen. Si L1 abre 8 horas al día, el
martes a las 08:00 es la hora 8 de trabajo. Producir es sumar; al final se traduce a día y hora de reloj.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from .trabajos import HORA, a_ms


@dataclass(frozen=True)
class Calendario:
    """Cinco días. 'extra' es cuánto se permite pasar del cierre regular cada día."""

    linea: str
    apertura: int  # hora del día en que abre, en ms
    regular: tuple[int, ...]
    extra_max: tuple[int, ...]
    extra: tuple[int, ...]

    @classmethod
    def desde_config(cls, linea: str, c: dict) -> "Calendario":
        extra = tuple(a_ms(h) for h in c["extra_max"])
        return cls(linea, a_ms(c["abre"]), tuple(a_ms(h) for h in c["regular"]), extra, extra)

    def __post_init__(self):
        acumulado = [0]
        for r, e in zip(self.regular, self.extra):
            acumulado.append(acumulado[-1] + r + e)
        object.__setattr__(self, "acum", tuple(acumulado))

    @property
    def total(self) -> int:
        """Tiempo de trabajo de toda la semana."""
        return self.acum[-1]

    def con_extra(self, total: int) -> "Calendario":
        """Permite 'total' ms extra en la semana, llenando primero los primeros días (así todo termina antes)."""
        extra, queda = [], total
        for tope in self.extra_max:
            extra.append(min(tope, queda))
            queda -= extra[-1]
        return Calendario(self.linea, self.apertura, self.regular, self.extra_max, tuple(extra))

    def con_tope_diario(self, tope: int) -> "Calendario":
        """Permite hasta 'tope' ms extra en CADA día: más holgado que cualquier reparto de ese total."""
        return Calendario(self.linea, self.apertura, self.regular, self.extra_max, tuple(min(e, tope) for e in self.extra_max))

    def abre(self, dia: int) -> int:
        """Hora de reloj en que abre el día (0 = lunes)."""
        return dia * 24 * HORA + self.apertura

    def dia_de_inicio(self, t: int) -> int:
        """Día en que parte algo que comienza en el instante de trabajo t."""
        return bisect_right(self.acum, t) - 1

    def reloj_inicio(self, t: int) -> int:
        d = min(self.dia_de_inicio(t), len(self.regular) - 1)
        return self.abre(d) + t - self.acum[d]

    def reloj_termino(self, t: int) -> int:
        """Si algo termina justo al cierre, termina ese día y no a la mañana siguiente."""
        d = max(bisect_left(self.acum, t) - 1, 0)
        return self.abre(d) + t - self.acum[d]

    def trabajo_hasta(self, instante: int) -> int:
        """Tiempo de trabajo que cabe antes de una hora de reloj. Sirve para traducir las fechas comprometidas."""
        total = 0
        for d in range(len(self.regular)):
            total += min(max(instante - self.abre(d), 0), self.regular[d] + self.extra[d])
        return total

    def acomodar_preparacion(self, t: int, duracion: int) -> int | None:
        """Inicio de una limpieza: no se parte entre dos días. Si no cabe hoy, empieza mañana al abrir."""
        if duracion == 0:
            return t
        d = self.dia_de_inicio(t)
        while d < len(self.regular):
            inicio = max(t, self.acum[d])
            if inicio + duracion <= self.acum[d + 1]:
                return inicio
            d += 1
        return None
