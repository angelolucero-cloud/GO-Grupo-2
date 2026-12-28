"""Llama a los solvers siempre de la misma forma y devuelve un resultado comparable.

Dos solvers:
  CBC   el que usó la Entrega 2. Se corta por NODOS y no por tiempo, así el resultado no depende
        de la velocidad del computador.
  HiGHS el que se usa para los modelos nuevos. Se corta por BRECHA (también independiente del equipo).
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import highspy
import pulp


class SolverSinSolucion(RuntimeError):
    """El solver no entregó una solución factible."""


@dataclass
class ResultadoSolver:
    """Lo que hay que informar de cada corrida, más los valores de las variables."""

    solver: str
    estado: str
    objetivo: float
    cota: float
    tiempo_s: float
    semilla: int
    hilos: int
    limite_tiempo_s: float
    limite_nodos: int | None
    brecha_objetivo: float
    nodos: int | None = None
    valores: dict = field(default_factory=dict, repr=False)

    @property
    def brecha(self) -> float:
        """(objetivo − cota) / |cota|: cuánto podría mejorar la solución, como máximo."""
        if abs(self.cota) < 1e-9:
            return 0.0 if abs(self.objetivo) < 1e-6 else float("inf")
        return abs(self.objetivo - self.cota) / abs(self.cota)

    def resumen(self) -> dict:
        return {
            "solver": self.solver,
            "semilla": self.semilla,
            "hilos": self.hilos,
            "limite_tiempo_s": self.limite_tiempo_s,
            "limite_nodos": self.limite_nodos,
            "brecha_objetivo_pct": 100 * self.brecha_objetivo,
            "estado": self.estado,
            "objetivo": self.objetivo,
            "cota": self.cota,
            "brecha_pct": 100 * self.brecha,
            "nodos": self.nodos,
            "tiempo_s": round(self.tiempo_s, 2),
        }


def resolver_cbc(
    modelo: pulp.LpProblem,
    semilla: int,
    brecha: float,
    limite_tiempo_s: float,
    limite_nodos: int | None = None,
    hilos: int = 1,
    log: Path | None = None,
) -> ResultadoSolver:
    """Resuelve con CBC. La cota se lee del registro del solver, porque PuLP no la entrega."""
    log = Path(log) if log else Path(tempfile.mkdtemp()) / "cbc.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    solver = pulp.PULP_CBC_CMD(
        msg=False,
        timeLimit=limite_tiempo_s,
        gapRel=brecha,
        threads=hilos,
        maxNodes=limite_nodos,
        options=[f"randomSeed {semilla}", f"randomCbcSeed {semilla}"],
        logPath=str(log),
    )
    if not solver.available():
        raise SolverSinSolucion("PuLP no encuentra su CBC en este computador")
    if " " in solver.tmpDir:  # PuLP corta la ruta en los espacios; así los archivos temporales van en la carpeta actual
        solver.tmpDir = ""
    inicio = perf_counter()
    try:
        modelo.solve(solver)
    except (pulp.PulpSolverError, OSError) as error:
        raise SolverSinSolucion(f"CBC no pudo ejecutarse: {error}") from error
    tiempo = perf_counter() - inicio
    if modelo.sol_status not in (pulp.LpSolutionOptimal, pulp.LpSolutionIntegerFeasible):
        raise SolverSinSolucion(f"CBC terminó sin plan: {pulp.LpSolution.get(modelo.sol_status)}")
    texto = log.read_text(encoding="utf-8", errors="replace")
    objetivo = float(pulp.value(modelo.objective))
    cota = _numero(texto, "Lower bound")
    motivos = {"Stopped on node limit": "factible, límite de nodos", "Stopped on time limit": "factible, límite de tiempo"}
    estado = next((v for k, v in motivos.items() if k in texto), "dentro de la brecha")
    nodos = _numero(texto, "Enumerated nodes")
    return ResultadoSolver(
        solver=f"CBC (PuLP {version('PuLP')})",
        estado=estado,
        objetivo=objetivo,
        cota=objetivo if cota is None else cota,
        tiempo_s=tiempo,
        semilla=semilla,
        hilos=hilos,
        limite_tiempo_s=limite_tiempo_s,
        limite_nodos=limite_nodos,
        brecha_objetivo=brecha,
        nodos=None if nodos is None else int(nodos),
        valores={v.name: float(v.varValue) for v in modelo.variables()},
    )


def _numero(texto: str, etiqueta: str) -> float | None:
    hallados = re.findall(rf"^\s*{re.escape(etiqueta)}:\s*([-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?)", texto, flags=re.M)
    return float(hallados[-1]) if hallados else None


def en_paralelo(tareas: list[Callable], simultaneas: int) -> list:
    """Resuelve varios modelos independientes a la vez y devuelve los resultados en el mismo orden.

    Cada modelo tiene su propio HiGHS, así que el resultado es idéntico si se resuelven de a uno: solo cambia la espera.
    """
    with ThreadPoolExecutor(max_workers=max(1, simultaneas)) as grupo:
        return list(grupo.map(lambda tarea: tarea(), tareas))


def _a_highs(modelo: pulp.LpProblem) -> highspy.HighsLp:
    """Traduce el modelo de PuLP a HiGHS en memoria: mínimo de c·x, con límites para cada variable y cada restricción."""
    variables, infinito = modelo.variables(), highspy.kHighsInf
    columna = {v.name: j for j, v in enumerate(variables)}
    lp = highspy.HighsLp()
    lp.num_col_, lp.num_row_ = len(variables), len(modelo.constraints)
    lp.col_cost_, lp.offset_ = [modelo.objective.get(v, 0.0) for v in variables], modelo.objective.constant
    lp.col_lower_ = [-infinito if v.lowBound is None else v.lowBound for v in variables]
    lp.col_upper_ = [infinito if v.upBound is None else v.upBound for v in variables]
    tipos = highspy.HighsVarType
    lp.integrality_ = [tipos.kInteger if v.cat == "Integer" else tipos.kContinuous for v in variables]
    inicio, columnas, coeficientes, minimos, maximos = [0], [], [], [], []
    for r in modelo.constraints.values():
        columnas += [columna[v.name] for v in r]
        coeficientes += r.values()
        inicio.append(len(columnas))
        minimos.append(-infinito if r.sense == pulp.LpConstraintLE else -r.constant)
        maximos.append(infinito if r.sense == pulp.LpConstraintGE else -r.constant)
    lp.row_lower_, lp.row_upper_ = minimos, maximos
    lp.a_matrix_.format_ = highspy.MatrixFormat.kRowwise
    lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_ = inicio, columnas, coeficientes
    return lp


def resolver_highs(
    modelo: pulp.LpProblem,
    semilla: int,
    brecha: float,
    limite_tiempo_s: float,
    hilos: int = 1,
    inicial: dict | None = None,
    limite_nodos: int | None = None,
) -> ResultadoSolver:
    """Resuelve con HiGHS. 'inicial' es una solución conocida (por nombre de variable) para partir de ella."""
    h, nombres = highspy.Highs(), [v.name for v in modelo.variables()]
    h.setOptionValue("output_flag", False)
    h.passModel(_a_highs(modelo))
    for opcion, valor in {
        "random_seed": semilla,
        "threads": hilos,
        "mip_rel_gap": brecha,
        "time_limit": float(limite_tiempo_s),
        **({"mip_max_nodes": limite_nodos} if limite_nodos else {}),
    }.items():
        h.setOptionValue(opcion, valor)
    if inicial:
        solucion = highspy.HighsSolution()
        solucion.col_value = [float(inicial[n]) for n in nombres]
        h.setSolution(solucion)
    inicio = perf_counter()
    h.run()
    tiempo = perf_counter() - inicio
    info, estado = h.getInfo(), h.getModelStatus()
    if info.primal_solution_status != 2:  # 2 = solución factible
        raise SolverSinSolucion(f"HiGHS terminó sin solución: {h.modelStatusToString(estado)}")
    valores = dict(zip(nombres, map(float, h.getSolution().col_value)))
    es_entero = any(v.cat == "Integer" for v in modelo.variables())
    objetivo = float(info.objective_function_value)
    textos = {
        highspy.HighsModelStatus.kOptimal: "dentro de la brecha" if es_entero else "óptimo",
        highspy.HighsModelStatus.kTimeLimit: "factible, límite de tiempo",
        highspy.HighsModelStatus.kSolutionLimit: "factible, límite de nodos",
    }
    return ResultadoSolver(
        solver=f"HiGHS {version('highspy')}",
        estado=textos.get(estado, h.modelStatusToString(estado)),
        objetivo=objetivo,
        cota=float(info.mip_dual_bound) if es_entero else objetivo,
        tiempo_s=tiempo,
        semilla=semilla,
        hilos=hilos,
        limite_tiempo_s=limite_tiempo_s,
        limite_nodos=limite_nodos,
        brecha_objetivo=brecha,
        nodos=int(info.mip_node_count) if es_entero else 0,
        valores=valores,
    )
