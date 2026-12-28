"""Ejecuta una secuencia en el calendario y mide qué pasa: términos, atrasos, limpiezas y horas extra."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from ..comun.cambios import Cambios
from .calendario import Calendario
from .trabajos import HORA, Trabajo, texto_reloj

CIP, FORMATO, PRODUCCION = "Limpieza CIP", "Cambio de formato", "Producción"


@dataclass(frozen=True)
class Bloque:
    """Un tramo continuo en la carta Gantt, en hora de reloj."""

    linea: str
    trabajo: str
    sku: str
    actividad: str
    inicio: int
    fin: int


@dataclass
class Programa:
    """Resultado de simular una secuencia en una línea."""

    linea: str
    orden: list[Trabajo]
    calendario: Calendario
    estado_inicial: str | None
    desde: int = 0  # instante de trabajo en que parte
    bloques: list[Bloque] = field(default_factory=list)
    termino: dict = field(default_factory=dict)  # trabajo -> ms de reloj, o None si no alcanzó
    pendiente: dict = field(default_factory=dict)  # trabajo -> ms de producción que no cupo
    costo_preparacion: float = 0.0
    cambios: Cambios | None = None  # reglas de preparación con que se simuló

    def horas(self, actividad: str) -> float:
        return sum(b.fin - b.inicio for b in self.bloques if b.actividad == actividad) / HORA

    @property
    def horas_preparacion(self) -> float:
        return self.horas(CIP) + self.horas(FORMATO)

    @property
    def completo(self) -> bool:
        return not self.pendiente

    def atraso(self, j: Trabajo) -> float:
        """T_j en horas de reloj."""
        fin = self.termino.get(j.id)
        return max(0, fin - j.vence) / HORA if j.es_pedido and fin is not None else 0.0

    @property
    def atraso_ponderado(self) -> float:
        """∑ w_j·T_j de los pedidos terminados."""
        return sum(j.peso * self.atraso(j) for j in self.orden)

    @property
    def multas(self) -> float:
        return sum(j.multa_hora * self.atraso(j) for j in self.orden)

    @property
    def pedidos_atrasados(self) -> int:
        return sum(self.atraso(j) > 0 or (j.es_pedido and self.termino[j.id] is None) for j in self.orden)

    @property
    def cmax(self) -> int:
        return max((b.fin for b in self.bloques), default=0)

    @property
    def extra(self) -> list[int]:
        """Minutos trabajados después del cierre regular, por día (en ms)."""
        c = self.calendario
        usados = []
        for d in range(len(c.regular)):
            cierre = c.abre(d) + c.regular[d]
            usados.append(max((b.fin - cierre for b in self.bloques if cierre < b.fin <= cierre + c.extra_max[d]), default=0))
        return usados

    @property
    def holgura_minima(self) -> float:
        """Horas de reloj que le sobran al pedido más apretado."""
        return (
            min((j.vence - self.termino[j.id] for j in self.orden if j.es_pedido and self.termino[j.id] is not None), default=0)
            / HORA
        )

    @property
    def horas_extra(self) -> float:
        return sum(self.extra) / HORA

    def costo(self, tarifa_extra: float) -> float:
        """Lo que la secuencia hace variar: limpiezas, cambios de formato, horas extra y multas."""
        return self.costo_preparacion + self.horas_extra * tarifa_extra + self.multas


def preparacion_de_la_secuencia(orden: list[Trabajo], cambios: Cambios, estado: str | None = None) -> tuple[float, float]:
    """Horas y pesos de preparación que exige el orden completo, aunque no alcance a terminarse en la semana."""
    pares = list(zip([estado, *(j.sku for j in orden)], (j.sku for j in orden)))
    return sum(cambios.horas(*p) for p in pares), sum(cambios.costo(*p) for p in pares)


def simular(orden: list[Trabajo], cal: Calendario, cambios: Cambios, estado: str | None = None, desde: int = 0) -> Programa:
    """Pone los trabajos uno detrás de otro. La preparación no se parte; la producción se pausa al cierre."""
    p = Programa(cal.linea, list(orden), cal, estado, desde, cambios=cambios)
    t, anterior = desde, estado
    for j in orden:
        cip, formato = (round(h * HORA) for h in cambios.partes(anterior, j.sku))
        inicio = cal.acomodar_preparacion(t, cip + formato)
        if inicio is None:  # no queda ningún día donde quepa la limpieza
            p.termino[j.id], p.pendiente[j.id] = None, j.duracion
            t = cal.total
            continue
        for actividad, duracion in ((CIP, cip), (FORMATO, formato)):
            if duracion:
                _agregar(p, j, actividad, inicio, inicio + duracion)
                inicio += duracion
        if cip + formato:
            p.costo_preparacion += cambios.costo(anterior, j.sku)
        fin = min(inicio + j.duracion, cal.total)
        _agregar(p, j, PRODUCCION, inicio, fin)
        falta = inicio + j.duracion - fin
        p.termino[j.id] = cal.reloj_termino(fin) if falta == 0 else None
        if falta:
            p.pendiente[j.id] = falta
        t, anterior = fin, j.sku
    return p


def _agregar(p: Programa, j: Trabajo, actividad: str, inicio: int, fin: int) -> None:
    """Corta el tramo en los cierres de turno y lo guarda en hora de reloj."""
    cal = p.calendario
    while inicio < fin:
        d = cal.dia_de_inicio(inicio)
        hasta = min(fin, cal.acum[d + 1])
        p.bloques.append(Bloque(p.linea, j.id, j.sku, actividad, cal.reloj_inicio(inicio), cal.reloj_termino(hasta)))
        inicio = hasta


def tabla_bloques(programas: list[Programa]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Linea": b.linea,
                "Trabajo": b.trabajo,
                "SKU": b.sku,
                "Actividad": b.actividad,
                "Desde": texto_reloj(b.inicio),
                "Hasta": texto_reloj(b.fin),
                "Horas": (b.fin - b.inicio) / HORA,
                "inicio_ms": b.inicio,
                "fin_ms": b.fin,
            }
            for p in programas
            for b in p.bloques
        ]
    )


def tabla_trabajos(programas: list[Programa]) -> pd.DataFrame:
    """Orden de producción con término, fecha comprometida y holgura."""
    filas = []
    for p in programas:
        for n, j in enumerate(p.orden, start=1):
            fin = p.termino[j.id]
            inicio = min((b.inicio for b in p.bloques if b.trabajo == j.id and b.actividad == PRODUCCION), default=None)
            filas.append(
                {
                    "Linea": p.linea,
                    "Posicion": n,
                    "Trabajo": j.id,
                    "SKU": j.sku,
                    "Cliente": j.cliente,
                    "Cajas_vendibles": j.cajas,
                    "Inicio": texto_reloj(inicio),
                    "Termino": texto_reloj(fin),
                    "Vence": texto_reloj(j.vence) if j.es_pedido else "",
                    "Holgura_h": (j.vence - fin) / HORA if j.es_pedido and fin is not None else None,
                    "Atraso_h": p.atraso(j),
                    "Atraso_ponderado": j.peso * p.atraso(j),
                    "Multa_clp": j.multa_hora * p.atraso(j),
                }
            )
    return pd.DataFrame(filas)
