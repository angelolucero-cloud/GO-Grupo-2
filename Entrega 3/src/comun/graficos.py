"""Estilo común de las figuras: mismos colores por familia, letra legible y números en formato chileno."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # genera archivos sin abrir ventanas; funciona igual en un servidor
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from .registro import formato_chileno

COLOR_FAMILIA = {"CIT": "#257de0", "FUN": "#f47230", "NEC": "#00b894"}
NOMBRE_FAMILIA = {"CIT": "Cítricos", "FUN": "Funcionales", "NEC": "Néctares"}
TINTA, TINTA_SUAVE, GRILLA, PAPEL = "#191919", "#666666", "#e3e3e3", "#ffffff"
LIMPIEZA_CIP, CAMBIO_FORMATO, ALERTA = "#3d3d3d", "#b8b8b8", "#dc3c3d"

plt.rcParams.update(
    {
        "figure.facecolor": PAPEL,
        "axes.facecolor": PAPEL,
        "savefig.facecolor": PAPEL,
        "font.size": 10,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.edgecolor": GRILLA,
        "axes.labelcolor": TINTA_SUAVE,
        "text.color": TINTA,
        "xtick.color": TINTA_SUAVE,
        "ytick.color": TINTA_SUAVE,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRILLA,
        "grid.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "lines.linewidth": 2.0,
        "legend.frameon": False,
        "hatch.linewidth": 0.8,
        "text.parse_math": False,  # para poder escribir "$" como peso
    }
)


def eje_chileno(eje, decimales: int = 0, cual: str = "y") -> None:
    """Separador de miles con punto y decimales con coma en el eje indicado."""
    formato = FuncFormatter(lambda v, _: formato_chileno(v, decimales))
    (eje.yaxis if cual == "y" else eje.xaxis).set_major_formatter(formato)


def titular(fig, titulo: str, conclusion: str, derecha: float = 1.0, abajo: float = 0.0) -> None:
    """Título de la figura y, debajo, la conclusión que debe quedar clara al mirarla. Ajusta los márgenes.

    'abajo' reserva pulgadas al pie, por ejemplo para la leyenda de toda la figura.
    """
    alto = fig.get_figheight()
    lineas = conclusion.count("\n") + 1
    fig.text(0.012, 1 - 0.12 / alto, titulo, ha="left", va="top", fontsize=13, fontweight="bold")
    fig.text(0.012, 1 - 0.42 / alto, conclusion, ha="left", va="top", fontsize=10, color=TINTA_SUAVE, linespacing=1.35)
    fig.tight_layout(rect=(0, abajo / alto, derecha, 1 - (0.50 + 0.20 * lineas) / alto))


def guardar(fig, carpeta: Path, nombre: str) -> Path:
    """Guarda la figura en PNG a 200 ppp y la cierra."""
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{nombre}.png"
    # Sin fecha ni versión en el archivo: dos corridas iguales dan un PNG idéntico.
    fig.savefig(ruta, dpi=200, metadata={"Software": None})
    plt.close(fig)
    return ruta
