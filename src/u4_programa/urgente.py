"""Prueba de robustez: miércoles 09:00, la Cadena Retail A pide 400 cajas de CIT-L15 para el viernes a las 14:00.

Se parte del ESTADO REAL de la línea en ese momento: lo hecho no se toca, lo que está en la máquina se termina y el
resto se vuelve a ordenar junto con el pedido nuevo.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import pandas as pd

from ..comun.configuracion import ErrorDeConfiguracion
from ..comun.registro import formato_chileno as f_cl
from .calendario import Calendario
from .exacto import con_mas_holgura, optimizar
from .horas_extra import extra_minima
from .programar import Taller
from .simulador import Programa, simular
from .trabajos import HORA, Trabajo, crear_trabajo, reloj, texto_reloj

OPTIMA = "Volver a optimizar"


@dataclass(frozen=True)
class Pedido:
    """El pedido que llega a mitad de semana."""

    trabajo: Trabajo
    llega: int  # instante de reloj

    @classmethod
    def desde_config(cls, u: dict, programa: pd.DataFrame) -> "Pedido":
        fila = next((f for f in programa.itertuples() if f.SKU == u["sku"]), None)
        if fila is None:
            raise ErrorDeConfiguracion(f"programa.urgente.sku: {u['sku']} no se produce en la semana focal.")
        vence = reloj(u["vence_dia"], u["vence_hora"])
        trabajo = crear_trabajo(u["id"], u["sku"], float(u["cajas"]), fila, vence, u["peso"], u["multa_clp_h"], u["cliente"])
        return cls(trabajo, reloj(u["llega_dia"], u["llega_hora"]))


@dataclass(frozen=True)
class Foto:
    """La línea en el instante en que llega el pedido."""

    hechos: list[Trabajo]
    en_curso: Trabajo | None
    pendientes: list[Trabajo]
    calendario: Calendario  # con los días ya pasados congelados tal como ocurrieron
    libre_desde: int  # instante de trabajo en que la línea queda libre

    @property
    def ultimo(self) -> Trabajo:
        """Lo último que pasó o está pasando por la línea: define la próxima limpieza."""
        return self.en_curso or self.hechos[-1]


def tomar_foto(p: Programa, turno: Calendario, instante: int) -> Foto:
    """Qué está listo, qué está en la máquina y qué falta en ese instante."""
    hechos = [j for j in p.orden if p.termino[j.id] is not None and p.termino[j.id] <= instante]
    empezados = {b.trabajo for b in p.bloques if b.inicio <= instante}
    en_curso = next((j for j in p.orden if j.id in empezados and j not in hechos), None)
    pendientes = [j for j in p.orden if j not in hechos and j is not en_curso]
    # Las horas extra de los días que ya pasaron son un hecho: se suman a las regulares y no se pueden cambiar.
    hoy, usadas = instante // (24 * HORA), p.extra
    regular = tuple(r + usadas[d] if d < hoy else r for d, r in enumerate(turno.regular))
    extra = tuple(0 if d < hoy else e for d, e in enumerate(turno.extra_max))
    restante = Calendario(turno.linea, turno.apertura, regular, extra, extra)
    ultimo = en_curso or (hechos[-1] if hechos else None)
    libre = restante.trabajo_hasta(p.termino[ultimo.id]) if ultimo else 0
    return Foto(hechos, en_curso, pendientes, restante, max(libre, restante.trabajo_hasta(instante)))


def reprogramar(p: Programa, foto: Foto, urgente: Trabajo, taller: Taller) -> dict[str, Programa]:
    """Tres respuestas para la semana completa: meterlo ahora, dejarlo al final o volver a optimizar.

    Si el pedido no cabe en la semana en ningún orden, la tercera respuesta no aparece.
    """
    turno, cambios, desde = foto.calendario, taller.cambios, (foto.ultimo.sku, foto.libre_desde)
    respuestas = {
        "Meterlo apenas se libere la línea": extra_minima([urgente, *foto.pendientes], turno, cambios, *desde),
        "Dejarlo al final": extra_minima([*foto.pendientes, urgente], turno, cambios, *desde),
    }
    trabajos = [*foto.pendientes, urgente]
    tope = min((r.atraso_ponderado for r in respuestas.values() if r.completo), default=1e6)
    optimo = optimizar(trabajos, turno, cambios, taller.tarifa[p.linea], *desde, tope)
    if optimo:
        respuestas[OPTIMA] = con_mas_holgura(trabajos, optimo, cambios, *desde)
    return {nombre: unir(p, foto, resto) for nombre, resto in respuestas.items()}


def unir(base: Programa, foto: Foto, resto: Programa) -> Programa:
    """Programa de la semana completa: lo que ya pasó más lo reprogramado."""
    fin = base.termino[foto.ultimo.id]
    listos = {j.id for j in foto.hechos} | {foto.ultimo.id}
    previos = [b for b in base.bloques if b.trabajo in listos and b.fin <= fin]
    # Costo de preparación ya gastado: el de la semana base menos el de su parte pendiente.
    pendiente = simular(foto.pendientes, foto.calendario, base.cambios, foto.ultimo.sku, foto.libre_desde)
    gastado = base.costo_preparacion - pendiente.costo_preparacion
    return replace(
        base,
        orden=[*[j for j in base.orden if j.id in listos], *resto.orden],
        bloques=[*previos, *resto.bloques],
        termino={**{k: v for k, v in base.termino.items() if k in listos}, **resto.termino},
        pendiente=dict(resto.pendiente),
        costo_preparacion=gastado + resto.costo_preparacion,
    )


def tabla_respuestas(base: Programa, respuestas: dict[str, Programa], urgente: Trabajo, tarifa: float) -> pd.DataFrame:
    """Indicadores de la semana completa con cada respuesta, y cuánto cuesta la interrupción."""
    filas = []
    for nombre, p in respuestas.items():
        filas.append(
            {
                "respuesta": nombre,
                "atraso_ponderado": p.atraso_ponderado,
                "pedidos_atrasados": p.pedidos_atrasados,
                "horas_sin_terminar": sum(p.pendiente.values()) / HORA,
                "termino_urgente": texto_reloj(p.termino[urgente.id]),
                "horas_preparacion": p.horas_preparacion,
                "horas_extra": p.horas_extra,
                "costo_semana_clp": p.costo(tarifa),
                "costo_de_la_interrupcion_clp": p.costo(tarifa) - base.costo(tarifa),
                "holgura_minima_h": p.holgura_minima,
            }
        )
    return pd.DataFrame(filas)


def desplazados(antes: Programa, despues: Programa) -> pd.DataFrame:
    """Cuánto se movió el término de cada trabajo de la línea."""
    filas = []
    for j in antes.orden:
        a, d = antes.termino[j.id], despues.termino[j.id]
        filas.append(
            {
                "Trabajo": j.id,
                "SKU": j.sku,
                "Cliente": j.cliente,
                "Termino_antes": texto_reloj(a),
                "Termino_despues": texto_reloj(d),
                "Movimiento_h": (d - a) / HORA,
                "Se_movio": abs(d - a) > HORA / 60,
                "Vence": texto_reloj(j.vence) if j.es_pedido else "",
                "Holgura_despues_h": (j.vence - d) / HORA if j.es_pedido else None,
                "Atraso_h": despues.atraso(j),
            }
        )
    return pd.DataFrame(filas)


@dataclass(frozen=True)
class Jarabe:
    """Lo que se sabe del jarabe en la semana focal."""

    congelado: pd.DataFrame  # cantidades por SKU, con sus litros por caja e inventario final
    mezcla: pd.DataFrame  # por familia: litros disponibles y consumidos
    horas_libres: float  # de la mezcladora en la semana, sin horas extra
    litros_por_hora: float
    costo_deficit: float  # CLP por caja y semana bajo el stock de seguridad


def opciones(base: Programa, elegida: Programa | None, pedido: Pedido, taller: Taller, j: Jarabe) -> pd.DataFrame:
    """¿Con qué jarabe se hace? El de la semana 12 ya está comprometido y mezclar más demora una semana.

    'elegida': el programa con el urgente adentro, o None si no cabe en la línea.
    """
    urgente, familia, tarifa = pedido.trabajo, taller.cambios.familia, taller.tarifa[base.linea]
    propia = familia[urgente.sku]
    por_sku, por_familia = j.congelado.set_index("SKU"), j.mezcla.set_index("Familia").loc[propia]
    necesita = urgente.cajas_brutas * por_sku.loc[urgente.sku, "Litros_por_caja"]
    # Lo que sobró, más el jarabe de la misma familia en saldos que todavía no empiezan y se podría desviar.
    empezados = {b.trabajo for b in base.bloques if b.inicio <= pedido.llega}
    libres = [s for s in base.orden if familia[s.sku] == propia and not s.es_pedido and s.id not in empezados]
    hay = max(0.0, float(por_familia["Disponible_inicio_L"] - por_familia["Consumo_L"]))
    hay += sum(s.cajas_brutas * por_sku.loc[s.sku, "Litros_por_caja"] for s in libres)
    en_bodega, reserva = por_sku.loc[urgente.sku, ["Inventario_final_cajas", "Stock_seguridad_cajas"]]
    bajo_reserva = max(0.0, reserva - (en_bodega - urgente.cajas))
    reponer_h = necesita / j.litros_por_hora
    return pd.DataFrame(
        [
            {
                "opcion": f"Producirlo esta semana, reordenando {base.linea}",
                "jarabe_necesario_L": necesita,
                "jarabe_disponible_L": hay,
                "se_puede": elegida is not None and hay >= necesita - 0.1,
                "costo_adicional_clp": elegida.costo(tarifa) - base.costo(tarifa) if elegida else None,
                "tipo_de_costo": "gasto: limpiezas y horas extra",
                "entrega": texto_reloj(elegida.termino[urgente.id]) if elegida else "no cabe",
                "comentario": _por_que(elegida is not None, hay >= necesita - 0.1),
            },
            {
                "opcion": "Entregarlo desde bodega y reponerlo en la semana 13",
                "jarabe_necesario_L": necesita,
                "jarabe_disponible_L": j.horas_libres * j.litros_por_hora,
                "se_puede": reponer_h <= j.horas_libres and en_bodega >= urgente.cajas,
                "costo_adicional_clp": bajo_reserva * j.costo_deficit,
                "tipo_de_costo": "penalización del modelo por quedar bajo la reserva; no es gasto",
                "entrega": "de inmediato",
                "comentario": f"Usa {f_cl(bajo_reserva)} cajas del stock de seguridad por una semana; reponerlas ocupa "
                f"{f_cl(reponer_h, 1)} de las {f_cl(j.horas_libres, 1)} h libres de la mezcladora",
            },
        ]
    )


def _por_que(hay_tiempo: bool, hay_jarabe: bool) -> str:
    return {
        (True, True): "Alcanzan el tiempo y el jarabe",
        (True, False): "El tiempo alcanza, pero el jarabe de la semana ya está comprometido y mezclar más demora una semana",
        (False, True): "Hay jarabe, pero no quedan horas en la línea",
        (False, False): "No quedan horas en la línea ni jarabe sin comprometer",
    }[hay_tiempo, hay_jarabe]
