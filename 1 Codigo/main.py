"""Bebidas del Maipo: calidad → pronóstico → plan → programa → plan corregido, con un solo comando.

    python main.py                  corre las cinco etapas, en orden
    python main.py --etapas 4 5     corre solo esas; usa lo que las anteriores dejaron en resultados/
    python main.py --config otra.yaml

Cada etapa lee los archivos de la anterior, comprueba lo que hace y deja todo en resultados/. Si una comprobación
falla, el programa se detiene: un resultado inválido no llega al informe.
"""

from __future__ import annotations

import argparse
import sys

from src.comun.configuracion import RAIZ, ErrorDeConfiguracion, cargar_configuracion, fijar_semillas, preparar_rutas
from src.comun.datos import ErrorDeDatos, cargar_datos
from src.comun.registro import ErrorDeControl, Registro
from src.comun.solvers import SolverSinSolucion
from src.u1_calidad import etapa as calidad
from src.u2_pronostico import etapa as pronostico
from src.u3_plan import etapa as plan
from src.u3_plan.rutas import LimpiezasNoCaben
from src.u3_plan.verificador import PlanInfactible
from src.u4_programa import etapa as programa
from src.u4_programa.verificador import ProgramaInvalido
from src.u5_cierre import etapa as cierre

ETAPAS = {
    1: ("Calidad", calidad),
    2: ("Pronóstico", pronostico),
    3: ("Plan de 13 semanas", plan),
    4: ("Programa de la semana 12", programa),
    5: ("Cierre: plan corregido", cierre),
}

ERRORES_ESPERADOS = (
    FileNotFoundError,
    ErrorDeConfiguracion,
    ErrorDeDatos,
    ErrorDeControl,
    SolverSinSolucion,
    PlanInfactible,
    LimpiezasNoCaben,
    ProgramaInvalido,
)


def leer_argumentos(argumentos: list[str] | None = None) -> argparse.Namespace:
    analizador = argparse.ArgumentParser(description="Caso Bebidas del Maipo, Grupo 2. Sin opciones corre todo.")
    analizador.add_argument(
        "--etapas",
        type=int,
        nargs="+",
        choices=sorted(ETAPAS),
        default=sorted(ETAPAS),
        metavar="N",
        help="1 calidad, 2 pronóstico, 3 plan, 4 programa, 5 cierre",
    )
    analizador.add_argument("--config", default="config/config.yaml", help="archivo de configuración")
    return analizador.parse_args(argumentos)


def ejecutar(etapas: list[int], archivo_config: str) -> None:
    cfg = cargar_configuracion(archivo_config)
    rutas = preparar_rutas(cfg)
    fijar_semillas(cfg)
    registro = Registro(rutas.resultados, rutas.raiz)
    registro.entorno((RAIZ / archivo_config).read_text(encoding="utf-8"))  # si la ruta es absoluta, manda ella
    with registro.etapa(0, "Datos"):
        datos = cargar_datos(rutas, registro, cfg["exigir_datos_originales"])
    for numero in sorted(set(etapas)):
        nombre, etapa = ETAPAS[numero]
        with registro.etapa(numero, nombre):
            etapa.ejecutar(cfg, rutas, datos, registro)
    cifras = rutas.relativa(registro.archivos["cifras"].with_suffix(".md"))
    print(f"\nListo. Resultados en {rutas.relativa(rutas.resultados)}/ y cifras para el informe en {cifras}")


def main() -> int:
    for salida in (sys.stdout, sys.stderr):  # en Windows la consola no siempre usa UTF-8
        if hasattr(salida, "reconfigure"):
            salida.reconfigure(encoding="utf-8", errors="replace")
    opciones = leer_argumentos()
    try:
        ejecutar(opciones.etapas, opciones.config)
    except ERRORES_ESPERADOS as error:  # cualquier otro es un error del código y debe verse completo
        print(f"\nSE DETUVO: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
