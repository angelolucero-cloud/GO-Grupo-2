"""Convierte el programa congelado en trabajos: cada pedido en firme es uno, y lo que sobra del lote es otro.

Los tiempos se guardan en milisegundos enteros desde el lunes a las 00:00. Con enteros, "termina justo al cierre
del turno" es una igualdad exacta y no depende de decimales.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

HORA = 3_600_000  # milisegundos
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes")


def a_ms(horas: float) -> int:
    return round(float(horas) * HORA)


def reloj(dia: int, hora: str) -> int:
    """Día 1 = lunes; '14:00' -> milisegundos desde el lunes a las 00:00."""
    h, m = map(int, str(hora).split(":")[:2])
    return ((dia - 1) * 24 + h) * HORA + m * 60_000


def texto_reloj(ms: int | None) -> str:
    """Milisegundos -> 'jueves 17:46'."""
    if ms is None:
        return "sin terminar"
    minutos = round(ms / 60_000)
    return f"{DIAS[minutos // 1440]} {minutos % 1440 // 60:02d}:{minutos % 60:02d}"


@dataclass(frozen=True)
class Trabajo:
    """Una cantidad de un SKU que se envasa de corrido (se puede pausar al cierre del turno)."""

    id: str
    linea: str
    sku: str
    cajas: float  # cajas vendibles
    cajas_brutas: float  # incluye las que saldrán defectuosas
    duracion: int  # p_j, en ms
    vence: int | None  # d_j, en ms desde el lunes 00:00; None si no tiene fecha
    peso: float  # w_j
    multa_hora: float  # CLP por hora de atraso
    cliente: str

    @property
    def es_pedido(self) -> bool:
        return self.vence is not None


def crear_trabajo(id_: str, sku: str, cajas: float, fila, vence=None, peso=0.0, multa=0.0, cliente="Bodega") -> Trabajo:
    brutas = cajas / fila.Rendimiento
    return Trabajo(
        id_, fila.Linea, sku, cajas, brutas, a_ms(brutas / fila.Tasa_cajas_h), vence, float(peso), float(multa), cliente
    )


def construir_trabajos(programa: pd.DataFrame, compromisos: pd.DataFrame, tolerancia: float = 0.001) -> dict[str, list[Trabajo]]:
    """15 pedidos + el saldo de cada SKU. El saldo no tiene fecha ni multa, pero hay que producirlo esta semana."""
    lineas: dict[str, list[Trabajo]] = {"L1": [], "L2": []}
    for fila in programa.itertuples():
        pedidos = compromisos[compromisos["sku"] == fila.SKU]
        for o in pedidos.itertuples():
            lineas[fila.Linea].append(
                crear_trabajo(
                    o.orden,
                    fila.SKU,
                    float(o.cantidad_comprometida_cajas),
                    fila,
                    reloj(o.dia_comprometido, o.hora_comprometida),
                    o.peso_prioridad,
                    o.multa_atraso_clp_h,
                    o.cliente,
                )
            )
        saldo = fila.Produccion_vendible_cajas - pedidos["cantidad_comprometida_cajas"].sum()
        if saldo < -0.01:
            raise ValueError(f"El programa congelado no alcanza para los pedidos de {fila.SKU}: faltan {-saldo:.1f} cajas.")
        if saldo > tolerancia:
            lineas[fila.Linea].append(crear_trabajo(f"SALDO-{fila.SKU}", fila.SKU, saldo, fila))
    return {linea: sorted(t, key=lambda j: j.id) for linea, t in lineas.items()}


def a_tabla(trabajos: dict[str, list[Trabajo]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Trabajo": j.id,
                "Linea": j.linea,
                "SKU": j.sku,
                "Cliente": j.cliente,
                "Cajas_vendibles": j.cajas,
                "Cajas_brutas": j.cajas_brutas,
                "Horas_produccion": j.duracion / HORA,
                "Vence": texto_reloj(j.vence) if j.es_pedido else "",
                "Peso": j.peso,
                "Multa_clp_h": j.multa_hora,
            }
            for linea in trabajos.values()
            for j in linea
        ]
    )
