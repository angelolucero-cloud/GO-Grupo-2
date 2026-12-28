"""Lee config/config.yaml, lo valida y deja fijas las rutas y la semilla.

Todo lo que se puede cambiar del proyecto está en ese archivo. Si falta una sección o un
valor no tiene sentido, el programa se detiene aquí con un mensaje claro y no a mitad de camino.
"""

from __future__ import annotations

import os
import random
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml

RAIZ = Path(__file__).resolve().parents[2]
SECCIONES = ("semilla", "rutas", "calidad", "pronostico", "plan", "programa", "cierre", "solver")


class ErrorDeConfiguracion(ValueError):
    """La configuración está incompleta o tiene un valor imposible."""


@dataclass(frozen=True)
class Rutas:
    """Carpetas y archivos del proyecto. La raíz es la carpeta donde está main.py."""

    raiz: Path
    datos: Path
    resultados: Path
    traspaso_e1: Path
    traspaso_e2: Path
    huellas: Path

    def relativa(self, ruta: Path) -> str:
        """Ruta con '/' desde la raíz, igual en Windows, Mac y Linux."""
        return Path(os.path.relpath(Path(ruta).resolve(), self.raiz)).as_posix()


def ubicar(ruta: str) -> Path:
    """Busca al lado de main.py y, si no está, una carpeta más afuera: ahí están los datos y las Entregas 1 y 2."""
    al_lado = RAIZ / ruta
    return al_lado if al_lado.exists() else RAIZ.parent / ruta


def cargar_configuracion(archivo: str | Path = "config/config.yaml") -> dict:
    """Devuelve la configuración como diccionario, ya revisada."""
    ruta = Path(archivo)
    ruta = ruta if ruta.is_absolute() else RAIZ / ruta
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el archivo de configuración: {ruta}")
    cfg = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    faltan = [s for s in SECCIONES if s not in (cfg or {})]
    if faltan:
        raise ErrorDeConfiguracion(f"Faltan secciones en {ruta.name}: {faltan}")
    _revisar(cfg)
    return cfg


def _revisar(cfg: dict) -> None:
    """Controles de rango. Cada uno evita un error que después sería difícil de encontrar."""
    pron, plan, prog, cierre, solver = (cfg[s] for s in ("pronostico", "plan", "programa", "cierre", "solver"))
    urgente, abre = prog["urgente"], max(turno["abre"] for turno in prog["calendario"].values())
    momento = lambda que: (urgente[f"{que}_dia"], *map(int, urgente[f"{que}_hora"].split(":")))
    con_comillas = all(isinstance(urgente[k], str) for k in ("llega_hora", "vence_hora"))
    reglas = {
        "calidad.fraccion_defectuosas_que_se_bota debe estar entre 0 y 1": (
            0 <= cfg["calidad"]["fraccion_defectuosas_que_se_bota"] <= 1
        ),
        "semilla debe ser un entero positivo": isinstance(cfg["semilla"], int) and cfg["semilla"] > 0,
        "pronostico.horizonte debe ser 13, igual que el plan": pron["horizonte"] == plan["semanas"] == 13,
        "pronostico.ventanas_externas debe ir dentro de las ventanas": (
            set(pron["ventanas_externas"]) <= set(range(1, pron["ventanas"] + 1))
        ),
        "debe quedar al menos una ventana interna": min(pron["ventanas_externas"]) > 1,
        "plan.semana_focal debe ser 12, la semana de los pedidos en firme del caso": plan["semana_focal"] == 12,
        "los costos del plan no pueden ser negativos": all(
            plan[k] >= 0 for k in ("costo_cambio_formato", "penalizacion_deficit_reserva")
        ),
        "las brechas del solver deben estar entre 0 y 0,05": all(
            0 < solver[k] <= 0.05 for k in ("brecha_cbc", "brecha_plan", "brecha_plan_corregido", "brecha_escenarios")
        ),
        "solver.hilos y solver.resoluciones_simultaneas deben ser 1 o más": min(
            solver["hilos"], solver["resoluciones_simultaneas"]
        )
        >= 1,
        "programa.calendario y programa.estado_inicial deben traer L1 y L2": (
            set(prog["calendario"]) == set(prog["estado_inicial"]) == {"L1", "L2"}
        ),
        'programa.urgente: las horas van entre comillas, por ejemplo "14:00"': con_comillas,
        "programa.urgente debe llegar con la semana ya empezada y vencer después, a más tardar el viernes": (
            con_comillas and (1, abre, 0) <= momento("llega") < momento("vence") < (6, 0, 0)
        ),
        "cierre.iteraciones_maximas y cierre.planes_por_numero deben ser 1 o más": min(
            cierre["iteraciones_maximas"], cierre["planes_por_numero"]
        )
        >= 1,
        "cierre.semanas_con_numero_propio debe ser menor que el horizonte": (
            1 <= cierre["semanas_con_numero_propio"] < plan["semanas"]
        ),
    }
    malas = [texto for texto, cumple in reglas.items() if not cumple]
    if malas:
        raise ErrorDeConfiguracion("Configuración inválida: " + "; ".join(malas))


def preparar_rutas(cfg: dict) -> Rutas:
    """Convierte las rutas de la configuración en rutas absolutas."""
    r = cfg["rutas"]
    return Rutas(
        raiz=RAIZ,
        datos=ubicar(r["datos"]),
        resultados=RAIZ / r["resultados"],
        traspaso_e1=ubicar(r["traspaso_e1_entregado"]),
        traspaso_e2=ubicar(r["traspaso_e2_entregado"]),
        huellas=RAIZ / r["huellas_datos"],
    )


def fijar_semillas(cfg: dict) -> None:
    """Una sola semilla para todo. Los solvers la reciben aparte, en src/comun/solvers.py."""
    random.seed(cfg["semilla"])
    np.random.seed(cfg["semilla"])
