"""Deja constancia de todo lo que hace main.py.

En resultados/0_registro quedan tres tablas:
  registro_etapas.csv     qué etapa corrió, cuánto demoró y si terminó bien
  registro_corridas.csv   cada solución de un solver: semilla, límites, estado, objetivo, cota, brecha y tiempo
  registro_controles.csv  cada comprobación automática y su resultado
y en resultados/cifras_informe.csv (y .md, para leerlo cómodo), cada número que se puede citar en el informe con su
archivo de origen.
"""

from __future__ import annotations

import platform
from contextlib import contextmanager
from datetime import datetime
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import pandas as pd

PAQUETES = ("numpy", "pandas", "scipy", "statsmodels", "matplotlib", "PuLP", "highspy", "PyYAML")


class ErrorDeControl(AssertionError):
    """Una comprobación obligatoria no se cumplió: el resultado no se puede usar."""


def formato_chileno(valor, decimales: int = 0) -> str:
    """1234567.891 -> '1.234.567,89' (punto para miles, coma para decimales y signo menos tipográfico)."""
    texto = f"{float(valor):z,.{decimales}f}"  # la 'z' evita escribir "−0"
    return texto.translate(str.maketrans({",": ".", ".": ",", "-": "−"}))


class Registro:
    """Reúne etapas, corridas, controles y cifras, y los guarda después de cada etapa."""

    def __init__(self, resultados: Path, raiz: Path):
        self.resultados = resultados
        self.raiz = raiz
        self.carpeta = resultados / "0_registro"
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.archivos = {
            "etapas": self.carpeta / "registro_etapas.csv",
            "corridas": self.carpeta / "registro_corridas.csv",
            "controles": self.carpeta / "registro_controles.csv",
            "cifras": resultados / "cifras_informe.csv",
        }
        # Si se corre solo una parte, se conservan las filas de las otras etapas.
        self.filas = {k: self._leer(ruta) for k, ruta in self.archivos.items()}
        self.etapa_actual = 0

    @staticmethod
    def _leer(ruta: Path) -> list[dict]:
        if not ruta.is_file():
            return []
        return pd.read_csv(ruta, encoding="utf-8-sig", float_precision="round_trip").to_dict("records")

    def _guardar(self) -> None:
        for clave, ruta in self.archivos.items():
            if self.filas[clave]:
                tabla = pd.DataFrame(self.filas[clave])
                tabla = tabla.sort_values("etapa", kind="stable")
                tabla.to_csv(ruta, index=False, encoding="utf-8-sig")
        self.archivos["cifras"].with_suffix(".md").write_text(self._cifras_para_leer(), encoding="utf-8")

    def _cifras_para_leer(self) -> str:
        """Las mismas cifras del CSV en una página que GitHub muestra como tabla."""
        lineas = [
            "# Cifras para el informe",
            "",
            "Este archivo lo escribe `main.py`; no se edita a mano. Cada cifra se lee del archivo que aparece a su lado.",
        ]
        nombres = {f["etapa"]: f["nombre"] for f in self.filas["etapas"]}
        for numero in sorted({f["etapa"] for f in self.filas["cifras"]}):
            lineas += [
                "",
                f"## Etapa {numero}: {nombres.get(numero, '')}",
                "",
                "| Cifra | Valor | Unidad | Archivo |",
                "|---|---:|---|---|",
            ]
            for f in self.filas["cifras"]:
                if f["etapa"] == numero:
                    archivo = (self.raiz / f["archivo"]).relative_to(self.resultados).as_posix()
                    lineas.append(f"| {f['descripcion']} | {f['texto']} | {f['unidad']} | [{archivo}]({archivo}) |")
        avisos = [f for f in self.filas["controles"] if str(f["control"]).startswith("AVISO")]
        lineas += ["", "## Avisos de la corrida", ""] + [
            f"- {f['control'].removeprefix('AVISO: ')}: {f['detalle']}" for f in avisos
        ]
        lineas += [] if avisos else ["Ninguno."]
        return "\n".join(lineas) + "\n"

    @contextmanager
    def etapa(self, numero: int, nombre: str):
        """Mide la etapa y la registra aunque falle."""
        self.etapa_actual = numero
        for clave in self.filas:
            self.filas[clave] = [f for f in self.filas[clave] if f["etapa"] != numero]
        print(f"\n=== Etapa {numero}: {nombre} ===", flush=True)
        inicio, fecha, estado = perf_counter(), datetime.now().isoformat(timespec="seconds"), "ERROR"
        try:
            yield self
            estado = "OK"
        finally:
            segundos = perf_counter() - inicio
            self.filas["etapas"].append(
                {
                    "etapa": numero,
                    "nombre": nombre,
                    "inicio": fecha,
                    "duracion_s": round(segundos, 1),
                    "estado": estado,
                    "controles_ok": sum(f["etapa"] == numero and f["cumple"] for f in self.filas["controles"]),
                }
            )
            self._guardar()
            print(f"    Etapa {numero}: {estado} en {segundos:.0f} s", flush=True)

    def controlar(self, nombre: str, cumple: bool, detalle: str = "") -> None:
        """Registra una comprobación y detiene el programa si no se cumple."""
        self.filas["controles"].append(
            {"etapa": self.etapa_actual, "control": nombre, "cumple": bool(cumple), "detalle": detalle}
        )
        print(f"    [{'ok' if cumple else 'FALLA'}] {nombre}" + (f" ({detalle})" if detalle else ""), flush=True)
        if not cumple:
            raise ErrorDeControl(f"{nombre}. {detalle}")

    def avisar(self, nombre: str, detalle: str) -> None:
        """Deja un aviso que no detiene el programa, pero queda por escrito."""
        self.filas["controles"].append(
            {"etapa": self.etapa_actual, "control": "AVISO: " + nombre, "cumple": True, "detalle": detalle}
        )
        print(f"    [aviso] {nombre}: {detalle}", flush=True)

    def corrida(self, escenario: str, resultado) -> None:
        """Anota una solución de solver (objeto ResultadoSolver)."""
        self.filas["corridas"].append({"etapa": self.etapa_actual, "escenario": escenario, **resultado.resumen()})

    def cifra(self, clave: str, valor, unidad: str, descripcion: str, archivo: Path, decimales: int = 0) -> None:
        """Anota un número citable: queda con su unidad, su texto con formato chileno y su archivo de origen."""
        es_numero = isinstance(valor, (int, float)) or hasattr(valor, "dtype")
        self.filas["cifras"].append(
            {
                "etapa": self.etapa_actual,
                "clave": clave,
                "descripcion": descripcion,
                "valor": valor,
                "texto": formato_chileno(valor, decimales) if es_numero else str(valor),
                "unidad": unidad,
                "archivo": Path(archivo).resolve().relative_to(self.raiz).as_posix(),
            }
        )

    def citar(self, carpeta: Path) -> "Citas":
        """Para anotar cifras leídas de las tablas de una etapa."""
        return Citas(self, carpeta)

    def tabla(self, datos: pd.DataFrame, carpeta: Path, nombre: str, indice: bool = False) -> Path:
        """Guarda una tabla en CSV (se abre bien en Excel) y devuelve su ruta."""
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / f"{nombre}.csv"
        datos.to_csv(ruta, index=indice, encoding="utf-8-sig", date_format="%Y-%m-%d")
        return ruta

    def entorno(self, texto_config: str) -> None:
        """Guarda la configuración usada y las versiones instaladas."""
        lineas = [f"python=={platform.python_version()}", f"sistema=={platform.system()} {platform.machine()}"]
        lineas += [f"{p}=={version(p)}" for p in PAQUETES]
        (self.carpeta / "entorno.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")
        (self.carpeta / "config_usada.yaml").write_text(texto_config, encoding="utf-8")


class Citas:
    """Anota cifras para el informe leyéndolas SIEMPRE de la tabla que se cita: así no pueden decir cosas distintas."""

    def __init__(self, registro: Registro, carpeta: Path):
        self.registro, self.carpeta = registro, carpeta

    def leer(self, tabla: str, indice: str | list[str] | None = None) -> pd.DataFrame:
        t = leer_tabla(self.carpeta / f"{tabla}.csv")
        return t.set_index(indice) if indice else t

    def cifra(self, clave: str, valor, unidad: str, descripcion: str, tabla: str, decimales: int = 0) -> None:
        self.registro.cifra(clave, valor, unidad, descripcion, self.carpeta / f"{tabla}.csv", decimales)


def leer_tabla(ruta: Path) -> pd.DataFrame:
    """Lee una tabla de resultados sin perder decimales; explica qué falta si no existe."""
    if not Path(ruta).is_file():
        raise FileNotFoundError(f"Falta {ruta}. Lo genera una etapa anterior: corre 'python main.py' completo una vez.")
    return pd.read_csv(ruta, encoding="utf-8-sig", float_precision="round_trip")


def carpeta_limpia(ruta: Path) -> Path:
    """Vacía la carpeta de una etapa para que nunca queden archivos de una corrida vieja."""
    ruta.mkdir(parents=True, exist_ok=True)
    for archivo in ruta.iterdir():
        if archivo.is_file():
            archivo.unlink()
    return ruta
