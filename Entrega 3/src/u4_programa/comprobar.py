"""Pasa un programa por el verificador, guarda sus revisiones y exige que todo calce. Lo usan las etapas 4 y 5."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..comun.registro import formato_chileno
from .programar import Taller
from .simulador import Programa, tabla_bloques
from .trabajos import Trabajo, a_tabla, texto_reloj
from .verificador import VerificadorDePrograma, exigir_valido


def comprobar(
    nombre: str,
    programas: list[Programa],
    trabajos: dict[str, list[Trabajo]],
    taller: Taller,
    verificador: VerificadorDePrograma,
    salida,
    registro,
    fechas: dict | None = None,
) -> None:
    """El verificador no conoce el optimizador: recibe la carta Gantt y recalcula reglas, atrasos y costos.

    fechas: pedidos que no vienen en el archivo del caso, como el urgente.
    """
    revision, recalculado = verificador.revisar(tabla_bloques(programas), a_tabla(trabajos), taller.lunes, taller.tarifa, fechas)
    registro.tabla(revision, salida, f"verificacion_{nombre}")
    exigir_valido(revision, nombre)
    texto = f"{nombre}: sin solapes, limpiezas según la matriz, dentro de turnos y con todo el volumen"
    registro.controlar(texto, True, f"{len(revision)} revisiones")
    informado = {
        "atraso_ponderado": sum(p.atraso_ponderado for p in programas),
        "multas_clp": sum(p.multas for p in programas),
        "pedidos_atrasados": sum(p.pedidos_atrasados for p in programas),
        "cmax_ms": max(p.cmax for p in programas),
        "horas_preparacion": sum(p.horas_preparacion for p in programas),
        "costo_preparacion_clp": sum(p.costo_preparacion for p in programas),
        "horas_extra": sum(p.horas_extra for p in programas),
        "costo_clp": sum(p.costo(taller.tarifa[p.linea]) for p in programas),
    }
    tabla = pd.DataFrame([{"indicador": k, "informado": v, "recalculado": recalculado[k]} for k, v in informado.items()])
    registro.tabla(tabla, salida, f"indicadores_{nombre}")
    registro.controlar(
        f"{nombre}: ∑w·T, Cmáx, horas extra y costo recalculados desde los bloques coinciden",
        np.allclose(tabla["informado"], tabla["recalculado"], rtol=1e-6, atol=0.01),
        f"∑w·T = {formato_chileno(recalculado['atraso_ponderado'], 2)}, Cmáx = {texto_reloj(recalculado['cmax_ms'])}",
    )
