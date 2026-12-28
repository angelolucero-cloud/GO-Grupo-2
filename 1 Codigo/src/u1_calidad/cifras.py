"""Cifras de calidad que se pueden citar en el informe."""

from __future__ import annotations

from ..comun.registro import formato_chileno as f


def anotar(citas) -> None:
    capacidad = citas.leer("capacidad")
    for c in capacidad[(capacidad["periodo"] == "Fase II") & (capacidad["nivel"] == "Global")].itertuples():
        clave, nombre = c.proceso.replace(" - ", "_").replace(" ", ""), c.proceso.replace(" - ", ", ").replace(".", ",")
        citas.cifra(f"cpk_{clave}", c.Cpk, "índice", f"Cpk de {nombre} en Fase II (Cp {f(c.Cp, 3)})", "capacidad", 3)
    for c in citas.leer("carta_p_resumen").itertuples():
        texto = f"Tasa de defectuosas de {c.linea} (carta p)"
        citas.cifra(f"tasa_defectuosas_{c.linea}", 100 * c.tasa_defectuosas, "%", texto, "carta_p_resumen", 4)
    p = citas.leer("pareto_defectos")
    texto = f"Defectos explicados por {p['causa'][0]} y {p['causa'][1]}"
    citas.cifra("pareto_dos_causas", p["pct_acumulado"][1], "%", texto, "pareto_defectos", 1)
    for c in citas.leer("parametros_calidad").itertuples():
        texto = f"Sobrellenado medio del formato de {f(c.formato_L, 1)} L"
        citas.cifra(f"sobrellenado_{c.formato_L}L", c.sobrellenado_mL_botella, "mL/botella", texto, "parametros_calidad", 3)
    fases = citas.leer("resumen_subgrupos", "fase")
    texto = f"Subgrupos con alguna señal en Fase II, de {f(fases.loc['II', 'subgrupos'])}"
    citas.cifra("senales_fase_2", fases.loc["II", "con_senal"], "subgrupos", texto, "resumen_subgrupos")

    tabla = "sobrellenado_escenarios"
    e = citas.leer(tabla, "escenario")
    base, costo = e.loc["Base (ventas de 52 semanas)"], e["costo_anual_clp"]
    citas.cifra("sobrellenado_litros", base["litros_anuales"], "L/año", "Litros regalados al año por sobrellenado", tabla)
    citas.cifra("sobrellenado_costo", base["costo_anual_clp"], "CLP/año", "Costo anual del sobrellenado", tabla)
    citas.cifra("sobrellenado_costo_min", costo["Combinado bajo"], "CLP/año", "Lo mismo, escenario bajo", tabla)
    citas.cifra("sobrellenado_costo_max", costo["Combinado alto"], "CLP/año", "Lo mismo, escenario alto", tabla)
    ahorro = base["costo_anual_clp"] - costo["L1 recentrada al nivel de Fase I"]
    citas.cifra("ahorro_recentrar_L1", ahorro, "CLP/año", "Ahorro anual si L1 vuelve al llenado de las semanas 1 y 2", tabla)
