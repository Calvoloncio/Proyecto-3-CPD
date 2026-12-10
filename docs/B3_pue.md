# B3 · PUE futuro

Autor: Lukas Meiselbach · Código: [proyecto_3_cpd/modelos/b3_pue.py](../proyecto_3_cpd/modelos/b3_pue.py)
· Entrega: `data/gold/modelos/B3/`

```bash
python -m proyecto_3_cpd.modelos.b3_pue      # ~2,5 min
```

## Para qué

La electricidad es el mayor gasto de un CPD y el PUE la multiplica: consumo total = consumo
de TI × PUE. Un sitio frío y seco refrigera con aire exterior (*free cooling*) casi todo el
año; uno caluroso o húmedo necesita enfriadoras. Y el clima se calienta. B3 da el PUE de cada
municipio para la vida útil de un CPD que se construya ahora (2026-2040).

| Columna del contrato | Qué es |
|---|---|
| `pue_estimado` | PUE anual medio con refrigeración por aire, clima de 2033 (centro de 2026-2040) |
| `dias_free_cooling` | Horas al año en que basta el aire exterior, en días equivalentes (horas / 24) |

Columnas extra: `pue_aire_actual` (clima 2016-2025), `pue_aire_2050`, `pue_aire_2050_alto`,
`pue_evap_estimado` (refrigeración evaporativa), `wue_evap_l_kwh` y `agua_evap_m3_mw_anio`
(agua de la evaporativa, la usa B1), `calentamiento_estimado_c`, `calentamiento_2050_c`,
`tendencia_c_decada`.

## Método

**1. Proyección del clima (serie temporal).** Temperatura media anual de las 275 celdas de
0,5° (NASA POWER, 1990-2025). Se comparan tres modelos:

| Modelo | Descripción |
|---|---|
| `ingenuo` (línea base) | Media de los años de entrenamiento |
| `tendencia` | Recta de mínimos cuadrados con todos los años de entrenamiento |
| `tendencia_15` | La misma recta con los últimos 15 años |

El modelo elegido, ajustado con 1990-2025, desplaza los días reales de 2016-2025 al año que
se quiera (método delta). Escenario alto: pendiente + 1,96 errores típicos.

**2. PUE hora a hora (modelo físico).** No hay PUE medidos de CPD españoles para entrenar, así
que el PUE sale de supuestos estándar de un CPD moderno. Las 24 h de cada día se reconstruyen
con una senoide entre la mínima y la máxima, con el punto de rocío constante en el día.

| Supuesto | Valor |
|---|---|
| Pérdidas fijas (SAI, distribución, iluminación) | 0,07 |
| Ventiladores | 0,04 |
| Free cooling por aire | hasta 18 °C; mixto hasta 27 °C; enfriadora por encima |
| Límite de humedad (ASHRAE) | sin free cooling si el punto de rocío supera 15 °C |
| Evaporativa | igual, con el bulbo húmedo (Stull) y tramo de 18 a 24 °C |
| Rendimiento de la enfriadora | COP = 7,5 − 0,15·T, entre 2 y 6 |
| Agua de la evaporativa | ~2 L/kWh en las horas con más de 18 °C |

**3. Por municipio.** Temperatura de la celda corregida por la altitud del municipio
(−6,5 °C/km) más el calentamiento del horizonte. Se interpola en una curva de PUE
precalculada por celda cada 0,5 °C.

## Validación (contrato: 60/20/20 por años)

| Tramo | Años | Uso |
|---|---|---|
| Entrenamiento | 1990-2010 | ajustar |
| Validación | 2011-2017 | elegir modelo → **`tendencia`** |
| Test | 2018-2025 | medir una sola vez (reentrenado con 1990-2017) |

| Test (2.200 celda-año) | MAE | RMSE | R² |
|---|---:|---:|---:|
| **Tendencia lineal** | **0,62 °C** | 0,76 °C | 0,94 |
| Línea base ingenua | 0,94 °C | 1,11 °C | 0,87 |

El modelo gana a la línea base (un 34 % menos de error), pero tiene un **sesgo de −0,50 °C**:
subestima el calentamiento, que se ha acelerado. Las cifras de 2033 y 2050 son prudentes y el
escenario alto (`pue_aire_2050_alto`) es más realista.

## Resultados (8.131 municipios)

| | Mínimo | Mediana | Máximo |
|---|---:|---:|---:|
| `pue_estimado` | 1,11 | 1,17 | 1,29 |
| `dias_free_cooling` | 29 | 248 | 364 |
| `pue_aire_2050` | 1,11 | 1,18 | 1,30 |
| `agua_evap_m3_mw_anio` | 18 | 5.370 | 15.900 |

Coherencia física: los mejores valores están en el Pirineo y la Meseta norte (Vielha, Burgos:
~1,14) y los peores en el valle del Guadalquivir (Sevilla: ~1,25). Barcelona sale peor que
Madrid por la humedad. Entre el mejor y el peor municipio hay ~0,17 de PUE: unos 1.500 MWh al
año por cada MW de TI.

## Limitaciones

- Las horas se reconstruyen a partir de datos diarios; no son medidas horarias.
- El modelo de PUE es simplificado: no distingue diseños (pasillo frío, inmersión...) y
  supone un CPD moderno (los antiguos rondan PUE 1,5).
- La tendencia lineal subestima el calentamiento reciente (sesgo −0,50 °C en test).
