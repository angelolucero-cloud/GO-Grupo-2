"""Datos comunes de las pruebas. Usan lo ya entregado (RETRO_1 y Entrega 2), así corren sin ejecutar main.py antes."""

import sys
from pathlib import Path

import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.comun.configuracion import cargar_configuracion, preparar_rutas  # noqa: E402
from src.comun.datos import cargar_datos  # noqa: E402
from src.u3_plan import modelo, parametros, traspaso  # noqa: E402
from src.u4_programa.programar import Taller  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return cargar_configuracion()


@pytest.fixture(scope="session")
def rutas(cfg):
    return preparar_rutas(cfg)


@pytest.fixture(scope="session")
def datos(rutas):
    return cargar_datos(rutas)


@pytest.fixture(scope="session")
def p(cfg, rutas, datos):
    """Parámetros del plan, desde la tabla de traspaso que entregó el grupo."""
    tabla = pd.read_csv(rutas.traspaso_e1, encoding="utf-8-sig", float_precision="round_trip")
    return parametros.construir(tabla, datos, cfg["plan"])


@pytest.fixture(scope="session")
def plan(cfg, rutas, p):
    """El plan entregado en la Entrega 2."""
    copia = pd.read_csv(rutas.raiz / cfg["rutas"]["copia_plan_e2"], encoding="utf-8-sig", float_precision="round_trip")
    return modelo.construir_modelo(p).valores(dict(zip(copia["variable"], copia["valor"].astype(float))))


@pytest.fixture(scope="session")
def congelado(p, plan):
    return traspaso.congelar_programa(p, plan)


@pytest.fixture(scope="session")
def taller(cfg, datos):
    """Turnos, matriz de limpiezas, tarifas y pedidos de la semana 12."""
    return Taller.desde_config(cfg, datos)


@pytest.fixture(scope="session")
def cambios(taller):
    return taller.cambios


@pytest.fixture(scope="session")
def trabajos(taller, congelado):
    return taller.trabajos(congelado)
