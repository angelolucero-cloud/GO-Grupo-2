"""Revisa el programa desde la carta Gantt, sin usar el optimizador ni el simulador.

Recibe solo los bloques (qué, cuándo) y los datos crudos del caso: matriz de limpiezas, maestro, pedidos y turnos.
Vuelve a deducir cada regla. Si el programa solapa operaciones, se salta una limpieza, usa la limpieza al revés
(la matriz es asimétrica), trabaja fuera de turno o no produce lo planificado, lo rechaza.
"""

from __future__ import annotations

import pandas as pd

HORA = 3_600_000
DIA = 24 * HORA
TOLERANCIA = 1_000  # un segundo


class ProgramaInvalido(RuntimeError):
    """El programa rompe una regla de la planta y no se puede informar."""


class VerificadorDePrograma:
    """Se construye con los datos crudos y sirve para cualquier programa de la semana."""

    def __init__(self, datos, cfg_plan: dict, cfg_programa: dict, produccion: pd.DataFrame):
        """'produccion' trae cajas vendibles, tasa y rendimiento por SKU (el programa congelado)."""
        self.familia = dict(zip(datos.maestro["sku"], datos.maestro["familia"]))
        self.formato = dict(zip(datos.maestro["sku"], datos.maestro["formato_L"]))
        self.linea = dict(zip(datos.maestro["sku"], datos.maestro["linea_envasado"]))
        self.cip = {
            (a, b): (h, c)
            for a, b, h, c in zip(
                datos.setups["familia_origen"],
                datos.setups["familia_destino"],
                datos.setups["horas_limpieza_cip"],
                datos.setups["costo_cip_clp"],
            )
        }
        self.formato_h = {"L1": cfg_plan["horas_cambio_formato_L1"], "L2": cfg_plan["horas_cambio_formato_L2"]}
        self.costo_formato = cfg_plan["costo_cambio_formato"]
        self.suma_formato = cfg_programa["sumar_formato_al_cip"]
        self.turnos = cfg_programa["calendario"]
        self.pedidos = datos.compromisos.set_index("orden")
        self.produccion = produccion.set_index("SKU")

    def _preparacion(self, sale: str | None, entra: str) -> tuple[float, float, float]:
        """(h de CIP, h de formato, CLP) según las reglas del enunciado."""
        if sale is None or sale == entra:
            return 0.0, 0.0, 0.0
        if self.familia[sale] == self.familia[entra]:
            return 0.0, self.formato_h[self.linea[entra]], self.costo_formato
        horas, costo = self.cip[self.familia[sale], self.familia[entra]]
        extra = self.suma_formato and self.formato[sale] != self.formato[entra]
        return horas, self.formato_h[self.linea[entra]] if extra else 0.0, costo + (self.costo_formato if extra else 0)

    def revisar(
        self, bloques: pd.DataFrame, trabajos: pd.DataFrame, lunes: dict, tarifa_extra: dict, fechas: dict | None = None
    ) -> tuple[pd.DataFrame, dict]:
        """Devuelve la tabla de revisiones y los indicadores recalculados.

        bloques: Linea, Trabajo, SKU, Actividad, inicio_ms, fin_ms.   trabajos: Trabajo, Linea, SKU, Cajas_vendibles.
        lunes: línea -> producto con que amanece (None: lista).   tarifa_extra: línea -> CLP por hora extra.
        fechas: pedidos que no vienen en el archivo del caso (el urgente) -> (vence_ms, peso, multa por hora).
        """
        problemas: dict[str, list[str]] = {
            n: []
            for n in (
                "Cada trabajo se produce completo",
                "Las cajas por SKU son las del plan",
                "Nada se solapa en una línea",
                "Cada limpieza es la que pide la matriz, en su sentido",
                "La preparación no se parte y va justo antes de producir",
                "Todo cae dentro de los turnos",
                "Las horas extra no pasan el máximo de cada día",
            )
        }
        fechas = self._fechas() | (fechas or {})
        horas_prep, costo_prep, extra, costo_extra, terminos = 0.0, 0.0, 0.0, 0.0, {}

        for t in trabajos.itertuples():
            p = self.produccion.loc[t.SKU]
            necesarias = t.Cajas_vendibles / p["Rendimiento"] / p["Tasa_cajas_h"]
            b = bloques[(bloques["Trabajo"] == t.Trabajo) & (bloques["Actividad"] == "Producción")]
            hechas = (b["fin_ms"] - b["inicio_ms"]).sum() / HORA
            if abs(hechas - necesarias) > 0.001:
                problemas["Cada trabajo se produce completo"].append(f"{t.Trabajo}: {hechas:.3f} h de {necesarias:.3f}")
            if not b.empty:
                terminos[t.Trabajo] = int(b["fin_ms"].max())
        por_sku = trabajos.groupby("SKU")["Cajas_vendibles"].sum()
        for sku, cajas in self.produccion["Produccion_vendible_cajas"].items():
            adicionales = sum(c for (s, c) in self._adicionales(trabajos) if s == sku)
            if abs(por_sku.get(sku, 0.0) - adicionales - cajas) > 0.01:
                problemas["Las cajas por SKU son las del plan"].append(f"{sku}: {por_sku.get(sku, 0.0):.1f} de {cajas:.1f}")

        for linea, b in bloques.groupby("Linea"):
            b = b.sort_values(["inicio_ms", "fin_ms"]).reset_index(drop=True)
            for i in range(1, len(b)):
                if b.loc[i, "inicio_ms"] < b.loc[i - 1, "fin_ms"] - TOLERANCIA:
                    problemas["Nada se solapa en una línea"].append(
                        f"{linea}: {b.loc[i, 'Trabajo']} parte antes de que termine {b.loc[i - 1, 'Trabajo']}"
                    )
            horas, costo = self._revisar_preparaciones(linea, b, lunes.get(linea), problemas)
            horas_prep, costo_prep = horas_prep + horas, costo_prep + costo
            usadas = self._revisar_turnos(linea, b, problemas)
            extra, costo_extra = extra + usadas, costo_extra + usadas * tarifa_extra[linea]

        atraso = {k: max(0, terminos.get(k, 10**12) - fechas[k][0]) / HORA for k in trabajos["Trabajo"] if k in fechas}
        multas = sum(fechas[k][2] * v for k, v in atraso.items())
        indicadores = {
            "atraso_ponderado": sum(fechas[k][1] * v for k, v in atraso.items()),
            "multas_clp": multas,
            "pedidos_atrasados": sum(v > TOLERANCIA / HORA for v in atraso.values()),
            "cmax_ms": int(bloques["fin_ms"].max()),
            "horas_preparacion": horas_prep,
            "costo_preparacion_clp": costo_prep,
            "horas_extra": extra,
            "costo_clp": costo_prep + costo_extra + multas,
        }
        tabla = pd.DataFrame([{"revision": n, "cumple": not v, "detalle": "; ".join(v[:5])} for n, v in problemas.items()])
        return tabla, indicadores

    def _fechas(self) -> dict:
        def ms(dia, hora):
            h, m = map(int, hora.split(":"))
            return (dia - 1) * DIA + h * HORA + m * 60_000

        return {
            o: (ms(f["dia_comprometido"], f["hora_comprometida"]), f["peso_prioridad"], f["multa_atraso_clp_h"])
            for o, f in self.pedidos.iterrows()
        }

    def _adicionales(self, trabajos: pd.DataFrame):
        """Cajas que no estaban en el plan: trabajos que no son ni un pedido del archivo ni un saldo."""
        for t in trabajos.itertuples():
            if t.Trabajo not in self.pedidos.index and not t.Trabajo.startswith("SALDO-"):
                yield t.SKU, t.Cajas_vendibles

    def _revisar_preparaciones(self, linea: str, b: pd.DataFrame, estado: str | None, problemas: dict) -> tuple[float, float]:
        """Recorre los trabajos en orden y compara la limpieza hecha con la que pide la matriz."""
        horas, costo, anterior, fin_anterior = 0.0, 0.0, estado, 0
        orden = b[b["Actividad"] == "Producción"].groupby("Trabajo")["inicio_ms"].min().sort_values().index
        for trabajo in orden:
            propio = b[b["Trabajo"] == trabajo]
            produccion, prep = propio[propio["Actividad"] == "Producción"], propio[propio["Actividad"] != "Producción"]
            sku = produccion["SKU"].iloc[0]
            cip, formato, pesos = self._preparacion(anterior, sku)
            for actividad, pedidas in (("Limpieza CIP", cip), ("Cambio de formato", formato)):
                d = prep[prep["Actividad"] == actividad]
                hechas = (d["fin_ms"] - d["inicio_ms"]).sum() / HORA
                if abs(hechas - pedidas) > 0.001:
                    problemas["Cada limpieza es la que pide la matriz, en su sentido"].append(
                        f"{linea} {anterior} → {sku}: {actividad.lower()} de {hechas:.1f} h y debía ser {pedidas:.1f}"
                    )
            if not prep.empty:
                continua = (
                    prep["fin_ms"].max() - prep["inicio_ms"].min() <= (prep["fin_ms"] - prep["inicio_ms"]).sum() + TOLERANCIA
                )
                partida_entre_dias = prep["inicio_ms"].min() // DIA != (prep["fin_ms"].max() - 1) // DIA
                a_tiempo = (
                    prep["inicio_ms"].min() >= fin_anterior - TOLERANCIA
                    and prep["fin_ms"].max() <= produccion["inicio_ms"].min() + TOLERANCIA
                )
                if not continua or partida_entre_dias or not a_tiempo:
                    problemas["La preparación no se parte y va justo antes de producir"].append(f"{linea} antes de {trabajo}")
            horas, costo = horas + cip + formato, costo + pesos
            anterior, fin_anterior = sku, produccion["fin_ms"].max()
        return horas, costo

    def _revisar_turnos(self, linea: str, b: pd.DataFrame, problemas: dict) -> float:
        """Cada bloque debe caer en un turno. Las horas extra del día van desde el cierre regular hasta lo último hecho."""
        c, extra = self.turnos[linea], [0.0] * len(self.turnos[linea]["regular"])
        for f in b.itertuples():
            dia = f.inicio_ms // DIA
            if dia >= len(extra):
                problemas["Todo cae dentro de los turnos"].append(f"{linea}: {f.Trabajo} fuera de lunes a viernes")
                continue
            abre = dia * DIA + c["abre"] * HORA
            cierre = abre + c["regular"][dia] * HORA
            if f.inicio_ms < abre - TOLERANCIA or f.fin_ms > cierre + c["extra_max"][dia] * HORA + TOLERANCIA:
                problemas["Todo cae dentro de los turnos"].append(f"{linea}: {f.Trabajo} el día {dia + 1}")
            extra[dia] = max(extra[dia], (f.fin_ms - cierre) / HORA)
        for dia, e in enumerate(extra):
            if e > c["extra_max"][dia] + 0.001:
                problemas["Las horas extra no pasan el máximo de cada día"].append(f"{linea} día {dia + 1}: {e:.2f} h")
        return sum(extra)


def exigir_valido(tabla: pd.DataFrame, nombre: str) -> None:
    malas = tabla[~tabla["cumple"]]
    if not malas.empty:
        raise ProgramaInvalido(f"{nombre}: " + " | ".join(f"{f.revision}: {f.detalle}" for f in malas.itertuples()))
