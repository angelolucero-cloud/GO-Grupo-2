"""Matriz de cambios entre productos: cuánto demora y cuánto cuesta pasar de uno a otro.

La usan el programa (etapa 4) y el plan corregido (etapa 5), así los dos cobran exactamente lo mismo.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Cambios:
    """Reglas del caso (enunciado 2.3).

    - Otra familia: limpieza CIP según el par (sale, entra). La matriz es asimétrica.
    - Misma familia y otro formato: solo cambio de formato, sin CIP.
    - Mismo producto: nada.
    Si 'formato_con_cip' es verdadero, al cambiar de familia y de formato a la vez se suman los dos tiempos.
    El enunciado solo habla del cambio de formato dentro de la misma familia, así que por defecto no se suman.
    """

    familia: dict  # sku -> familia
    formato: dict  # sku -> litros
    linea: dict  # sku -> línea
    cip_h: dict  # (sale, entra) -> h
    formato_h: dict  # línea -> h
    costo_cip_hora: float
    costo_formato: float
    formato_con_cip: bool = False

    @classmethod
    def desde_datos(cls, datos, cfg_plan: dict, formato_con_cip: bool = False) -> "Cambios":
        m = datos.maestro.set_index("sku")
        cip = {(f.familia_origen, f.familia_destino): float(f.horas_limpieza_cip) for f in datos.setups.itertuples()}
        return cls(
            m["familia"].to_dict(),
            m["formato_L"].to_dict(),
            m["linea_envasado"].to_dict(),
            cip,
            {"L1": cfg_plan["horas_cambio_formato_L1"], "L2": cfg_plan["horas_cambio_formato_L2"]},
            datos.costo_cip_hora,
            float(cfg_plan["costo_cambio_formato"]),
            formato_con_cip,
        )

    def partes(self, sale: str | None, entra: str) -> tuple[float, float]:
        """(horas de CIP, horas de cambio de formato). 'None' significa que la línea parte lista: no cuesta."""
        if sale is None or sale == entra:
            return 0.0, 0.0
        otra_familia, otro_formato = self.familia[sale] != self.familia[entra], self.formato[sale] != self.formato[entra]
        cip = self.cip_h[self.familia[sale], self.familia[entra]] if otra_familia else 0.0
        formato = self.formato_h[self.linea[entra]] if otro_formato and (not otra_familia or self.formato_con_cip) else 0.0
        return cip, formato

    def horas(self, sale: str | None, entra: str) -> float:
        return sum(self.partes(sale, entra))

    def costo(self, sale: str | None, entra: str) -> float:
        cip, formato = self.partes(sale, entra)
        return cip * self.costo_cip_hora + (self.costo_formato if formato else 0.0)

    def mayor_costo_por_hora(self, skus: list[str]) -> float:
        """El cambio más caro por hora entre estos productos. Sirve para acotar por abajo cuántas horas hay detrás de un costo."""
        horas, pesos = self.matrices(sorted(set(skus)))
        return max((pesos[p] / h for p, h in horas.items() if h > 0), default=self.costo_cip_hora)

    def matrices(self, skus: list[str]) -> tuple[dict, dict]:
        """Horas y pesos para todos los pares distintos de una lista de productos."""
        pares = [(a, b) for a in skus for b in skus if a != b]
        return {p: self.horas(*p) for p in pares}, {p: self.costo(*p) for p in pares}

    def como_tabla(self) -> pd.DataFrame:
        filas = [
            {"linea": self.linea[a], "sale": a, "entra": b, "horas": self.horas(a, b), "costo_clp": self.costo(a, b)}
            for a in self.familia
            for b in self.familia
            if a != b and self.linea[a] == self.linea[b]
        ]
        return pd.DataFrame(filas).sort_values(["linea", "sale", "entra"])
