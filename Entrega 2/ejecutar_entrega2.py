"""Ejecuta la Entrega 2 desde una copia local del repositorio.

Colocar este archivo dentro de 'Entrega 2', junto a requirements.txt.
No modifica el notebook original ni los paquetes de traspaso existentes.
"""
import argparse
import json
from pathlib import Path
import sys

import nbformat
from nbclient import NotebookClient

ENTREGA = Path(__file__).resolve().parent
RAIZ = ENTREGA.parent
NOMBRE = 'Entrega-2-Parte-A-B-C.ipynb'
DATOS = [
    'RETRO_1/tabla_traspaso_retro.csv',
    'datos/inventario_inicial.csv',
    'datos/maestro_sku.csv',
    'datos/capacidad_horizonte.csv',
    'datos/setups_cip.csv',
    'datos/compromisos_semana_focal.csv',
]


def preparar(ruta):
    nb = nbformat.read(ruta, as_version=4)
    cambios = {'datos': 0, 'instalacion': 0, 'descarga': 0}
    original = ('def cargar_csv(ruta):\n'
                '    url = BASE_GITHUB + quote(ruta, safe="/")\n'
                '    return pd.read_csv(url, encoding="utf-8-sig")')
    nuevo = ('from pathlib import Path\n'
             f'RAIZ_REPOSITORIO = Path({str(RAIZ)!r})\n'
             'def cargar_csv(ruta):\n'
             '    return pd.read_csv(RAIZ_REPOSITORIO / ruta, encoding="utf-8-sig")')
    for celda in nb.cells:
        if celda.cell_type != 'code':
            continue
        s = celda.source
        if original in s:
            s = s.replace(original, nuevo, 1)
            s = s.replace('desde GitHub', 'desde el repositorio local')
            cambios['datos'] += 1
        elif s.strip() == '%pip install -q pulp==2.9.0':
            s = '# Dependencias instaladas previamente con requirements.txt.'
            cambios['instalacion'] += 1
        elif s.strip() == 'from google.colab import files\nfiles.download(ruta_zip_traspaso)':
            s = 'print("Paquete generado en:", ruta_zip_traspaso.resolve())'
            cambios['descarga'] += 1
        s = s.replace('"fuente_github": BASE_GITHUB,',
                      '"fuente_datos": str(RAIZ_REPOSITORIO),')
        s = s.replace('desde GitHub.', 'desde el repositorio local.')
        celda.source = s
        celda.outputs = []
        celda.execution_count = None
    if any(v != 1 for v in cambios.values()):
        raise RuntimeError(f'El notebook no coincide con la estructura revisada: {cambios}. '
                           'Revisar las adaptaciones de entrada y salida antes de ejecutar.')
    return nb


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--comprobar', action='store_true',
                        help='Verifica rutas y prepara el notebook sin resolver el modelo.')
    parser.add_argument('--notebook', type=Path, help='Ruta alternativa del notebook original.')
    args = parser.parse_args()
    rutas = (
    [args.notebook.resolve()]
    if args.notebook
    else [ENTREGA / "Parte A, B y C" / NOMBRE]
)
    if len(rutas) != 1 or not rutas[0].is_file():
        raise RuntimeError(f'Se requiere un único notebook. Encontrados: {rutas}. '
                           'Usar --notebook para indicar la versión correcta.')
    faltantes = [r for r in DATOS if not (RAIZ / r).is_file()]
    if faltantes:
        raise FileNotFoundError(f'Archivos de entrada faltantes: {faltantes}')
    nb = preparar(rutas[0])
    print('Notebook:', rutas[0], flush=True)
    print('Datos locales: 6 archivos encontrados.', flush=True)
    print('Adaptaciones de entrada/salida comprobadas; formulación sin cambios.', flush=True)
    if args.comprobar:
        print('Comprobación previa completada. No se ha ejecutado el MIP.')
        return
    salida = ENTREGA / 'resultados_entrega2'
    salida.mkdir(exist_ok=True)
    ejecutado = salida / 'entrega2_ejecutada.ipynb'
    # Iniciar el kernel usando el mismo entorno Python del script.
    cliente = NotebookClient(nb, timeout=None, kernel_name='python3',
                            resources={'metadata': {'path': str(ENTREGA)}},
                            allow_errors=False)
    print('Ejecutando todas las celdas de análisis; consultar resultados al finalizar.', flush=True)
    try:
        cliente.execute()
    finally:
        nbformat.write(nb, ejecutado)
    print('Ejecución finalizada:', ejecutado, flush=True)
    print('Resultados:', salida, flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'Error: {exc}', file=sys.stderr)
        sys.exit(1)
