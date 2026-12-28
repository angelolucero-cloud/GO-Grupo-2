"""El método exacto se compara con fuerza bruta y el verificador debe rechazar programas rotos."""

from dataclasses import replace
from itertools import permutations, product
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from src.comun.configuracion import ErrorDeConfiguracion
from src.u4_programa import exacto, horas_extra, reglas, segunda_opinion, urgente as urg
from src.u4_programa.calendario import Calendario
from src.u4_programa.simulador import simular, tabla_bloques
from src.u4_programa.trabajos import HORA, a_ms, a_tabla, reloj, texto_reloj
from src.u4_programa.verificador import ProgramaInvalido, VerificadorDePrograma, exigir_valido

TARIFA = 168_000.0


@pytest.fixture(scope="module")
def corto():
    """Dos horas al día y una extra: obliga a partir trabajos y a mover limpiezas al día siguiente."""
    return Calendario("L1", a_ms(8), (a_ms(2),) * 5, (a_ms(1),) * 5, (a_ms(1),) * 5)


# ---------------------------------------------------------------- calendario
def test_reloj_ida_y_vuelta():
    assert texto_reloj(reloj(2, "14:00")) == "martes 14:00"


def test_terminar_justo_al_cierre_es_ese_dia(corto):
    assert texto_reloj(corto.reloj_termino(a_ms(3))) == "lunes 11:00"
    assert texto_reloj(corto.reloj_inicio(a_ms(3))) == "martes 08:00"


def test_la_limpieza_no_se_parte(corto):
    assert corto.acomodar_preparacion(a_ms(2), a_ms(1.5)) == a_ms(3)  # no cabe el lunes: parte el martes
    assert corto.acomodar_preparacion(a_ms(2), a_ms(1.0)) == a_ms(2)  # cabe justo
    assert corto.acomodar_preparacion(a_ms(14.5), a_ms(1.0)) is None  # ya no queda semana


# ---------------------------------------------------------------- método exacto
def _instancia(azar, trabajos, linea, n):
    """Trabajos reales acortados, con fechas y pesos al azar."""
    elegidos = azar.choice(len(trabajos[linea]), size=n, replace=False)
    salida = []
    for i in elegidos:
        j = trabajos[linea][i]
        vence = None if azar.random() < 0.25 else reloj(int(azar.integers(1, 6)), f"{int(azar.integers(8, 12)):02d}:00")
        peso = 0.0 if vence is None else float(azar.integers(1, 6))
        salida.append(
            replace(j, duracion=a_ms(round(float(azar.uniform(0.2, 1.8)), 2)), vence=vence, peso=peso, multa_hora=26_000 * peso)
        )
    return salida


@pytest.mark.parametrize("linea", ["L1", "L2"])
def test_el_exacto_contra_todas_las_secuencias(trabajos, cambios, corto, linea):
    """Fuerza bruta con 5 trabajos y turnos de 2 h: mismo atraso mínimo, la cota nunca miente y lo que se declara óptimo lo es."""
    azar, comparados, iguales = np.random.default_rng(2026), 0, 0
    for _ in range(25):
        lista, estado = _instancia(azar, trabajos, linea, 5), None if azar.random() < 0.5 else trabajos[linea][0].sku
        todos = [horas_extra.extra_minima(list(o), corto, cambios, estado) for o in permutations(lista)]
        completos = [(round(p.atraso_ponderado, 6), p.costo_preparacion + p.horas_extra * TARIFA) for p in todos if p.completo]
        optimo = exacto.optimizar(lista, corto, cambios, TARIFA, estado, tope_atraso=1e6)
        if not completos:
            assert optimo is None
            continue
        atraso, costo = min(completos)
        assert optimo.programa.atraso_ponderado == pytest.approx(atraso, abs=1e-6)
        assert optimo.cota <= costo + 1 and optimo.costo >= costo - 1
        assert not optimo.demostrado or optimo.costo == pytest.approx(costo, abs=1.0)
        comparados, iguales = comparados + 1, iguales + (abs(optimo.costo - costo) < 1)
    assert iguales >= 0.95 * comparados > 0  # aunque no lo demuestre, casi siempre lo encuentra


def test_el_reparto_de_horas_extra_es_el_mejor_posible(trabajos, corto):
    """Para un orden fijo se prueban todos los repartos de media en media hora: ninguno usa menos horas extra."""
    azar, probados = np.random.default_rng(2026), 0
    for _ in range(60):
        limpieza = {(a, b): float(azar.choice([0.5, 1, 1.5, 2])) for a in "ABC" for b in "ABC" if a != b}
        cambios = SimpleNamespace(
            partes=lambda a, b, h=limpieza: (h.get((a, b), 0.0), 0.0), costo=lambda a, b, h=limpieza: 1000 * h.get((a, b), 0.0)
        )
        orden = [
            replace(j, sku=str(azar.choice(list("ABC"))), duracion=a_ms(float(azar.choice([0.5, 1, 1.5, 2]))))
            for j in _instancia(azar, trabajos, "L1", 5)
        ]
        completo = simular(orden, corto, cambios)
        if not completo.completo:
            continue
        repartos = [tuple(a_ms(m / 2) for m in medias) for medias in product(range(3), repeat=5)]
        posibles = [(simular(orden, replace(corto, extra=r), cambios), sum(r)) for r in repartos]
        sirve = lambda p: p.completo and p.atraso_ponderado <= completo.atraso_ponderado + 1e-9
        elegido = horas_extra.extra_minima(orden, corto, cambios)
        assert sirve(elegido) and sum(elegido.calendario.extra) == min(total for p, total in posibles if sirve(p))
        probados += 1
    assert probados > 20


def test_la_segunda_opinion_coincide_tambien_si_la_linea_no_parte_lista(cfg, trabajos, taller):
    """Programación dinámica y modelo disyuntivo, con una semana corta y la línea en funcionales."""
    semana = taller.con(lunes={"L1": "FUN-B05", "L2": None})
    cortos = [replace(j, duracion=j.duracion // 2) for j in trabajos["L1"][:6]]
    optimo, opinion = semana.mejor_programa("L1", cortos), segunda_opinion.pedir("L1", cortos, semana, cfg["solver"], 2026)
    assert opinion.atraso.objetivo == pytest.approx(optimo.programa.atraso_ponderado, abs=1e-6)
    assert opinion.costo.objetivo == pytest.approx(optimo.costo, abs=5)


def test_ninguna_regla_le_gana_al_exacto(cfg, trabajos, taller):
    optimo = taller.mejor_programa("L1", trabajos["L1"])
    assert optimo.demostrado and optimo.programa.atraso_ponderado == 0
    for p in taller.reglas("L1", trabajos["L1"], cfg["programa"]["atcs"]).values():
        assert not p.completo or p.atraso_ponderado > 0 or p.costo(TARIFA) >= optimo.costo


# ---------------------------------------------------------------- verificador
@pytest.fixture(scope="module")
def programa_valido(trabajos, taller):
    """Campaña por familia en L1: tiene limpiezas y trabajos partidos entre días."""
    return taller.simular("L1", reglas.campanas(trabajos["L1"], ("CIT", "FUN", "NEC"), taller.cambios))


@pytest.fixture(scope="module")
def revisar(cfg, datos, congelado, trabajos):
    verificador = VerificadorDePrograma(datos, cfg["plan"], cfg["programa"], congelado[congelado["Linea"] == "L1"])

    def correr(bloques: pd.DataFrame) -> pd.Series:
        tabla, _ = verificador.revisar(bloques, a_tabla({"L1": trabajos["L1"]}), {"L1": None}, {"L1": TARIFA})
        return tabla.set_index("revision")["cumple"]

    return correr


def _limpieza(b):
    return b.index[b["Actividad"] == "Limpieza CIP"][0]


def _solapar(b):
    b.loc[1, ["inicio_ms", "fin_ms"]] -= HORA


def _borrar_limpieza(b):
    b.drop(index=_limpieza(b), inplace=True)


def _limpieza_al_reves(b):
    b.loc[_limpieza(b), "fin_ms"] = b.loc[_limpieza(b), "inicio_ms"] + round(2.4 * HORA)  # la matriz pide 1,0 h de CIT a FUN


def _fuera_de_turno(b):
    b.loc[b.index[-1], "fin_ms"] += 6 * HORA


def _producir_menos(b):
    b.loc[b.index[-1], "fin_ms"] -= HORA


def _separar_limpieza(b):
    i = _limpieza(b)
    b.loc[i, ["inicio_ms", "fin_ms"]] += 30 * HORA


@pytest.mark.parametrize(
    "romper, falla",
    [
        (_solapar, "Nada se solapa en una línea"),
        (_borrar_limpieza, "Cada limpieza es la que pide la matriz, en su sentido"),
        (_limpieza_al_reves, "Cada limpieza es la que pide la matriz, en su sentido"),
        (_fuera_de_turno, "Todo cae dentro de los turnos"),
        (_producir_menos, "Cada trabajo se produce completo"),
        (_separar_limpieza, "La preparación no se parte y va justo antes de producir"),
    ],
)
def test_el_verificador_rechaza_un_programa_roto(programa_valido, revisar, romper, falla):
    bloques = tabla_bloques([programa_valido])
    assert revisar(bloques).all()
    roto = bloques.copy()
    romper(roto)
    assert not revisar(roto)[falla]


def test_un_programa_invalido_detiene_todo():
    with pytest.raises(ProgramaInvalido):
        exigir_valido(pd.DataFrame([{"revision": "Nada se solapa en una línea", "cumple": False, "detalle": "x"}]), "Programa")


# ---------------------------------------------------------------- pedido urgente
def test_el_urgente_no_toca_lo_ya_hecho(cfg, congelado, trabajos, taller):
    base = taller.simular("L2", reglas.campanas(trabajos["L2"], ("CIT", "FUN", "NEC"), taller.cambios))
    pedido = urg.Pedido.desde_config(cfg["programa"]["urgente"], congelado)
    foto = urg.tomar_foto(base, taller.turnos["L2"], pedido.llega)
    respuestas = urg.reprogramar(base, foto, pedido.trabajo, taller)
    hecho = {b for b in base.bloques if b.fin <= pedido.llega}
    assert hecho
    for p in respuestas.values():
        assert hecho <= set(p.bloques)
        assert {j.id for j in p.orden} == {j.id for j in base.orden} | {pedido.trabajo.id}
    mejor = respuestas[urg.OPTIMA]
    assert all(mejor.costo(TARIFA) <= p.costo(TARIFA) + 1 for p in respuestas.values() if p.completo)


def test_un_urgente_que_no_cabe_se_informa_y_no_se_programa(cfg, congelado, trabajos, taller):
    """A L1 casi no le sobran horas: 300 cajas más no caben en ningún orden."""
    base = taller.mejor_programa("L1", trabajos["L1"]).programa
    pedido = urg.Pedido.desde_config({**cfg["programa"]["urgente"], "sku": "CIT-L05", "cajas": 300}, congelado)
    foto = urg.tomar_foto(base, taller.turnos["L1"], pedido.llega)
    respuestas = urg.reprogramar(base, foto, pedido.trabajo, taller)
    assert urg.OPTIMA not in respuestas
    assert (urg.tabla_respuestas(base, respuestas, pedido.trabajo, TARIFA)["horas_sin_terminar"] > 0).all()


def test_el_urgente_debe_ser_de_un_producto_de_la_semana(cfg, congelado):
    with pytest.raises(ErrorDeConfiguracion, match="urgente"):
        urg.Pedido.desde_config({**cfg["programa"]["urgente"], "sku": "NO-EXISTE"}, congelado)
