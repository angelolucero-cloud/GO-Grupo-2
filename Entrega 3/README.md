# Entrega Final: secuenciamiento e integración

**Caso integrador Bebidas del Maipo S.A. · Grupo 2**

Gestión de Producción de Bienes y Servicios · Ingeniería Civil Industrial · Universidad de Santiago de Chile

**Integrantes:** Catalina Armijo, Valentina Benítez, Catalina Donoso, Angelo Lucero y Felipe Ralde.

Un solo comando encadena las tres entregas del caso. Mide la calidad, pronostica la demanda, planifica 13 semanas,
programa la semana 12 hora por hora y corrige el plan con lo que el programa enseñó.

```text
calidad  →  pronóstico  →  plan de 13 semanas  →  programa de la semana 12  →  plan corregido
```

- **¿Quieres ver los resultados sin correr nada?** Las tablas y cifras están en el cuaderno [`Entrega_3_Secuenciamiento (2).ipynb`](Entrega_3_Secuenciamiento%20%282%29.ipynb), ya ejecutado.
- **¿Buscas un número?** `main.py` deja todas las cifras citables en `resultados/cifras_informe.md`, cada una con el archivo de donde sale. También están al final del cuaderno.
- **¿Buscas algo de la pauta de la Entrega Final?** la sección 11 dice cómo se clasifica el problema y en qué archivo está cada punto.

## 1. Cómo correrlo

Se necesita **Python 3.11 o superior**. En Linux se probó la corrida completa con 3.13 y las pruebas automáticas con 3.11, 3.12, 3.13 y
3.14. Los dos solvers, CBC y HiGHS, vienen dentro de los paquetes de Python: no hay que instalar nada más ni tener licencia.

Descarga el repositorio **completo**: el código está en esta carpeta, pero lee los datos y lo entregado antes desde las carpetas de al lado.
La primera vez se crea el entorno y se instalan las versiones exactas:

```powershell
# Windows, desde la carpeta del repositorio
cd "Entrega 3"
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

```bash
# Mac o Linux, desde la carpeta del repositorio
cd "Entrega 3"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Y después, en esa misma carpeta, el comando único:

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

Cada etapa lee lo que guardó la anterior. Todo queda en `resultados/`, y el cuaderno muestra las figuras y tablas principales.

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
Entrega 3/                esta carpeta
  main.py                 único punto de entrada
  Entrega_3_Secuenciamiento (2).ipynb     todo el código en un solo archivo, con sus resultados
  config/config.yaml      todo lo que se puede cambiar
  src/
    comun/                configuración, datos, registro, solvers y estilo de las figuras
    u1_calidad/           control, capacidad y pérdidas
    u2_pronostico/        censura, modelos, validación, jerarquía, intervalos y traspaso
    u3_plan/              parámetros, modelo, verificador, heurística, sensibilidad y jarabe inicial
    u4_programa/          trabajos, turnos, reglas, método exacto, horas extra, modelo disyuntivo, urgente y verificador
    u5_cierre/            plan corregido, costo real, desconexión, dos planes y recomendaciones
  tests/                  pruebas automáticas
  resultados/             lo genera main.py; no se edita a mano
datos/                    los nueve CSV del caso, sin modificar
Entrega 1/  RETRO_1/  Entrega 2/     lo que ya entregamos, sin cambios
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

## 11. Guía de la Entrega Final

### Cómo se clasifica el problema

**FH2 (1, 2 dedicadas) | s_jk, d_j, turnos, extra acotada | ∑ w_j·T_j**

- **α, el ambiente: FH2 (1, 2 dedicadas).** Son dos etapas en serie. Primero una mezcladora que comparten todos y después dos líneas de
  envasado. Las líneas no son intercambiables: cada formato tiene la suya (0,5 L en L1; 1,5 y 3,0 L en L2).
- **β, las condiciones.** `s_jk`: la limpieza depende de qué familia sale y cuál entra, y no es igual de ida que de vuelta. `d_j`: cada pedido
  tiene día y hora comprometidos. Turnos: la producción se pausa al cierre y sigue al otro día, pero una limpieza no se parte.
  Las horas extra tienen un máximo por día.
- **γ, el objetivo: ∑ w_j·T_j.** Se minimiza el atraso ponderado por la prioridad del cliente. Entre los programas con el mismo atraso, se elige
  el de menor costo de limpiezas y horas extra.

El jarabe de la semana 12 se mezcla en la semana 11, porque demora una semana. Por eso la mezcladora no frena a las líneas y el problema se
separa en dos, uno por línea: **1 | s_jk, d_j, turnos | ∑ w_j·T_j**.

### Dónde está cada punto del enunciado

| Enunciado | Código | Resultado |
|---|---|---|
| **8.1** 1. Clasificación α\|β\|γ | `u4_programa/modelo_disyuntivo.py` (encabezado) | Texto de arriba |
| 2. Modelo disyuntivo con setups, fechas y turnos | `u4_programa/modelo_disyuntivo.py` y `exacto.py` | `modelo_disyuntivo.csv`, `optimo_por_linea.csv`, `programa_orden.csv` |
| 3. EDD, WSPT, ATCS y campañas contra el exacto | `u4_programa/reglas.py` | `comparacion_metodos.csv`, `fig_comparacion_metodos.png` |
| 4. Carta Gantt con las limpiezas a la vista | `u4_programa/gantt.py` | `fig_gantt_semana_12.png`, `programa_bloques.csv` |
| 5. Pedido urgente del miércoles a las 09:00 | `u4_programa/urgente.py` | `urgente_respuestas.csv` (costo), `urgente_desplazados.csv` (qué se movió), `urgente_opciones.csv` (con qué jarabe), `fig_gantt_urgente.png` |
| **8.2** 1. Contraste de horas de preparación | `u5_cierre/diagnostico.py` | `brecha_semana_12.csv`, `fig_brecha_semana_12.png` |
| 2. Por qué el plan no lo vio | `u5_cierre/diagnostico.py`, `contabilidad.py` | `diagnostico_promedio_contra_matriz.csv`, `limpiezas_del_plan_entregado.csv`, `fig_limpiezas_13_semanas.png` |
| 3. Plan corregido, vuelto a resolver | `u5_cierre/representacion.py`, `plan_corregido.py` | `plan_corregido_por_sku.csv`, `iteraciones_cierre.csv`, `fig_gantt_semana_12_corregida.png` |
| 4. Cuánto costaba la desconexión | `u5_cierre/desconexion.py` | `costo_de_la_desconexion.csv`, `diferencias.csv`, `fig_costo_desconexion.png` |
| **8.3** Recomendación: tres quejas, acciones y supuestos | `u5_cierre/recomendaciones.py`, `dos_planes.py` | `respuestas_a_la_gerencia.csv`, `recomendaciones.csv`, `fig_recomendaciones.png` |

### Dónde está cada punto de la pauta de laboratorio

| Pauta | Dónde se ve |
|---|---|
| Una ejecución encadena calidad, pronóstico, plan, programa y plan corregido | `main.py`; registro de cada etapa en `resultados/0_registro/registro_etapas.csv` |
| Verificador independiente: no solape, setups asimétricos y turnos | `u4_programa/verificador.py`; resultado en `verificacion_programa.csv` |
| ∑ w_j·T_j recalculado desde el programa | `u4_programa/verificador.py`; informado contra recalculado en `indicadores_programa.csv` |
| Reprogramación desde el estado real del miércoles | `tomar_foto` en `u4_programa/urgente.py` |
| Brecha de horas y plan corregido calculados en código | `u5_cierre/diagnostico.py` y `plan_corregido.py`; `verificacion_plan_corregido.csv` |
| Modular y parametrizable de extremo a extremo | Una carpeta por unidad en `src/`; todos los parámetros en `config/config.yaml` |

### Cómo se cierra el ciclo

1. La etapa 4 mide cuántas horas de limpieza exige de verdad la semana 12, según el producto con que amanece cada línea.
2. La etapa 5 vuelve a resolver el plan de 13 semanas. Ya no usa un promedio por producto: el modelo elige el orden, paga la limpieza de la matriz
   y arrastra el último producto de una semana a la siguiente. Lo mismo hace con la mezcladora.
3. Con las cantidades nuevas se vuelve a programar la semana 12, pedido por pedido, y el plan paga lo que ese programa exige.
4. Si no es lo que se había supuesto, se corrige el supuesto y se repite. Queda el plan más barato de todas las vueltas
   (`iteraciones_cierre.csv`). Como se parte del plan entregado, el corregido nunca puede salir más caro.
