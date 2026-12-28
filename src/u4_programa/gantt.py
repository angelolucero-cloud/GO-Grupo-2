"""Carta Gantt: producción por familia, limpiezas CIP y cambios de formato con marcas distintas, horas y vencimientos."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from ..comun import graficos as g
from .calendario import Calendario
from .simulador import CIP, PRODUCCION, Programa
from .trabajos import DIAS, HORA, a_ms


def corto(trabajo: str, ancho: float) -> str:
    """Nombre que cabe en un bloque de 'ancho' horas: 'OP-006' o '06'; 'SALDO-CIT-L30' -> 'S-L30'. Vacío si no cabe."""
    if trabajo.startswith("SALDO-"):
        return f"S-{trabajo.split('-')[-1]}" if ancho > 1.95 else ""
    if trabajo.startswith("OP-"):
        return trabajo if ancho > 2.6 else trabajo[-2:] if ancho > 0.9 else ""
    return trabajo if ancho > 2.8 else trabajo[:3] if ancho > 1.3 else ""


class EjeDeTurnos:
    """Coloca los cinco días uno al lado del otro y muestra solo las horas en que la planta puede trabajar."""

    def __init__(self, abre: int, cierra: int, separacion: float = 0.6):
        self.abre, self.cierra, self.paso = abre, cierra, cierra - abre + separacion

    def x(self, ms: int, es_fin: bool = False) -> float:
        dia, hora = divmod(ms / HORA, 24)
        if es_fin and hora == 0:
            dia, hora = dia - 1, 24
        return dia * self.paso + min(max(hora, self.abre), self.cierra) - self.abre

    def preparar(self, eje, filas: int) -> None:
        marcas, etiquetas = [], []
        for d in range(5):
            inicio = d * self.paso
            eje.text(
                inicio + (self.cierra - self.abre) / 2,
                filas - 0.40,
                DIAS[d].capitalize(),
                ha="center",
                va="bottom",
                fontsize=10,
                fontweight="bold",
            )
            for h in range(self.abre, self.cierra + 1, 2):
                marcas.append(inicio + h - self.abre)
                etiquetas.append(str(h))
            if d:
                eje.axvline(inicio - (self.paso - self.cierra + self.abre) / 2, color=g.TINTA_SUAVE, linewidth=0.8)
        eje.set_xticks(marcas, etiquetas, fontsize=8)
        eje.set_xlim(-0.2, 5 * self.paso - 0.4)
        eje.set_ylim(-0.55, filas - 0.15)
        eje.set_xlabel("Hora del día")
        eje.grid(axis="y", visible=False)


def dibujar(
    programas: list[Programa],
    taller,
    titulo: str,
    conclusion: str,
    carpeta: Path,
    nombre: str,
    mezcla: tuple[Calendario, list[tuple[str, int, int]]] | None = None,
    marca: tuple[int, str] | None = None,
    destacar: str | None = None,
) -> Path:
    """Una fila por línea. 'mezcla' agrega la mezcladora: su turno y sus bloques (familia o 'CIP', inicio, fin)."""
    familia = taller.cambios.familia
    filas = [("mezcla", None)] * bool(mezcla) + [(p.linea, p) for p in reversed(programas)]
    eje_x = EjeDeTurnos(8, 21)
    fig, eje = plt.subplots(figsize=(14, 2.0 + 1.12 * len(filas)))
    eje_x.preparar(eje, len(filas))
    alto = 0.46
    for y, (linea, p) in enumerate(filas):
        cal = mezcla[0] if p is None else taller.turnos[linea]
        for d in range(5):  # fondo: horas regulares en gris claro y extra permitidas con achurado
            abre, cierre = cal.abre(d), cal.abre(d) + cal.regular[d]
            eje.barh(y, eje_x.x(cierre) - eje_x.x(abre), left=eje_x.x(abre), height=alto + 0.14, color="#f1f1f1", zorder=0)
            if cal.extra_max[d]:
                eje.barh(
                    y,
                    eje_x.x(cierre + cal.extra_max[d]) - eje_x.x(cierre),
                    left=eje_x.x(cierre),
                    height=alto + 0.14,
                    facecolor="none",
                    edgecolor="#d0d0d0",
                    hatch="////",
                    linewidth=0,
                    zorder=0,
                )
        if p is None:
            _dibujar_mezcla(eje, eje_x, mezcla[1], y, alto)
            continue
        for b in p.bloques:
            x0, x1 = eje_x.x(b.inicio), eje_x.x(b.fin)
            if b.actividad == PRODUCCION:
                eje.barh(
                    y,
                    x1 - x0,
                    left=x0,
                    height=alto,
                    color=g.COLOR_FAMILIA[familia[b.sku]],
                    edgecolor=g.PAPEL,
                    linewidth=1.2,
                    zorder=2,
                )
                eje.text(
                    (x0 + x1) / 2,
                    y,
                    corto(b.trabajo, x1 - x0),
                    ha="center",
                    va="center",
                    fontsize=8,
                    color=g.PAPEL,
                    fontweight="bold" if b.trabajo == destacar else "normal",
                    zorder=4,
                )
            else:
                color, trama = (g.LIMPIEZA_CIP, None) if b.actividad == CIP else (g.CAMBIO_FORMATO, "xxxx")
                eje.barh(
                    y, x1 - x0, left=x0, height=alto, facecolor=color, edgecolor=g.PAPEL, hatch=trama, linewidth=0.8, zorder=3
                )
        _fechas_comprometidas(eje, eje_x, p, y, alto)
    if marca:
        eje.axvline(eje_x.x(marca[0]), color=g.ALERTA, linewidth=1.4, linestyle=(0, (6, 4)), zorder=5)
        eje.text(eje_x.x(marca[0]) + 0.15, -0.44, marca[1], color=g.TINTA, fontsize=8.5, va="center")
    nombres = {"L1": "L1\n(0,5 L)", "L2": "L2\n(1,5 y 3,0 L)", "mezcla": "Mezcladora\n(para sem. 13)"}
    eje.set_yticks(range(len(filas)), [nombres[fila[0]] for fila in filas], color=g.TINTA)
    leyenda = [Patch(color=c, label=g.NOMBRE_FAMILIA[f]) for f, c in g.COLOR_FAMILIA.items()]
    leyenda += [
        Patch(color=g.LIMPIEZA_CIP, label="Limpieza CIP"),
        Patch(facecolor=g.CAMBIO_FORMATO, edgecolor=g.PAPEL, hatch="xxxx", label="Cambio de formato"),
        Patch(facecolor="none", edgecolor="#d0d0d0", hatch="////", label="Turno extra permitido"),
        plt.Line2D([], [], color=g.TINTA, marker="v", linestyle="none", markersize=6, label="Fecha comprometida (n.º de pedido)"),
    ]
    fig.legend(handles=leyenda, ncol=7, loc="lower center", fontsize=9)
    g.titular(fig, titulo, conclusion, abajo=0.32)
    return g.guardar(fig, carpeta, nombre)


def _fechas_comprometidas(eje, eje_x: EjeDeTurnos, p: Programa, y: float, alto: float) -> None:
    """Una marca por hora de vencimiento, con los pedidos que vencen ahí."""
    por_hora: dict[int, list] = {}
    for j in p.orden:
        if j.es_pedido:
            por_hora.setdefault(j.vence, []).append(j)
    for vence, pedidos in por_hora.items():
        tarde = any(p.atraso(j) > 0 for j in pedidos)
        x = eje_x.x(vence)
        eje.plot(x, y + alto / 2 + 0.12, marker="v", markersize=6, color=g.ALERTA if tarde else g.TINTA, zorder=5)
        texto = ", ".join(sorted("urgente" if not j.id.startswith("OP-") else j.id[-2:] for j in pedidos))
        eje.text(x, y + alto / 2 + 0.19, texto, ha="center", va="bottom", fontsize=8, color=g.TINTA)


def _dibujar_mezcla(eje, eje_x: EjeDeTurnos, bloques, y: float, alto: float) -> None:
    for tipo, inicio, fin in bloques:
        x0, x1 = eje_x.x(inicio), eje_x.x(fin)
        color = g.LIMPIEZA_CIP if tipo == "CIP" else g.COLOR_FAMILIA[tipo]
        eje.barh(y, x1 - x0, left=x0, height=alto * 0.8, color=color, edgecolor=g.PAPEL, linewidth=1.2, zorder=2)
        if tipo != "CIP" and x1 - x0 > 1.3:
            texto = f"jarabe {tipo}" if x1 - x0 > 3.6 else tipo
            eje.text((x0 + x1) / 2, y, texto, ha="center", va="center", fontsize=8, color=g.PAPEL, zorder=4)


def fila_de_mezcla(
    turno: Calendario, orden: list[str], viene_de: str, horas: dict[str, float], cip_h: float
) -> tuple[Calendario, list]:
    """Bloques de la mezcladora para la carta: prepara el jarabe de la semana SIGUIENTE, así que no frena a las líneas."""
    bloques, t, anterior = [], 0, viene_de
    for f in orden:
        falta = a_ms(horas.get(f, 0.0))
        if not falta:
            continue
        if f != anterior:
            t = turno.acomodar_preparacion(t, a_ms(cip_h))
            bloques.append(("CIP", turno.reloj_inicio(t), turno.reloj_termino(t + a_ms(cip_h))))
            t += a_ms(cip_h)
        while falta > 0:
            hasta = min(t + falta, turno.acum[turno.dia_de_inicio(t) + 1])
            bloques.append((f, turno.reloj_inicio(t), turno.reloj_termino(hasta)))
            falta, t = falta - (hasta - t), hasta
        anterior = f
    return turno, bloques
