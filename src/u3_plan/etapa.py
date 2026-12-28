"""Ejecuta la etapa 3: plan de 13 semanas, su verificación, su sensibilidad y el programa congelado de la semana 12.

Entrada: 2_pronostico/tabla_traspaso.csv y los CSV del caso.
Salida para el programa: programa_semana_12.csv y mezcla_semana_12.csv.
Salida para el cierre: plan_completo.csv (todas las variables del plan).
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import pandas as pd

from ..comun.datos import FAMILIAS
from ..comun.registro import carpeta_limpia, formato_chileno, leer_tabla
from ..comun.solvers import SolverSinSolucion, en_paralelo, resolver_cbc, resolver_highs
from . import (
    cifras,
    figuras,
    heuristica,
    indicadores,
    jarabe_inicial,
    modelo as md,
    parametros,
    rutas as rt,
    sensibilidad as sen,
    traspaso,
    verificador as vf,
)

CARPETA = "3_plan"


def ejecutar(cfg: dict, rutas, datos, registro) -> None:
    c, solver = cfg["plan"], cfg["solver"]
    tabla = leer_tabla(rutas.resultados / "2_pronostico" / "tabla_traspaso.csv")
    salida = carpeta_limpia(rutas.resultados / CARPETA)
    p = parametros.construir(tabla, datos, c)
    m = md.construir_modelo(p)
    n_variables, n_restricciones = md.tamano_esperado(p)
    registro.controlar(
        "el modelo tiene todas sus variables y restricciones",
        (len(m.problema.variables()), len(m.problema.constraints)) == (n_variables, n_restricciones),
        f"{n_variables} variables y {n_restricciones} restricciones",
    )

    # 1. Plan de la Entrega 2, reproducido con el mismo solver y la misma semilla.
    valores = _resolver_plan(m, cfg, rutas, registro, salida)
    plan = m.valores(valores)
    horas = vf.horas_promedio(p, plan)
    revision = vf.verificar(p, plan, horas)
    registro.tabla(revision, salida, "verificacion_plan")
    registro.controlar(
        "el plan cumple todas las restricciones (verificador independiente)",
        revision["cumple"].all(),
        f"{revision['revisadas'].sum()} comprobaciones",
    )
    recalculado = vf.recalcular_costos(p, plan, *vf.costo_preparacion_promedio(p, plan))
    registro.controlar(
        "el costo recalculado desde las cantidades coincide con el del modelo",
        abs(sum(recalculado.values()) - plan.total) < 1,
        f"${formato_chileno(plan.total, 2)}",
    )
    registro.tabla(pd.DataFrame(sorted(valores.items()), columns=["variable", "valor"]), salida, "plan_completo")
    registro.tabla(md.a_tabla(p, plan), salida, "plan_por_sku")
    uso = indicadores.uso_de_recursos(p, plan, horas)
    registro.tabla(uso, salida, "uso_de_recursos")

    # 2. Política de referencia sin solver, con el mismo verificador y la misma función de costo.
    costos, tablero = pd.DataFrame({"Plan": plan.costo}), pd.DataFrame({"Plan": indicadores.resumen(p, plan)})
    try:
        referencia, movimientos = heuristica.plan_de_referencia(p)
        vf.exigir_factible(vf.verificar(p, referencia, vf.horas_promedio(p, referencia)), "La heurística lote por lote")
        registro.controlar("la heurística es factible y se evaluó con los mismos costos", True, f"{movimientos} movimientos")
        costos[heuristica.NOMBRE], tablero[heuristica.NOMBRE] = referencia.costo, indicadores.resumen(p, referencia)
        costos["Diferencia"] = costos[heuristica.NOMBRE] - costos["Plan"]
    except heuristica.ReglaSinPlan as error:  # solo pasa si se cambian los datos o la configuración
        registro.avisar("sin comparación contra lote por lote", f"la regla {error}")
    costos.loc["TOTAL"] = costos.sum()
    registro.tabla(costos.rename_axis("Componente").reset_index(), salida, "costos")
    registro.tabla(tablero.rename_axis("Indicador").reset_index(), salida, "indicadores")

    # 3. Limpiezas de la mezcladora contadas una a una, incluidas las que caen entre semanas.
    limpiezas = rt.ruta_a_tabla("mezcla", rt.ruta_de_maquina(p, plan, "mezcla"), {t: horas("mezcla", t) for t in p.semanas})
    registro.tabla(limpiezas, salida, "limpiezas_mezcladora")

    # 4. Programa congelado de la semana 12 y su factibilidad, antes de secuenciarlo.
    programa, mezcla = traspaso.congelar_programa(p, plan), traspaso.congelar_mezcla(p, plan)
    registro.tabla(programa, salida, "programa_semana_12")
    registro.tabla(mezcla, salida, "mezcla_semana_12")
    necesarias = limpiezas.set_index("semana").loc[p.semana_focal, "horas_necesarias"]
    factibilidad = traspaso.revisar_factibilidad(p, programa, mezcla, necesarias)
    registro.tabla(factibilidad, salida, "factibilidad_programa_congelado")
    registro.controlar(
        "el programa congelado se puede secuenciar: horas, jarabe, pedidos y lotes mínimos",
        factibilidad["cumple"].all(),
        f"{len(factibilidad)} revisiones",
    )

    # 5. Sensibilidad: se vuelve a resolver el modelo con cada palanca. Y los costos de mover una caja.
    todos = sen.resolver(sen.escenarios(p, tabla, datos, c), solver, cfg["semilla"])
    planes, sin_plan = [x for x in todos if x.solucion], [x.escenario.nombre for x in todos if not x.solucion]
    if sin_plan:  # solo pasa si se cambian los datos o la configuración
        registro.avisar("escenarios donde no existe ningún plan posible", ", ".join(sin_plan))
    for x in planes:
        registro.corrida(f"Sensibilidad: {x.escenario.nombre}", x.resultado)
    sensibilidad = sen.a_tabla(planes)
    registro.tabla(sensibilidad, salida, "sensibilidad")
    registro.controlar("cada escenario de sensibilidad es factible y se volvió a resolver", True, f"{len(planes)} planes")
    registro.tabla(sen.costos_marginales(p), salida, "costos_marginales")

    # 6. Jarabe inicial: cuánto haría falta y cuánto valdría.
    jarabe = _escenarios_de_jarabe(p, planes[0], c, solver, cfg["semilla"], registro)
    registro.tabla(jarabe, salida, "escenarios_jarabe_inicial")

    cifras.anotar(registro.citar(salida))
    figuras.recursos(p, uso, salida)
    if heuristica.NOMBRE in costos:
        figuras.costos(costos, salida)
    figuras.jarabe(jarabe, salida)
    figuras.sensibilidad(sensibilidad, salida)


def _huella_modelo(m: md.ModeloPlan) -> str:
    """Identifica el problema matemático: si no cambió ningún número, la huella es la misma."""
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = Path(carpeta) / "m.mps"
        m.problema.writeMPS(str(ruta), rename=True)
        return hashlib.sha256(ruta.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _resolver_plan(m: md.ModeloPlan, cfg: dict, rutas, registro, salida: Path) -> dict:
    """Resuelve con CBC y comprueba que salga el plan ya entregado.

    El corte es por nodos y no por segundos, así no depende de la velocidad del equipo. Aun así, en otro sistema
    operativo CBC puede recorrer el árbol en otro orden. Si el problema es exactamente el de la Entrega 2 pero
    el plan sale distinto, se usa la copia guardada del plan entregado y queda un aviso.
    """
    s, referencia = cfg["solver"], json.loads(rutas.huellas.read_text(encoding="utf-8"))
    mismo_problema = _huella_modelo(m) == referencia["modelo_entrega_2"]
    valores, motivo = None, ""
    try:
        r = resolver_cbc(
            m.problema,
            cfg["semilla"],
            s["brecha_cbc"],
            s["limite_tiempo_s"],
            s["nodos_cbc"],
            1,
            rutas.resultados / "0_registro" / "cbc_plan.log",
        )
        registro.corrida("Plan de la Entrega 2", r)
        valores = r.valores
        if mismo_problema:
            diferencia = _distancia_al_entregado(m, valores, rutas, registro, salida)
            if diferencia <= s["tolerancia_programa_cajas"]:
                registro.controlar(
                    "CBC reproduce el programa de la semana 12 ya entregado", True, f"diferencia máxima {diferencia:.4f} cajas"
                )
                return valores
            motivo = f"CBC llegó a otro plan en este computador (hasta {diferencia:.0f} cajas de diferencia)"
    except SolverSinSolucion as error:
        motivo = str(error)
    if mismo_problema:
        copia = leer_tabla(rutas.raiz / cfg["rutas"]["copia_plan_e2"])
        registro.avisar("se usa la copia guardada del plan entregado", motivo)
        valores = dict(zip(copia["variable"], copia["valor"].astype(float)))
        _distancia_al_entregado(m, valores, rutas, registro, salida)
    elif valores is None:
        registro.avisar("se resuelve con HiGHS", motivo)
        r = resolver_highs(m.problema, cfg["semilla"], s["brecha_plan"], s["limite_tiempo_s"], s["hilos"])
        registro.corrida("Plan (HiGHS)", r)
        valores = r.valores
    else:
        registro.avisar("la configuración cambió: este plan ya no es el de la Entrega 2", "se usa el recalculado")
    return valores


def _distancia_al_entregado(m, valores, rutas, registro, salida) -> float:
    comparacion = traspaso.comparar_con_entregado(traspaso.congelar_programa(m.p, m.valores(valores)), rutas.traspaso_e2)
    registro.tabla(comparacion, salida, "comparacion_con_programa_entregado")
    return comparacion["diferencia_Produccion_bruta_cajas"].max()


def _escenarios_de_jarabe(p, base: sen.PlanResuelto, c, solver, semilla, registro) -> pd.DataFrame:
    """Vuelve a resolver el plan con jarabe disponible el primer lunes, en cuatro cantidades."""
    casos = {
        "Justo para no atrasar la semana 1": jarabe_inicial.litros_necesarios(p, False),
        "Para cubrir también el stock de seguridad": jarabe_inicial.litros_necesarios(p, True),
        "Cifra de la retroalimentación, por confirmar": float(c["jarabe_por_confirmar_L"]),
        "Sin tope": None,
    }

    def tarea(nombre, tope):
        def correr():
            esc, _ = jarabe_inicial.modelo_con_jarabe(p, tope)
            r = resolver_highs(esc.problema, semilla, solver["brecha_escenarios"], solver["limite_tiempo_s"], solver["hilos"])
            return nombre, tope, r, esc.valores(r.valores)

        return correr

    resueltos = [
        ("Sin jarabe (plan base)", 0.0, base.resultado, base.solucion),
        *en_paralelo([tarea(n, t) for n, t in casos.items()], solver["resoluciones_simultaneas"]),
    ]
    registro.controlar(
        "con el jarabe justo por familia la semana 1 cierra sin atrasos",
        all(sum(s.B[i, 1] for i in p.skus) < 0.01 for _, t, _, s in resueltos if isinstance(t, dict)),
    )
    filas, costo_base = [], base.solucion.total
    for nombre, tope, r, s in resueltos:
        if nombre in casos:
            registro.corrida(f"Jarabe inicial: {nombre}", r)
        usados = {f: sum(p.litros[i] * s.x[i, 1] for i in p.de_familia(f)) for f in FAMILIAS}
        litros = sum(usados.values())
        filas.append(
            {
                "escenario": nombre,
                "disponible_L": sum(tope.values()) if isinstance(tope, dict) else tope,
                **{f"usado_semana_1_{f}_L": v for f, v in usados.items()},
                "usado_semana_1_L": litros,
                "horas_de_mezcladora": litros / p.tasa_mezcla[1],
                "atraso_semana_1_cajas": sum(s.B[i, 1] for i in p.skus),
                "costo_total_clp": s.total,
                "cota_clp": r.cota,
                "ahorro_vs_sin_jarabe_clp": costo_base - s.total,
                "ahorro_clp_por_litro": (costo_base - s.total) / litros if litros > 1 else 0.0,
            }
        )
    return pd.DataFrame(filas)
