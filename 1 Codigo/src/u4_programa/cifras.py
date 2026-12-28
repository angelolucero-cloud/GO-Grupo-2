"""Cifras del programa que se pueden citar en el informe."""

from __future__ import annotations

from ..comun.datos import LINEAS
from ..comun.registro import formato_chileno as f
from .urgente import OPTIMA

REGLAS = ("EDD", "WSPT", "ATCS", "Campañas")


def anotar(citas) -> None:
    _programa(citas)
    _preparacion(citas)
    _firmeza(citas)
    _urgente(citas)


def _programa(citas) -> None:
    tabla = "comparacion_metodos"
    m, optimo = citas.leer(tabla, ["metodo", "linea"]), citas.leer("optimo_por_linea", "linea")
    for linea in LINEAS:
        p, o = m.loc[("Exacto", linea)], optimo.loc[linea]
        nota = "óptimo demostrado" if o["demostrado"] else f"cota ${f(o['cota_clp'])}"
        texto = f"Preparación más horas extra de {linea} en la semana 12 ({nota})"
        citas.cifra(f"programa_costo_{linea}", p["costo_clp"], "CLP", texto, tabla)
        citas.cifra(f"programa_extra_{linea}", p["extra_h"], "h", f"Horas extra de {linea} en la semana 12", tabla, 1)
        citas.cifra(f"programa_termino_{linea}", p["cmax"], "día y hora", f"Término de {linea} (Cmáx)", tabla)
    planta = m.loc[("Exacto", "Planta")]
    citas.cifra("programa_atraso_ponderado", planta["atraso_ponderado"], "h", "∑w·T del programa recomendado", tabla, 2)
    texto = "Pedidos atrasados en el programa recomendado"
    citas.cifra("programa_pedidos_atrasados", int(planta["pedidos_atrasados"]), "pedidos", texto, tabla)
    citas.cifra("programa_holgura_minima", planta["holgura_minima_h"], "h", "Holgura del pedido más apretado", tabla, 1)
    for regla in REGLAS:
        r = m.loc[(regla, "Planta")]
        texto = (
            f"Preparación con {regla} (∑w·T {f(r['atraso_ponderado'], 1)} h; pedidos atrasados {int(r['pedidos_atrasados'])}; "
            f"producción sin terminar {f(r['horas_sin_terminar'], 1)} h)"
        )
        citas.cifra(f"regla_{regla}_preparacion", r["preparacion_h"], "h", texto, tabla, 1)


def _preparacion(citas) -> None:
    tabla = "preparacion_requerida"
    r = citas.leer(tabla, "linea")
    for linea in LINEAS:
        texto = f"Horas de preparación que exige el programa en {linea}"
        citas.cifra(f"preparacion_requerida_{linea}", r.loc[linea, "requerida_h"], "h", texto, tabla, 1)
        texto = f"Horas de preparación si {linea} se programa por fecha (EDD)"
        citas.cifra(f"preparacion_por_fecha_{linea}", r.loc[linea, "por_fecha_h"], "h", texto, tabla, 1)
    c = citas.leer("campana_natural")
    texto = f"Orden de familias que menos limpieza exige ({f(c['limpieza_ida_h'][0], 1)} h de ida)"
    citas.cifra("campana_natural", c["orden"][0], "orden", texto, "campana_natural")
    texto = "Diferencia entre el mejor y el peor orden, por pasada"
    citas.cifra("campana_valor_por_pasada", c["ida_clp"].max() - c["ida_clp"].min(), "CLP", texto, "campana_natural")


def _firmeza(citas) -> None:
    lunes = citas.leer("estado_inicial")
    peor = lunes[(lunes["linea"] == "L1") & lunes["se_puede"]].sort_values("multas_clp").iloc[-1]
    texto = f"Multas si el lunes L1 amanece en {peor['estado_inicial']}"
    citas.cifra("L1_peor_estado_inicial", peor["multas_clp"], "CLP", texto, "estado_inicial")
    tabla = "robustez_tiempos"
    r = citas.leer(tabla)
    for x in r[r["turnos"].str.startswith("usando")].itertuples():
        texto = f"Horas que le sobran a {x.linea} en la semana 12, contando el turno extra"
        citas.cifra(f"margen_{x.linea}", x.horas_libres_de_la_semana, "h", texto, tabla, 1)
        texto = f"Cuánto pueden alargarse los tiempos de {x.linea} sin atrasos ni trabajo pendiente"
        citas.cifra(f"alargue_{x.linea}", x.alargue_maximo_pct, "%", texto, tabla, 1)


def _urgente(citas) -> None:
    tabla = "urgente_opciones"
    o = citas.leer(tabla)
    citas.cifra("urgente_jarabe", o["jarabe_necesario_L"][0], "L", "Jarabe que necesita el urgente", tabla)
    texto = "Costo de usar stock de seguridad una semana (penalización del modelo, no gasto)"
    citas.cifra("urgente_desde_bodega", o["costo_adicional_clp"][1], "CLP", texto, tabla)
    tabla = "urgente_respuestas"
    r = citas.leer(tabla, "respuesta")
    if OPTIMA not in r.index:  # no cabe en la semana
        return
    costo = r["costo_de_la_interrupcion_clp"]
    citas.cifra("urgente_costo", costo[OPTIMA], "CLP", "Costo de la interrupción volviendo a optimizar", tabla)
    texto = "Costo de la interrupción si se mete apenas se libera la línea"
    citas.cifra("urgente_costo_inmediato", costo["Meterlo apenas se libere la línea"], "CLP", texto, tabla)
    citas.cifra("urgente_termino", r.loc[OPTIMA, "termino_urgente"], "día y hora", "Término del pedido urgente", tabla)
    tabla = "urgente_desplazados"
    citas.cifra(
        "urgente_desplazados", int(citas.leer(tabla)["Se_movio"].sum()), "trabajos", "Trabajos que cambian de hora", tabla
    )
