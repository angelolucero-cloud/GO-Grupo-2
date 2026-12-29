# Bebidas del Maipo S.A. · Caso integrador, Grupo 2

Gestión de Producción de Bienes y Servicios · Ingeniería Civil Industrial · Universidad de Santiago de Chile

**Integrantes:** Catalina Armijo, Valentina Benítez, Catalina Donoso, Angelo Lucero y Felipe Ralde.

| Carpeta | Qué tiene |
|---|---|
| [`Entrega 3`](Entrega%203) | **Entrega Final.** El código que encadena las tres entregas con un solo comando, y sus resultados |
| [`Entrega 2`](Entrega%202) | Planificación de producción e inventario, como se entregó |
| [`Entrega 1`](Entrega%201) y [`RETRO_1`](RETRO_1) | Calidad y pronóstico: lo entregado y su corrección |
| [`datos`](datos) | Los nueve CSV del caso, sin modificar |

## Cómo correrlo

Se necesita Python 3.11 o superior. Hay que descargar el repositorio completo y, desde su carpeta:

```powershell
# Windows
cd "Entrega 3"
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

```bash
# Mac o Linux
cd "Entrega 3"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

Demora unos 15 minutos y todo queda en `Entrega 3/resultados/`. Para ver las tablas y cifras sin correr nada, está el cuaderno
[`Entrega_3_Secuenciamiento (2).ipynb`](Entrega%203/Entrega_3_Secuenciamiento%20%282%29.ipynb), ya ejecutado.

No hace falta ejecutar los cuadernos de las entregas anteriores: `main.py` rehace esos cálculos y comprueba que coincidan.
El detalle de cada etapa, los solvers, los supuestos y lo que se corrigió están en [`Entrega 3/README.md`](Entrega%203/README.md).

## Uso de inteligencia artificial

Este código se programó, revisó y documentó con apoyo de Claude (Anthropic), a partir de nuestros notebooks de las Entregas 1 y 2 y de
nuestro primer programa de la semana 12. El grupo responde por las decisiones de modelado, los supuestos y las conclusiones.
