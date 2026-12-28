# Bebidas del Maipo S.A. · Caso integrador, Grupo 2

Gestión de Producción de Bienes y Servicios · Ingeniería Civil Industrial · Universidad de Santiago de Chile

**Integrantes:** Catalina Armijo, Valentina Benítez, Catalina Donoso, Angelo Lucero y Felipe Ralde.

Un solo comando encadena las tres entregas del caso. Mide la calidad, pronostica la demanda, planifica 13 semanas,
programa la semana 12 hora por hora y corrige el plan con lo que el programa enseñó.

```text
calidad  →  pronóstico  →  plan de 13 semanas  →  programa de la semana 12  →  plan corregido
```

- **¿Buscas un número?** Todas las cifras citables están en [`resultados/cifras_informe.md`](resultados/cifras_informe.md), cada una con el archivo de donde sale.
- **¿Buscas algo de la pauta de la Entrega Final?** [`Entrega 3/README.md`](Entrega%203/README.md) dice en qué archivo está cada punto.

## 1. Cómo correrlo

Se necesita **Python 3.11 o superior**. En Linux se probó la corrida completa con 3.13 y las pruebas automáticas con 3.11, 3.12, 3.13 y
3.14. Los dos solvers, CBC y HiGHS, vienen dentro de los paquetes de Python: no hay que instalar nada más ni tener licencia.

Desde la carpeta del proyecto, la primera vez se crea el entorno y se instalan las versiones exactas:

```powershell
# Windows
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

```bash
# Mac o Linux
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Y después, el comando único:

```powershell
.venv\Scripts\python main.py        # Windows
```

```bash
.venv/bin/python main.py            # Mac o Linux
```

Demora unos 15 minutos en un computador de dos núcleos. Al final aparece `Listo.` y todo queda en `resultados/`.
No usa internet, no pide datos y no hay que mover ni editar ningún archivo.

| Si quieres… | Comando |
|---|---|
| Correr todo | `python main.py` |
| Repetir solo unas etapas, usando lo que ya está en `resultados/` | `python main.py --etapas 4 5` |
| Probar otra configuración | `python main.py --config config/otra.yaml` |
| Correr las pruebas automáticas (medio minuto) | `python -m pytest` |

## 2. Qué hace cada etapa y qué deja

Cada etapa lee lo que guardó la anterior. Los resultados ya vienen generados en el repositorio.

| Etapa | Qué hace | Qué le pasa a la siguiente | Carpeta |
|---|---|---|---|
| 0. Datos | Revisa que los nueve CSV estén completos y sean los originales | Tablas revisadas | `0_registro` |
| 1. Calidad | Cartas X̄–R y p, capacidad por fase y turno, costo del sobrellenado | Merma por línea y sobrellenado por formato | `1_calidad` |
| 2. Pronóstico | Ocho ventanas de validación, siete modelos por SKU, tres métodos de reconciliación, auditoría de σ̂ | 117 filas: demanda, σ̂, merma y litros por SKU y semana | `2_pronostico` |
| 3. Plan | Modelo de lotes de 13 semanas, regla lote por lote, sensibilidad, jarabe inicial | Programa congelado de la semana 12 y plan completo | `3_plan` |
| 4. Programa | EDD, WSPT, ATCS y campañas contra el método exacto; carta Gantt; pedido urgente | Horas de limpieza que la semana 12 exige de verdad | `4_programa` |
| 5. Cierre | Compara plan y programa, vuelve a resolver el plan con las limpiezas reales y mide cuánto costaba la diferencia | Plan corregido, respuestas a la gerencia y acciones por impacto | `5_cierre` |

En `resultados/0_registro/` queda el respaldo de la corrida:

- `registro_etapas.csv`: qué etapa corrió, cuánto demoró y si terminó bien.
- `registro_corridas.csv`: cada modelo resuelto, con semilla, límite de tiempo, estado, objetivo, cota, brecha y tiempo.
- `registro_controles.csv`: cada comprobación automática y su resultado, más los avisos.
- `config_usada.yaml` y `entorno.txt`: la configuración y las versiones con que se corrió.

## 3. Cómo se revisa que esté bien

El programa **se detiene** si una comprobación obligatoria no se cumple. Muestra `SE DETUVO:` con el motivo y termina con código de error 1.

- **El plan** lo revisa `src/u3_plan/verificador.py`, que vuelve a calcular cada restricción y el costo desde las cantidades, sin usar el solver.
- **El programa** lo revisa `src/u4_programa/verificador.py`, que lee la carta Gantt ya terminada. Comprueba que nada se solape, que cada limpieza sea la de la matriz asimétrica, que todo quepa en los turnos y que esté todo el volumen. También recalcula ∑w·T, Cmáx y horas extra.
- **La semana 12 se resuelve dos veces** con métodos distintos: programación dinámica y un modelo entero con restricciones disyuntivas. Deben dar el mismo costo.
- **El plan corregido** pasa por los mismos dos verificadores, con su propia semana 12. En `semana_12_corregida_optimo.csv` queda escrito cuánto podría mejorar ese programa, a lo más.
- **El pronóstico** se prueba cambiando las ventas futuras por números absurdos. Ningún pronóstico debe moverse.
- **Las pruebas** de `tests/` rompen planes y programas a propósito, para confirmar que los verificadores los rechazan.

## 4. Solvers y semilla

| | CBC (PuLP) | HiGHS (highspy) |
|---|---|---|
| Para qué | Plan de la Entrega 2 | Sensibilidad, segunda revisión de la semana 12 y plan corregido |
| Cuándo se detiene | Al llegar a 13.795 nodos | Al llegar a la brecha pedida: 0,2 % o 0,3 % en los planes, casi cero en la semana 12 |
| Hilos | 1 | 1 por modelo; dos modelos a la vez |
| Semilla | 2026 | 2026 |

Los dos se detienen por **nodos o brecha y no por tiempo**. Así el resultado no depende de la velocidad del computador.
Hay un tope de seguridad de 1.800 segundos por modelo; si alguna corrida lo toca, queda escrito en el registro.

En otro sistema operativo, CBC puede recorrer sus nodos en otro orden y llegar a otro plan de costo parecido. Y en un Mac con procesador
Apple (M1 en adelante) puede no correr, porque PuLP lo trae para procesadores Intel y necesita Rosetta. En esos casos el programa usa la
copia del plan que ya entregamos (`config/plan_entrega_2.csv`), la verifica igual y deja un aviso. Así la semana 12 que se programa
siempre es la que se congeló en la Entrega 2.

## 5. Supuestos nuestros

El caso no trae estos datos. Todos se cambian en `config/config.yaml`, sin tocar el código.

| Supuesto | Por qué | Dónde se cambia |
|---|---|---|
| La semana 1 parte sin jarabe | El caso no informa jarabe inicial | `plan.jarabe_inicial_L` |
| La hora extra de L1 cuesta lo mismo que la de L2 | El caso solo trae la tarifa de L2 y de mezcla | `plan.factor_tarifa_extra_L1` |
| Quedar una caja bajo el stock de seguridad cuesta $1.400 por semana, igual que atrasarla | El caso no pone precio a usar la reserva | `plan.penalizacion_deficit_reserva` |
| Al cierre queda una semana de demanda en bodega (media semana en néctares) | Evita vaciar la bodega justo antes del verano | `plan.cobertura_terminal` |
| Las horas de la semana se reparten en turnos de lunes a viernes, desde las 08:00 | El caso da horas por semana, no turnos; el código revisa que sumen lo mismo | `programa.calendario` |
| El lunes de la semana 12 las líneas están listas para el primer trabajo | El caso no dice con qué producto quedaron; `estado_inicial.csv` muestra qué pasa en los otros casos | `programa.estado_inicial` |
| Si cambian la familia y el formato a la vez, solo se cuenta la limpieza CIP | El caso no dice si se suman; el programa elegido evita esos cambios dobles cuando no cuesta más | `programa.sumar_formato_al_cip` |
| Toda caja defectuosa se bota | El caso trae la tasa de defectuosas, no cuántas se recuperan | `calidad.fraccion_defectuosas_que_se_bota` |
| Quien no le cree al pronóstico usaría el promedio de 13 semanas o el año anterior, durante cuatro semanas | Es un escenario, para ponerle precio a la segunda queja. Se prueban cinco planes igual de buenos con cada número y se informa el rango | `pronostico.semanas_numero_propio`, `cierre.semanas_con_numero_propio`, `cierre.planes_por_numero` |

## 6. Qué se corrigió

**De la Entrega 1**
- La capacidad se calcula por fase y por turno con el mismo código que genera la tabla publicada.
- La σ̂ de CIT-L05 a 4 y 9 semanas estaba inflada por una sola venta extrema (semana 118). Se audita en código y queda el antes y el después.
- La tasa de defectuosas y la merma van en columnas separadas.

**De la Entrega 2**
- El método de reconciliación se elige solo con ventanas internas. Las tres ventanas externas se usan únicamente para informar el error.
- Las limpiezas de la mezcladora se cuentan una a una, incluidas las que caen entre una semana y la siguiente.
- La factibilidad del programa congelado se revisa y se guarda antes de secuenciarlo.
- El plan en sí no cambió: el código reproduce las mismas cantidades y el mismo costo que informamos.
- Antes había un notebook por entrega. Ahora todo corre encadenado con un comando.

## 7. Punto por confirmar

La retroalimentación de la Entrega 2 pide respaldar **81.490,9 litros** de jarabe disponibles en la semana 1. Ese número no está en
los datos del caso ni en nuestros resultados, así que no lo usamos como dato. Lo que sí hacemos es medir cuánto valdría: en
`resultados/3_plan/escenarios_jarabe_inicial.csv` está el plan resuelto con cero litros, con lo justo para no atrasar la semana 1,
con esa cifra y sin tope.

## 8. Cómo está ordenado

```text
main.py                 único punto de entrada
config/config.yaml      todo lo que se puede cambiar
datos/                  los nueve CSV del caso, sin modificar
src/
  comun/                configuración, datos, registro, solvers y estilo de las figuras
  u1_calidad/           control, capacidad y pérdidas
  u2_pronostico/        censura, modelos, validación, jerarquía, intervalos y traspaso
  u3_plan/              parámetros, modelo, verificador, heurística, sensibilidad y jarabe inicial
  u4_programa/          trabajos, turnos, reglas, método exacto, horas extra, modelo disyuntivo, urgente y verificador
  u5_cierre/            plan corregido, costo real, desconexión, dos planes y recomendaciones
tests/                  pruebas automáticas
resultados/             lo genera main.py; no se edita a mano
Entrega 1/  RETRO_1/  Entrega 2/     lo que ya entregamos, sin cambios
Entrega 3/              guía de la Entrega Final
```

En cada carpeta `u…` hay un `etapa.py` que muestra el orden de los pasos: es el mejor lugar para empezar a leer. `cifras.py` anota los
números citables y `figuras.py` dibuja. El resto son los cálculos.

Las carpetas `Entrega 1`, `RETRO_1` y `Entrega 2` se conservan como respaldo de lo evaluado. **No hace falta ejecutar sus notebooks:**
`main.py` rehace esos cálculos y comprueba que coincidan con `RETRO_1/tabla_traspaso_retro.csv` y con el programa congelado de la semana 12.

## 9. Para probar otra cosa

1. Copia `config/config.yaml` con otro nombre y cambia ahí `rutas.resultados`, por ejemplo a `resultados_prueba`. Así no se pisa lo oficial.
2. Cambia lo que quieras: el pedido urgente, los turnos, el jarabe inicial, un costo.
3. Corre `python main.py --config config/otra.yaml`.

Si modificas los CSV de `datos/`, el programa lo detecta y se detiene. Para hacerlo a propósito, pon `exigir_datos_originales: false`.

## 10. Uso de inteligencia artificial

Este código se programó, revisó y documentó con apoyo de Claude (Anthropic), a partir de nuestros notebooks de las Entregas 1 y 2 y de
nuestro primer programa de la semana 12. El grupo responde por las decisiones de modelado, los supuestos y las conclusiones.
