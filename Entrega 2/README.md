# Entrega 2 — Planificación de producción e inventario

## Caso Integrador: Bebidas del Maipo S.A.

**Asignatura:** Gestión de Producción de Bienes y Servicios  
**Universidad:** Universidad de Santiago de Chile  
**Grupo:** 2

---

## 1. Objetivo

Desarrollar un modelo de programación lineal entera mixta
(MIP) que permita determinar un plan de producción e
inventario de mínimo costo para los nueve SKU de Bebidas
del Maipo S.A.

El horizonte de planificación comprende 13 semanas,
considerando las restricciones técnicas, comerciales
y operacionales de la planta.

---

## 2. Estructura de la entrega

El notebook principal es:

`Entrega-2-Parte-A-B-C.ipynb`

Este integra las tres partes de la entrega:

- **Parte A:** Formulación matemática del modelo.
- **Parte B:** Resolución, verificación y análisis de resultados.
- **Parte C:** Programa congelado de producción de la semana 12.

La carpeta `traspaso_semana_12_26bb61bb099bce8f`
contiene el paquete actualizado de resultados para la
Entrega Final.

Las versiones anteriores se conservan para mantener
la trazabilidad del desarrollo.

---

## 3. Datos de entrada

Los datos originales se encuentran en la carpeta
`datos/` de la raíz del repositorio.

La planificación utiliza los parámetros corregidos
de la Entrega 1, disponibles en:

`RETRO_1/tabla_traspaso_retro.csv`

La tabla contiene 117 registros, correspondientes
a nueve SKU y 13 semanas de planificación.

Los parámetros heredados incluyen:

- Pronóstico puntual de demanda.
- Desviación estándar del error de pronóstico.
- Tasa de productos defectuosos por línea.
- Rendimiento productivo.
- Sobrellenado medio por formato.
- Litros efectivos consumidos por caja.

Se realizaron comprobaciones automáticas de cobertura,
consistencia de unidades, rendimiento productivo y
conversión del sobrellenado.

---

## 4. Entorno computacional

El modelo fue desarrollado en Python mediante Google Colab
y Jupyter Notebook.

### Versiones registradas

| Herramienta | Versión |
|---|---|
| Python | 3.13.18 |
| PuLP | 2.9.0 |
| CBC | 2.10.3 |
| Pandas | 2.2.3 |
| NumPy | 2.4.6 |
| Matplotlib | 3.10.0 |

### Instalación de dependencias

Desde la carpeta Entrega 2:

```bash
python -m pip install -r requirements.txt
```

El archivo requirements.txt especifica las versiones registradas
de las bibliotecas principales e incorpora las dependencias
necesarias para la ejecución local.

### Semillas y configuración del solver

| Parámetro | Valor |
|---|---|
| Semilla Python | 2026 |
| Semilla NumPy | 2026 |
| randomSeed CBC | 2026 |
| randomCbcSeed CBC | 2026 |
| Tiempo límite por corrida | 120 segundos |
| Brecha relativa objetivo | 0,001 (0,1 %) |
| Hilos | 1 |

La configuración central se encuentra definida en el diccionario
CONFIG_RESOLUCION del notebook y se aplica al modelo base,
al experimento de fin de horizonte y a los escenarios de
sensibilidad.

Las dos corridas auxiliares de reparación LPL utilizan
el mismo límite de tiempo, brecha e hilos, pero no reciben
explícitamente las opciones de semilla de CBC.

Las semillas favorecen la reproducibilidad, aunque el límite
de tiempo puede generar diferencias entre soluciones factibles
obtenidas en equipos distintos.

---

## 5. Instrucciones de ejecución

### Ejecución mediante Google Colab

1. Abrir el notebook principal de la Entrega 2.
2. Iniciar una sesión limpia de ejecución.
3. Seleccionar **Entorno de ejecución → Ejecutar todo**.
4. Comprobar que las verificaciones automáticas finalicen
   correctamente.
5. Revisar los resultados generados y los registros
   de resolución.

El notebook debe ejecutarse de principio a fin, siguiendo
el orden de sus celdas.

No deben modificarse manualmente las cantidades obtenidas
por el solver ni las tablas de resultados.

### Ejecución automatizada mediante Jupyter

La ejecución automatizada puede realizarse mediante
`nbconvert`, una vez instaladas las dependencias y
verificada la compatibilidad del notebook con el entorno
local.

Comando propuesto desde la raíz del repositorio:

```bash
jupyter nbconvert --to notebook --execute \
  --ExecutePreprocessor.timeout=-1 \
  "Entrega 2/Parte A, B y C/Entrega-2-Parte-A-B-C.ipynb"
```

La ejecución automatizada local requiere validación
previa en una sesión limpia.

---

## 6. Configuración del modelo

| Parámetro | Configuración |
|---|---|
| Horizonte | 13 semanas |
| Cantidad de SKU | 9 |
| Familias | CIT, FUN y NEC |
| Líneas de envasado | L1 y L2 |
| Recursos de mezcla | 1 |
| Solver | CBC |
| Tiempo límite por corrida del MIP | 120 segundos |
| Brecha relativa objetivo | 0,001 (0,1 %) |
| Hilos del solver | 1 |
| Semana focal | Semana 12 |

El notebook registra las semillas y configuraciones
utilizadas en las corridas.

Los costos, capacidades y demás parámetros se obtienen
de los datos de entrada o de los supuestos explícitamente
documentados en la formulación.

---

## 7. Formulación matemática — Parte A

El modelo considera las siguientes restricciones:

1. Balance de inventario y atrasos.
2. Activación de producción mediante variables binarias
   y cotas Big M.
3. Capacidad de envasado y mezcla.
4. Stock de seguridad.
5. Disponibilidad máxima de horas extraordinarias.
6. Lotes mínimos y lead time de jarabe.
7. Reserva de fin de horizonte.
8. Compromisos de producción de la semana 12.

La función objetivo minimiza los costos de:

- Producción.
- Inventario.
- Atrasos.
- Preparaciones de envasado.
- Preparaciones de mezcla.
- Horas extraordinarias.
- Déficit de stock de seguridad.

La formulación completa se encuentra documentada
en el notebook y en el informe de la entrega.

---

## 8. Resolución y análisis — Parte B

### 8.1. Resolución del MIP

El modelo se resuelve mediante PuLP y CBC.

Para las corridas de optimización se registran:

- Valor de la función objetivo.
- Cota inferior.
- Brecha de optimalidad.
- Tiempo de resolución.
- Estado de terminación.
- Resultados de la verificación de factibilidad.

Las soluciones obtenidas por límite de tiempo se
reportan como soluciones factibles, sin atribuirles
optimalidad global no demostrada.

### 8.2. Políticas de referencia

Se implementaron las siguientes políticas:

- Lote por lote preliminar.
- Lote por lote reparado mediante optimización.
- Lote por lote ajustado mediante reglas heurísticas.

Las políticas factibles se comparan utilizando los
mismos parámetros y componentes de costo del modelo MIP.

### 8.3. Efecto de fin de horizonte

Se resuelve un escenario alternativo eliminando únicamente
las restricciones de reserva terminal.

La comparación considera:

- Costo total.
- Evolución semanal del inventario.
- Inventario neto final.
- Atrasos al cierre del horizonte.
- Cobertura de demanda de referencia.

El propósito es justificar la incorporación de una
reserva terminal que proteja la continuidad operacional.

### 8.4. Análisis de sensibilidad

Se vuelven a resolver los escenarios considerando
modificaciones en los siguientes parámetros:

| Palanca | Escenarios |
|---|---|
| Capacidad de mezcla | -10 % y +10 % |
| Nivel de servicio objetivo | -2 y +2 puntos porcentuales |
| Penalización de atraso | -50 % y +50 % |
| Incertidumbre de CIT-L05 | Desviaciones estándar originales y corregidas |

Se analiza el impacto sobre el costo total, inventario
medio, horas extraordinarias y desempeño operacional.

### 8.5. Cuadro de mando

Se generan indicadores de:

- Costo total desglosado.
- Atención oportuna de demanda.
- Inventario promedio.
- Rotación de inventario.
- Cumplimiento de reservas.
- Utilización de recursos.
- Horas extraordinarias por semana.

### 8.6. Comparación económica marginal

Se comparan los costos por caja vendible asociados a:

- Adelantar producción y mantener inventario.
- Utilizar horas extra de envasado.
- Utilizar horas extra de mezcla.
- Utilizar horas extra de ambos recursos.
- Aceptar atrasos penalizados.

La comparación incorpora el rendimiento productivo,
el sobrellenado y la disponibilidad efectiva de capacidad.

---

## 9. Verificación de integridad

La factibilidad de las soluciones se comprueba mediante
un verificador independiente del estado informado
por el solver.

El verificador revisa:

- Cumplimiento de restricciones matemáticas.
- Límites de las variables.
- Integralidad de las variables binarias.
- Balances de inventario y atrasos.
- Capacidad de envasado y mezcla.
- Disponibilidad de jarabe.
- Lotes mínimos.
- Compromisos de producción.
- Reserva terminal, cuando corresponde.

Las soluciones se evalúan utilizando tolerancias
numéricas para evitar interpretar diferencias de
precisión computacional como incumplimientos materiales.

El notebook incorpora comprobaciones mediante `assert`
para detectar inconsistencias en parámetros y resultados.

No se consideran válidas las soluciones que presenten
incumplimientos fuera de las tolerancias establecidas.

---

## 10. Traspaso a la Entrega Final — Parte C

La semana focal corresponde al 14 de diciembre de 2026.

El programa congelado se encuentra en:

`Parte A, B y C/traspaso_semana_12_26bb61bb099bce8f/`

Los archivos del paquete son:

| Archivo | Contenido |
|---|---|
| `programa_semana_12.csv` | Cantidades y líneas asignadas por SKU. |
| `capacidad_semana_12.csv` | Capacidad regular y extraordinaria. |
| `compromisos_semana_focal.csv` | Detalle de órdenes comprometidas. |
| `contexto_sku_semana_12.csv` | Contexto productivo por SKU. |
| `jarabe_disponible_semana_12.csv` | Disponibilidad de jarabe por familia. |
| `preparaciones_por_linea.csv` | Horas de preparación de envasado. |
| `preparaciones_mezcla_semanas_11_12.csv` | Preparaciones de jarabe. |
| `resumen_solver_base.csv` | Indicadores de resolución del modelo base. |
| `verificacion_traspaso.csv` | Comprobaciones de integridad. |
| `metadatos.json` | Identificación y trazabilidad de la solución. |
| `LEEME.txt` | Instrucciones de utilización del paquete. |

El programa semanal no constituye una secuencia detallada
de fabricación.

Los horarios, cambios de producto y cumplimiento temporal
de órdenes deberán evaluarse en la Entrega Final.

---

## 11. Supuestos y limitaciones

- La tasa de productos defectuosos se utiliza como
  aproximación de merma, suponiendo descarte de las
  unidades defectuosas.
- Las cantidades de producción se representan mediante
  variables continuas.
- El inventario inicial de jarabe se supone igual a cero.
- El jarabe preparado queda disponible durante la semana
  siguiente.
- Los tiempos de preparación representan provisiones
  tácticas y no cambios de producto secuenciados.
- La tarifa de horas extraordinarias de L1 se aproxima
  mediante la tarifa disponible para L2.
- El stock de seguridad admite déficits penalizados.
- La reserva terminal se calcula mediante la demanda
  pronosticada de las últimas cuatro semanas.
- La demanda posterior al horizonte no se pronostica
  explícitamente en el modelo.
- El límite de tiempo del solver puede impedir demostrar
  optimalidad global.

---

## 12. Reproducibilidad y trazabilidad

Se conserva la separación entre datos originales,
parámetros corregidos y resultados generados.

El notebook incorpora mecanismos de registro de:

- Versiones de bibliotecas.
- Semillas utilizadas.
- Parámetros de configuración.
- Identificadores de ejecución.
- Huellas digitales de archivos y soluciones.
- Resultados de optimización.
- Verificaciones de factibilidad.

El programa congelado debe conservarse sin modificaciones
manuales. Cualquier ajuste posterior debe almacenarse
como una nueva versión.

---

## 13. Uso de inteligencia artificial

Se utilizaron herramientas de inteligencia artificial
como apoyo en programación, revisión de código,
documentación y redacción.

Las decisiones metodológicas, los resultados y las
conclusiones fueron revisados por los integrantes
del equipo, quienes asumen la responsabilidad del
contenido entregado.
