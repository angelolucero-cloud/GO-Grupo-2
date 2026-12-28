"""Carga los CSV del caso, revisa que estén completos y confirma que nadie los modificó.

Los datos crudos no se corrigen a mano: cualquier limpieza se hace en el código de cada etapa.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

FAMILIAS = ("CIT", "FUN", "NEC")
LINEAS = ("L1", "L2")


class ErrorDeDatos(ValueError):
    """Los datos crudos están incompletos o alguien los modificó."""


COLUMNAS = {
    "maestro_sku.csv": [
        "sku",
        "familia",
        "formato_L",
        "botellas_por_caja",
        "litros_por_caja",
        "linea_envasado",
        "tasa_envasado_cajas_h",
        "costo_variable_caja_clp",
        "costo_inventario_caja_semana_clp",
        "penalidad_atraso_caja_semana_clp",
    ],
    "demanda_semanal.csv": ["semana", "fecha_lunes", "sku", "ventas_cajas", "dias_sin_stock", "promocion"],
    "calidad_llenado.csv": ["subgrupo", "fecha", "semana_registro", "turno", "linea", "sku", "formato_L", "hora", "volumen_mL"],
    "calidad_atributos.csv": [
        "fecha",
        "semana_registro",
        "turno",
        "linea",
        "n_inspeccionadas",
        "n_defectuosas",
        "causa_principal",
    ],
    "especificaciones_calidad.csv": ["formato_L", "nominal_mL", "LIE_mL", "LSE_mL", "limite_legal_inferior_mL"],
    "inventario_inicial.csv": [
        "sku",
        "inventario_inicial_cajas",
        "nivel_servicio_objetivo",
        "lead_time_jarabe_semanas",
        "lote_minimo_cajas",
    ],
    "capacidad_horizonte.csv": [
        "t",
        "horas_mezcla_regular",
        "horas_mezcla_extra_max",
        "tasa_mezcla_L_h",
        "cip_mezcla_horas",
        "horas_L1_regular",
        "horas_L1_extra_max",
        "horas_L2_regular",
        "horas_L2_extra_max",
        "costo_hora_extra_L2_clp",
        "costo_hora_extra_mezcla_clp",
    ],
    "setups_cip.csv": ["familia_origen", "familia_destino", "horas_limpieza_cip", "costo_cip_clp"],
    "compromisos_semana_focal.csv": [
        "orden",
        "sku",
        "familia",
        "linea_envasado",
        "cliente",
        "cantidad_comprometida_cajas",
        "dia_comprometido",
        "hora_comprometida",
        "peso_prioridad",
        "multa_atraso_clp_h",
    ],
}


@dataclass(frozen=True)
class Datos:
    """Las nueve tablas del caso, tal como vienen en datos/."""

    maestro: pd.DataFrame
    demanda: pd.DataFrame
    llenado: pd.DataFrame
    atributos: pd.DataFrame
    especificaciones: pd.DataFrame
    inventario: pd.DataFrame
    capacidad: pd.DataFrame
    setups: pd.DataFrame
    compromisos: pd.DataFrame

    @property
    def skus(self) -> list[str]:
        return sorted(self.maestro["sku"])

    @property
    def costo_cip_hora(self) -> float:
        """CLP por hora de limpieza, sacado de la matriz del caso: en todos los pares debe dar lo mismo."""
        por_hora = {round(c / h, 6) for h, c in zip(self.setups["horas_limpieza_cip"], self.setups["costo_cip_clp"]) if h > 0}
        if len(por_hora) != 1:
            raise ErrorDeDatos(f"setups_cip.csv trae distintos costos por hora de limpieza: {sorted(por_hora)}")
        return por_hora.pop()


def huella(ruta: Path) -> str:
    """SHA-256 del contenido. Ignora el tipo de salto de línea, que cambia entre Windows y Linux."""
    contenido = ruta.read_bytes().removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n")
    return hashlib.sha256(contenido).hexdigest()


def cargar_datos(rutas, registro=None, exigir_originales: bool = True) -> Datos:
    """Lee las nueve tablas. Falla con un mensaje claro si falta un archivo, una columna o cambió un dato."""
    tablas = {}
    for nombre, columnas in COLUMNAS.items():
        ruta = rutas.datos / nombre
        if not ruta.is_file():
            raise FileNotFoundError(f"Falta el archivo de datos {rutas.relativa(ruta)}")
        tabla = pd.read_csv(ruta, encoding="utf-8-sig")
        ausentes = [c for c in columnas if c not in tabla.columns]
        if ausentes:
            raise ErrorDeDatos(f"{nombre} no tiene las columnas {ausentes}")
        tablas[nombre] = tabla

    datos = Datos(
        maestro=tablas["maestro_sku.csv"],
        demanda=tablas["demanda_semanal.csv"].assign(fecha_lunes=lambda d: pd.to_datetime(d["fecha_lunes"])),
        llenado=tablas["calidad_llenado.csv"],
        atributos=tablas["calidad_atributos.csv"],
        especificaciones=tablas["especificaciones_calidad.csv"],
        inventario=tablas["inventario_inicial.csv"],
        capacidad=tablas["capacidad_horizonte.csv"],
        setups=tablas["setups_cip.csv"],
        compromisos=tablas["compromisos_semana_focal.csv"],
    )
    controles = _revisar_contenido(datos)
    esperadas = json.loads(rutas.huellas.read_text(encoding="utf-8"))
    cambiados = [n for n in COLUMNAS if huella(rutas.datos / n) != esperadas.get(n)]
    if exigir_originales:
        controles["los nueve CSV son los originales del caso (SHA-256)"] = (not cambiados, ", ".join(cambiados))
    for nombre, (cumple, detalle) in controles.items():
        if registro is not None:
            registro.controlar(nombre, cumple, detalle)
        elif not cumple:
            raise ErrorDeDatos(f"No se cumple: {nombre}. {detalle}")
    if registro is not None and not exigir_originales and cambiados:
        registro.avisar("datos modificados a propósito", ", ".join(cambiados))
    return datos


def _revisar_contenido(d: Datos) -> dict[str, tuple[bool, str]]:
    """Controles de estructura: claves únicas, conjuntos completos y valores posibles."""
    skus = set(d.maestro["sku"])
    por_sku = d.demanda.groupby("sku")["semana"]
    subgrupos = d.llenado.groupby("subgrupo").size()
    pares = set(zip(d.setups["familia_origen"], d.setups["familia_destino"]))
    return {
        "maestro con 9 SKU únicos, 3 familias y 2 líneas": (
            len(d.maestro) == len(skus) == 9
            and set(d.maestro["familia"]) == set(FAMILIAS)
            and set(d.maestro["linea_envasado"]) == set(LINEAS),
            "",
        ),
        "demanda sin duplicados SKU-semana y con las mismas semanas por SKU": (
            not d.demanda.duplicated(["sku", "semana"]).any()
            and set(d.demanda["sku"]) == skus
            and por_sku.nunique().nunique() == 1,
            f"{por_sku.nunique().iloc[0]} semanas",
        ),
        "cada subgrupo de llenado tiene 5 botellas y no hay faltantes": (
            subgrupos.eq(5).all() and d.llenado["volumen_mL"].notna().all(),
            f"{len(subgrupos)} subgrupos",
        ),
        "inventario, capacidad y matriz CIP completos": (
            set(d.inventario["sku"]) == skus
            and list(d.capacidad["t"]) == list(range(1, 14))
            and pares == {(a, b) for a in FAMILIAS for b in FAMILIAS}
            and len(d.setups) == 9,
            "",
        ),
        "pedidos en firme únicos, con SKU conocido y línea correcta": (
            d.compromisos["orden"].is_unique
            and (
                d.compromisos.merge(
                    d.maestro[["sku", "familia", "linea_envasado"]], on=["sku", "familia", "linea_envasado"]
                ).shape[0]
                == len(d.compromisos)
            ),
            f"{len(d.compromisos)} pedidos",
        ),
    }
