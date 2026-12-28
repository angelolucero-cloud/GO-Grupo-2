# Entrega Final: secuenciamiento e integración

Esta carpeta es una guía. El código está en [`src/u4_programa`](../src/u4_programa) y [`src/u5_cierre`](../src/u5_cierre), y los
resultados en [`resultados/4_programa`](../resultados/4_programa) y [`resultados/5_cierre`](../resultados/5_cierre).

Para repetir solo esta parte, desde la raíz del repositorio:

```bash
python main.py --etapas 4 5
```

Para rehacer las tres entregas encadenadas, `python main.py`. La instalación está en el [README principal](../README.md).

## Cómo se clasifica el problema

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

## Dónde está cada punto del enunciado

| Enunciado | Código | Resultado |
|---|---|---|
| **8.1** 1. Clasificación α\|β\|γ | `u4_programa/modelo_disyuntivo.py` (encabezado) | Sección anterior |
| 2. Modelo disyuntivo con setups, fechas y turnos | `u4_programa/modelo_disyuntivo.py` y `exacto.py` | `modelo_disyuntivo.csv`, `optimo_por_linea.csv`, `programa_orden.csv` |
| 3. EDD, WSPT, ATCS y campañas contra el exacto | `u4_programa/reglas.py` | `comparacion_metodos.csv`, `fig_comparacion_metodos.png` |
| 4. Carta Gantt con las limpiezas a la vista | `u4_programa/gantt.py` | `fig_gantt_semana_12.png`, `programa_bloques.csv` |
| 5. Pedido urgente del miércoles a las 09:00 | `u4_programa/urgente.py` | `urgente_respuestas.csv` (costo), `urgente_desplazados.csv` (qué se movió), `urgente_opciones.csv` (con qué jarabe), `fig_gantt_urgente.png` |
| **8.2** 1. Contraste de horas de preparación | `u5_cierre/diagnostico.py` | `brecha_semana_12.csv`, `fig_brecha_semana_12.png` |
| 2. Por qué el plan no lo vio | `u5_cierre/diagnostico.py`, `contabilidad.py` | `diagnostico_promedio_contra_matriz.csv`, `limpiezas_del_plan_entregado.csv`, `fig_limpiezas_13_semanas.png` |
| 3. Plan corregido, vuelto a resolver | `u5_cierre/representacion.py`, `plan_corregido.py` | `plan_corregido_por_sku.csv`, `iteraciones_cierre.csv`, `fig_gantt_semana_12_corregida.png` |
| 4. Cuánto costaba la desconexión | `u5_cierre/desconexion.py` | `costo_de_la_desconexion.csv`, `diferencias.csv`, `fig_costo_desconexion.png` |
| **8.3** Recomendación: tres quejas, acciones y supuestos | `u5_cierre/recomendaciones.py`, `dos_planes.py` | `respuestas_a_la_gerencia.csv`, `recomendaciones.csv`, `fig_recomendaciones.png` |

## Dónde está cada punto de la pauta de laboratorio

| Pauta | Dónde se ve |
|---|---|
| Una ejecución encadena calidad, pronóstico, plan, programa y plan corregido | `main.py`; registro de cada etapa en `resultados/0_registro/registro_etapas.csv` |
| Verificador independiente: no solape, setups asimétricos y turnos | `u4_programa/verificador.py`; resultado en `verificacion_programa.csv` |
| ∑ w_j·T_j recalculado desde el programa | `u4_programa/verificador.py`; informado contra recalculado en `indicadores_programa.csv` |
| Reprogramación desde el estado real del miércoles | `tomar_foto` en `u4_programa/urgente.py` |
| Brecha de horas y plan corregido calculados en código | `u5_cierre/diagnostico.py` y `plan_corregido.py`; `verificacion_plan_corregido.csv` |
| Modular y parametrizable de extremo a extremo | Una carpeta por unidad en `src/`; todos los parámetros en `config/config.yaml` |

## Cómo se cierra el ciclo

1. La etapa 4 mide cuántas horas de limpieza exige de verdad la semana 12, según el producto con que amanece cada línea.
2. La etapa 5 vuelve a resolver el plan de 13 semanas. Ya no usa un promedio por producto: el modelo elige el orden, paga la limpieza de la matriz
   y arrastra el último producto de una semana a la siguiente. Lo mismo hace con la mezcladora.
3. Con las cantidades nuevas se vuelve a programar la semana 12, pedido por pedido, y el plan paga lo que ese programa exige.
4. Si no es lo que se había supuesto, se corrige el supuesto y se repite. Queda el plan más barato de todas las vueltas
   (`iteraciones_cierre.csv`). Como se parte del plan entregado, el corregido nunca puede salir más caro.
