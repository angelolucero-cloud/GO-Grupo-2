"""Segunda opinión: resuelve la semana con el modelo disyuntivo y la compara con el programa que ya se eligió.

Son dos caminos distintos (programación entera y programación dinámica) y ninguno mira el resultado del otro.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ..comun.registro import formato_chileno
from ..comun.solvers import ResultadoSolver
from . import modelo_disyuntivo
from .exacto import Optimo
from .programar import Taller
from .trabajos import Trabajo


@dataclass(frozen=True)
class Opinion:
    """Lo que dice el modelo disyuntivo de una línea."""

    linea: str
    atraso: ResultadoSolver  # primer paso: el menor atraso ponderado
    costo: ResultadoSolver  # segundo paso: el menor costo con ese atraso
    orden: list[Trabajo]


def pedir(linea: str, trabajos: list[Trabajo], taller: Taller, solver: dict, semilla: int) -> Opinion:
    reglas = (taller.turnos[linea], taller.cambios, taller.tarifa[linea], taller.lunes[linea])
    return Opinion(linea, *modelo_disyuntivo.resolver(trabajos, *reglas, solver, semilla))


def comparar(opiniones: list[Opinion], optimos: dict[str, Optimo], semana: str, registro) -> pd.DataFrame:
    """Anota las corridas, exige que los dos métodos coincidan y devuelve la tabla. 'semana': cómo nombrarla en el registro."""
    filas = []
    for o in opiniones:
        elegido, nombre = optimos[o.linea], f"{semana}, {o.linea}"
        registro.corrida(f"Modelo disyuntivo, {nombre}: menor atraso ponderado", o.atraso)
        registro.corrida(f"Modelo disyuntivo, {nombre}: menor costo con ese atraso", o.costo)
        # El modelo mide el atraso en horas de trabajo y el programa en horas de reloj: solo se comparan si es cero.
        a_tiempo, tambien = o.atraso.objetivo < 0.01, elegido.programa.atraso_ponderado < 0.01
        iguales = a_tiempo and tambien and abs(o.costo.objetivo - elegido.costo) < 10
        filas.append(
            {
                "linea": o.linea,
                "atraso_ponderado_h": o.atraso.objetivo,
                "costo_clp": o.costo.objetivo,
                "cota_clp": o.costo.cota,
                "costo_programacion_dinamica_clp": elegido.costo,
                "coinciden": iguales,
                "estado": o.costo.estado,
                "tiempo_s": o.atraso.tiempo_s + o.costo.tiempo_s,
                "orden": " → ".join(j.id for j in o.orden),
            }
        )
        contra = f"${formato_chileno(o.costo.objetivo)} contra ${formato_chileno(elegido.costo)}"
        if "límite" in o.costo.estado:
            hasta = f"llegó a ${formato_chileno(o.costo.objetivo)}, con cota ${formato_chileno(o.costo.cota)}"
            registro.avisar(f"{nombre}: el modelo disyuntivo se detuvo antes de demostrar el óptimo", hasta)
        elif iguales or (elegido.demostrado and a_tiempo):
            registro.controlar(f"{nombre}: el modelo disyuntivo llega al mismo óptimo", iguales, contra)
        elif not a_tiempo and not tambien:
            registro.avisar(f"{nombre}: el modelo disyuntivo también tiene atrasos", "los miden distinto: no se comparan")
        else:  # el programa no estaba demostrado como el mejor, y el modelo entero encontró otro costo
            registro.avisar(f"{nombre}: el modelo disyuntivo llega a otro costo", contra)
    return pd.DataFrame(filas)
