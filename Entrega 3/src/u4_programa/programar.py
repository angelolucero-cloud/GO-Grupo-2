"""El taller de la semana focal: sus reglas (turnos, limpiezas, tarifas, pedidos) y cómo se programa con ellas.

Lo comparten la etapa 4, que programa la semana 12, y la etapa 5: el plan corregido pregunta aquí cuántas horas exige
SU semana 12. Así las dos usan exactamente las mismas reglas.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import pandas as pd

from ..comun.cambios import Cambios
from ..comun.configuracion import ErrorDeConfiguracion
from ..comun.datos import LINEAS
from .calendario import Calendario
from .exacto import Optimo, con_mas_holgura, optimizar
from .horas_extra import extra_minima
from .reglas import atcs, clave_de_calidad, edd, evaluar_campanas, wspt
from .simulador import Programa, simular
from .trabajos import HORA, Trabajo, construir_trabajos


@dataclass(frozen=True)
class Taller:
    """Todo lo que se necesita para programar la semana, por línea."""

    semana: int
    turnos: dict[str, Calendario]
    cambios: Cambios
    estrictos: Cambios  # los mismos cambios, pero sumando el formato al CIP: solo se usan para desempatar
    tarifa: dict[str, float]  # CLP por hora extra
    pedidos: pd.DataFrame
    lunes: dict[str, str | None]  # producto con que amanece la línea; None = lista para el primer trabajo

    @classmethod
    def desde_config(cls, cfg: dict, datos) -> "Taller":
        plan, programa = cfg["plan"], cfg["programa"]
        propia = dict(zip(datos.maestro["sku"], datos.maestro["linea_envasado"]))
        ajenos = [s for linea, s in programa["estado_inicial"].items() if s and propia.get(s) != linea]
        if ajenos:
            raise ErrorDeConfiguracion(f"programa.estado_inicial: {', '.join(ajenos)} no se envasa en esa línea.")
        tarifa_l2 = float(datos.capacidad.set_index("t").loc[plan["semana_focal"], "costo_hora_extra_L2_clp"])
        return cls(
            semana=plan["semana_focal"],
            turnos={linea: Calendario.desde_config(linea, programa["calendario"][linea]) for linea in LINEAS},
            cambios=Cambios.desde_datos(datos, plan, programa["sumar_formato_al_cip"]),
            estrictos=Cambios.desde_datos(datos, plan, True),
            # El caso no trae tarifa para L1: se usa la de L2 por el factor de la configuración.
            tarifa={"L1": tarifa_l2 * plan["factor_tarifa_extra_L1"], "L2": tarifa_l2},
            pedidos=datos.compromisos,
            lunes=dict(programa["estado_inicial"]),
        )

    def con(self, **cambios) -> "Taller":
        """Copia con algo distinto. Por ejemplo, taller.con(lunes={"L1": "NEC-D05", "L2": None})."""
        return replace(self, **cambios)

    def trabajos(self, cantidades: pd.DataFrame) -> dict[str, list[Trabajo]]:
        return construir_trabajos(cantidades, self.pedidos)

    def simular(self, linea: str, orden: list[Trabajo]) -> Programa:
        return simular(orden, self.turnos[linea], self.cambios, self.lunes[linea])

    def con_extra_minima(self, linea: str, orden: list[Trabajo]) -> Programa:
        return extra_minima(orden, self.turnos[linea], self.cambios, self.lunes[linea])

    def reglas(self, linea: str, trabajos: list[Trabajo], grilla: dict) -> dict[str, Programa]:
        """Las cuatro reglas de despacho. A cada una se le cobran solo las horas extra que de verdad necesita."""
        turno, lunes = self.turnos[linea], self.lunes[linea]
        ordenes_atcs = [atcs(trabajos, turno, self.cambios, k1, k2, lunes) for k1 in grilla["k1"] for k2 in grilla["k2"]]
        elegidos = {
            "EDD": self.simular(linea, edd(trabajos)),
            "WSPT": self.simular(linea, wspt(trabajos)),
            "ATCS": min((self.simular(linea, o) for o in ordenes_atcs), key=clave_de_calidad),
            "Campañas": min(evaluar_campanas(trabajos, turno, self.cambios, lunes).values(), key=clave_de_calidad),
        }
        return {regla: self.con_extra_minima(linea, p.orden) for regla, p in elegidos.items()}

    def mejor_programa(self, linea: str, trabajos: list[Trabajo]) -> Optimo | None:
        """Menor ∑w·T y después menor costo. El atraso de la mejor regla simple sirve de tope para podar la búsqueda."""
        turno, lunes = self.turnos[linea], self.lunes[linea]
        simples = [*evaluar_campanas(trabajos, turno, self.cambios, lunes).values(), self.simular(linea, edd(trabajos))]
        tope = min((p.atraso_ponderado for p in simples if p.completo), default=1e6)
        return optimizar(trabajos, turno, self.cambios, self.tarifa[linea], lunes, tope_atraso=tope)

    def desempatar(self, linea: str, trabajos: list[Trabajo], optimo: Optimo) -> Programa:
        """Hay varios programas de igual costo. Se elige el que resiste mejor lo que no sabemos.

        1) El enunciado no dice si al cambiar de familia y de formato a la vez se suma el cambio de formato. Si existe
           un programa del mismo costo que evita esos cambios dobles, se prefiere.
        2) Entre esos, el que deja más holgura al pedido más apretado.
        """
        turno, lunes = self.turnos[linea], self.lunes[linea]
        atraso = optimo.programa.atraso_ponderado
        o = optimizar(trabajos, turno, self.estrictos, self.tarifa[linea], lunes, tope_atraso=atraso)
        sin_dobles = o is not None and abs(o.costo - optimo.costo) < 1
        elegido = (
            con_mas_holgura(trabajos, o, self.estrictos, lunes)
            if sin_dobles
            else con_mas_holgura(trabajos, optimo, self.cambios, lunes)
        )
        return simular(elegido.orden, elegido.calendario, self.cambios, lunes)

    def lo_que_exige(self, p: Programa) -> tuple[float, float, str]:
        """(horas, pesos, producto del viernes) que el plan debe reservar para que este programa quepa y su costo calce.

        Horas: preparación más espera. Pesos: preparación, multas y las horas extra que el plan no alcanza a ver.
        """
        horas = p.horas_preparacion + horas_de_espera(p)
        visibles = max(0.0, _trabajadas(p) + horas_de_espera(p) - _regulares(p))
        pesos = p.costo_preparacion + p.multas + self.tarifa[p.linea] * (p.horas_extra - visibles)
        return horas, pesos, p.orden[-1].sku


def horas_de_espera(p: Programa) -> float:
    """Horas extra que el plan no ve: la línea queda parada porque una limpieza no cabe ese día, o una fecha obliga a
    trabajar de noche el martes aunque el viernes sobre tiempo. El plan solo compara horas de la semana completa.
    """
    return max(0.0, p.horas_extra - max(0.0, _trabajadas(p) - _regulares(p)))


def _trabajadas(p: Programa) -> float:
    return sum(j.duracion for j in p.orden) / HORA + p.horas_preparacion


def _regulares(p: Programa) -> float:
    return sum(p.calendario.regular) / HORA
