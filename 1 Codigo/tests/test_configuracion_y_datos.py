"""La configuración y los datos se revisan antes de calcular nada."""

import shutil
from dataclasses import replace

import pytest
import yaml

from src.comun.configuracion import ErrorDeConfiguracion, cargar_configuracion
from src.comun.datos import ErrorDeDatos, cargar_datos
from src.comun.registro import formato_chileno
from src.u4_programa.programar import Taller


def _guardar(cfg, carpeta):
    ruta = carpeta / "config.yaml"
    ruta.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return ruta


def test_falta_una_seccion(cfg, tmp_path):
    incompleta = {k: v for k, v in cfg.items() if k != "cierre"}
    with pytest.raises(ErrorDeConfiguracion, match="cierre"):
        cargar_configuracion(_guardar(incompleta, tmp_path))


def test_valor_imposible(cfg, tmp_path):
    mala = {**cfg, "solver": {**cfg["solver"], "brecha_plan": 0.5}}
    with pytest.raises(ErrorDeConfiguracion, match="brechas"):
        cargar_configuracion(_guardar(mala, tmp_path))


@pytest.mark.parametrize(
    "cambio, mensaje",
    [
        ({"vence_hora": 840}, "comillas"),  # así lee YAML un 14:00 sin comillas
        ({"llega_dia": 5, "llega_hora": "15:00"}, "vencer después"),
        ({"llega_dia": 1, "llega_hora": "07:00"}, "semana ya empezada"),
    ],
)
def test_pedido_urgente_imposible(cfg, tmp_path, cambio, mensaje):
    programa = {**cfg["programa"], "urgente": {**cfg["programa"]["urgente"], **cambio}}
    with pytest.raises(ErrorDeConfiguracion, match=mensaje):
        cargar_configuracion(_guardar({**cfg, "programa": programa}, tmp_path))


def test_estado_inicial_de_otra_linea(cfg, datos):
    programa = {**cfg["programa"], "estado_inicial": {"L1": "NEC-D15", "L2": None}}
    with pytest.raises(ErrorDeConfiguracion, match="NEC-D15"):
        Taller.desde_config({**cfg, "programa": programa}, datos)


def test_archivo_inexistente():
    with pytest.raises(FileNotFoundError):
        cargar_configuracion("config/no_existe.yaml")


def test_detecta_un_dato_modificado(rutas, tmp_path):
    copia = tmp_path / "datos"
    shutil.copytree(rutas.datos, copia)
    archivo = copia / "setups_cip.csv"
    archivo.write_text(archivo.read_text(encoding="utf-8").replace("2.4", "2.5"), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        cargar_datos(replace(rutas, datos=copia, raiz=tmp_path))


def test_detecta_un_archivo_que_falta(rutas, tmp_path):
    copia = tmp_path / "datos"
    shutil.copytree(rutas.datos, copia)
    (copia / "maestro_sku.csv").unlink()
    with pytest.raises(FileNotFoundError, match="maestro_sku"):
        cargar_datos(replace(rutas, datos=copia, raiz=tmp_path))


def test_el_costo_de_limpieza_sale_de_la_matriz(datos):
    assert datos.costo_cip_hora == 74_000
    pesos = datos.setups["costo_cip_clp"].where(datos.setups["familia_origen"] != "CIT", 1.0)  # una fila que no calza
    with pytest.raises(ErrorDeDatos, match="distintos costos"):
        replace(datos, setups=datos.setups.assign(costo_cip_clp=pesos)).costo_cip_hora


def test_formato_chileno():
    assert formato_chileno(1234567.891, 2) == "1.234.567,89"
    assert formato_chileno(-1500) == "−1.500"
    assert formato_chileno(-0.04, 1) == "0,0"
