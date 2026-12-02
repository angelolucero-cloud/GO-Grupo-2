# GO-Grupo-2

## Caso Integrador: Bebidas del Maipo S.A.

**Asignatura:** Gestión de Producción de Bienes y Servicios  
**Universidad:** Universidad de Santiago de Chile  
**Grupo:** 2

### Integrantes

- Catalina Armijo
- Valentina Benítez
- Catalina Donoso
- Angelo Lucero
- Felipe Ralde

---

## 1. Descripción del proyecto

Este repositorio contiene el desarrollo del caso integrador 
Bebidas del Maipo S.A., orientado al análisis de calidad, 
pronóstico de demanda, planificación de producción e inventario 
y posterior secuenciamiento de operaciones.

Las entregas se encuentran vinculadas mediante parámetros y 
resultados generados computacionalmente, permitiendo mantener 
la trazabilidad de las decisiones adoptadas.

---

## 2. Estructura del repositorio

```text
GO-Grupo-2/
│
├── Entrega 1/
├── Entrega 2/
├── RETRO_1/
├── datos/
└── README.md
```

| Carpeta | Contenido |
|---|---|
| `Entrega 1/` | Desarrollo original de calidad y pronóstico. |
| `RETRO_1/` | Correcciones y parámetros actualizados de la Entrega 1. |
| `Entrega 2/` | Modelo de planificación de producción e inventario. |
| `datos/` | Archivos originales del caso integrador. |

---

## 3. Entrega 1 — Calidad y pronóstico

El análisis se divide en tres etapas:

- **Parte A:** Control estadístico de procesos, capacidad, 
  calidad por atributos y cuantificación económica del 
  sobrellenado.
- **Parte B:** Diagnóstico y pronóstico de demanda de los 
  nueve SKU, tratamiento de ventas censuradas, validación 
  temporal y reconciliación jerárquica.
- **Parte C:** Consolidación de parámetros utilizados como 
  entrada para la Entrega 2.

---

## 4. Correcciones de la Entrega 1

La carpeta `RETRO_1/` contiene las modificaciones realizadas 
a partir de la retroalimentación docente.

Las principales correcciones corresponden a:

- Revisión del cálculo de capacidad del proceso en Fase II.
- Evaluación de pronósticos mediante validación temporal anidada.
- Análisis de sensibilidad de la incertidumbre de CIT-L05.
- Diferenciación entre tasa de productos defectuosos y merma 
  productiva.
- Verificación de unidades y parámetros de sobrellenado.
- Evaluación de cobertura de los intervalos de predicción.
- Consolidación de la tabla de traspaso corregida.

La Entrega 2 utiliza los parámetros actualizados de 
`RETRO_1/tabla_traspaso_retro.csv`, conservando la versión 
original de la Entrega 1 para efectos de trazabilidad.

---

## 5. Entrega 2 — Planificación de producción e inventario

Se desarrolla un modelo de programación lineal entera mixta 
(MIP) para determinar un plan de producción de nueve SKU 
durante un horizonte de 13 semanas, considerando dos líneas 
de envasado y una mezcladora compartida.

### Parte A — Formulación matemática

- Balance de inventario y atrasos.
- Activación de producción y determinación de Big M.
- Capacidad de envasado y mezcla.
- Stock de seguridad.
- Horas extraordinarias.
- Lotes mínimos y lead time de jarabe.
- Restricción de fin de horizonte.
- Compromisos de producción de la semana 12.
- Función objetivo de minimización de costos.

### Parte B — Resolución y análisis

- Resolución del modelo mediante PuLP y CBC.
- Verificación independiente de factibilidad.
- Comparación con políticas heurísticas de referencia.
- Evaluación del efecto de fin de horizonte.
- Análisis de sensibilidad de capacidad de mezcla, nivel 
  de servicio y penalización por atraso.
- Evaluación de la incertidumbre de CIT-L05.
- Cuadro de mando de indicadores operacionales y económicos.
- Comparación de costos marginales de horas extra, 
  inventario y atrasos.

### Parte C — Traspaso a la Entrega Final

Consolidación y verificación del programa congelado de 
producción de la semana 12, correspondiente al 14 de diciembre 
de 2026.

El programa incorpora:

- Cantidades brutas y vendibles por SKU.
- Asignación de líneas de envasado.
- Horas de procesamiento y preparación.
- Disponibilidad de jarabe.
- Compromisos de producción.
- Capacidad regular y extraordinaria.

Estos resultados constituyen los insumos para el 
secuenciamiento detallado de la Entrega Final.

---

## 6. Integridad y trazabilidad

El modelo incorpora verificaciones de los parámetros 
heredados, consistencia de unidades y factibilidad de 
las soluciones.

Se registran los principales indicadores de resolución:

- Valor de la función objetivo.
- Cota inferior.
- Brecha de optimalidad.
- Tiempo de resolución.
- Estado de terminación del solver.
- Configuración y semillas utilizadas.
- Incumplimientos detectados por el verificador.

Las soluciones cuya optimalidad global no ha sido demostrada 
se reportan como soluciones factibles, sin atribuirles una 
condición de optimalidad no verificada.

Se conserva la separación entre datos originales, parámetros 
corregidos y resultados de planificación para facilitar la 
revisión de las decisiones metodológicas y computacionales.

---

## 7. Acceso a las entregas

- [Entrega 1](./Entrega%201/)
- [Correcciones de la Entrega 1](./RETRO_1/)
- [Entrega 2](./Entrega%202/)
- [Datos originales](./datos/)
