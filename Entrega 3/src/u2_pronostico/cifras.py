"""Cifras del pronóstico que se pueden citar en el informe."""

from __future__ import annotations

from ..comun.registro import formato_chileno as f


def anotar(citas) -> None:
    tabla = "eleccion_reconciliacion"
    eleccion = citas.leer(tabla)
    interna, externa = (eleccion[eleccion["criterio"].str.startswith(c)] for c in ("INTERNA", "EXTERNA"))
    metodo = interna.sort_values(["WAPE_pct", "MASE"])["metodo"].iloc[0]
    citas.cifra("metodo_reconciliacion", metodo, "método", "Método elegido solo con ventanas internas", tabla)
    for m in interna.itertuples():
        texto = f"Error por SKU (WAPE) de {m.metodo} en ventanas internas: decide"
        citas.cifra(f"wape_interno_{m.metodo}", m.WAPE_pct, "%", texto, tabla, 2)
    for m in externa.itertuples():
        texto = f"Error por SKU (WAPE) de {m.metodo} en ventanas externas: solo informa"
        citas.cifra(f"wape_externo_{m.metodo}", m.WAPE_pct, "%", texto, tabla, 2)
    planta = citas.leer("evaluacion_externa", ["nodo", "metodo"]).loc[("Planta", metodo), "WAPE_pct"]
    texto = f"Error de la planta completa con {metodo}, ventanas externas"
    citas.cifra("wape_externo_planta", planta, "%", texto, "evaluacion_externa", 2)
    for n in citas.leer("dos_numeros").itertuples():
        citas.cifra(
            f"wape_numero {n.numero}", n.WAPE_pct, "%", f"Error por SKU en ventanas externas: {n.numero}", "dos_numeros", 2
        )

    for a in citas.leer("auditoria_sigma").itertuples():
        cual = {"Original": "original", "Sin el": "usada"}.get(a.alternativa.split(" (")[0].split(" registro")[0])
        if cual:
            texto = f"σ̂ de {a.sku} a {a.horizonte} semanas, {cual} (stock de seguridad {f(a.stock_seguridad_cajas)} cajas)"
            citas.cifra(f"sigma_{a.sku}_h{a.horizonte}_{cual}", a.sigma_cajas, "cajas", texto, "auditoria_sigma")
    r = citas.leer("auditoria_sigma_registro").iloc[0]
    texto = f"Venta de {r['sku']} en la semana {r['semana']}, {f(r['veces_la_mediana'], 1)} veces sus vecinas"
    citas.cifra("registro_auditado", r["venta_cajas"], "cajas", texto, "auditoria_sigma_registro")

    demanda = citas.leer("tabla_traspaso")["pronostico_cajas"].sum()
    citas.cifra("demanda_13_semanas", demanda, "cajas", "Demanda pronosticada del horizonte", "tabla_traspaso")
    cobertura = citas.leer("cobertura_intervalos", ["nodo", "nivel"]).loc[("Planta", 95), "cobertura_pct"]
    texto = "Cobertura real del intervalo del 95 % para la planta"
    citas.cifra("cobertura_95_planta", cobertura, "%", texto, "cobertura_intervalos", 2)
    texto = "Combinaciones de SKU, modelo, censura y picos evaluadas"
    citas.cifra("modelos_probados", len(citas.leer("metricas_modelos")), "combinaciones", texto, "metricas_modelos")
