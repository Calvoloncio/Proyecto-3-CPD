# B1 · Sequía y embalses

Autor: Lukas Meiselbach · Código: [proyecto_3_cpd/modelos/b1_sequia.py](../proyecto_3_cpd/modelos/b1_sequia.py)
· Entrega: `data/gold/modelos/B1/`

```bash
python -m proyecto_3_cpd.modelos.b1_sequia      # ~2 min
```

## Para qué

El agua puede bloquear un CPD grande aunque sea barata. Uno con refrigeración evaporativa
gasta miles de m³ por MW y año (`agua_evap_m3_mw_anio` de B3). En sequía, las
confederaciones restringen usos y la concesión para un consumo nuevo puede no llegar.

| Columna del contrato | Qué es |
|---|---|
| `prob_sequia` (0-1) | Probabilidad de que la cuenca del municipio baje del 40 % de llenado algún mes de los próximos 12 meses |

Columnas extra:
- `prob_sequia_fuente`: `reservas_cuenca` (7.990 municipios) o `spi_climatologico` (141: islas, Ceuta y Melilla, que no están en el boletín de embalses; para ellos es la probabilidad climatológica de una sequía meteorológica severa en 12 meses);
- `cuenca`, `pct_llenado_ultimo`, `pct_meses_bajo_40_desde_1990`, `spi12_actual`, `pct_meses_sequia_severa`;
- `riesgo_hidrico` (índice 0-100), `nivel_riesgo_hidrico` (bajo / medio / alto) y `recomendacion_refrigeracion`.

Ficheros extra: `prevision_cuencas.parquet` (llenado real desde 2015 y previsión a 12 meses
con p10, p50 y p90, para el dashboard) y `backtest.parquet`.

## Método

**1. Reservas por cuenca (serie temporal).** % de llenado mensual de las 16 demarcaciones
desde 1990: suma de reservas / suma de capacidades de los embalses que informan cada semana
(boletín hidrológico de MITECO, capa Plata). Se comparan:

| Modelo | Descripción |
|---|---|
| `ingenuo` (línea base) | Repetir los últimos 12 meses |
| `sarima` | SARIMA(1,0,1)(0,1,1)₁₂ |
| `ets` | Holt-Winters, tendencia amortiguada y estacionalidad aditiva |

Para cada cuenca se elige `sarima` o `ets` en validación. Con el elegido, ajustado a toda la
serie, se simulan **1.000 trayectorias** de los próximos 12 meses: `prob_sequia` es la
fracción de trayectorias que bajan del 40 % algún mes.

**2. Sequía meteorológica (SPI-12)** por celda de 0,5° (NASA POWER 1990-2025): lluvia
acumulada en 12 meses estandarizada con una gamma por mes del año (referencia 1991-2020).
SPI ≤ −1,5 = sequía severa.

**3. Cuenca de cada municipio:** votación de los 5 embalses geolocalizados más cercanos
(≤ 150 km), con respaldo por provincia en Barcelona, Girona, A Coruña y Pontevedra, cuyos
embalses no se pudieron ubicar (nombres en catalán y gallego que no casan con OSM).

**4. Índice de riesgo hídrico (0-100)** = 40 % reservas + 30 % sequía severa + 30 % Aqueduct.
- Reservas = mitad `prob_sequia` + mitad % de meses bajo el 40 % desde 1990. Así cuenta el
  déficit estructural; sin esto, el Segura salía con riesgo medio.
- Sequía: 15 % de meses o más = valor máximo (lo normal es ~7 %).
- Sin cuenca, las otras dos piezas pesan 50/50.
- Niveles: bajo < 33, medio 33-60, alto > 60.

## Validación (contrato: 60/20/20 por meses)

| Tramo | Meses | Uso |
|---|---|---|
| Entrenamiento | ene. 1990 - ene. 2012 | ajustar |
| Validación | feb. 2012 - jun. 2019 | elegir modelo por cuenca: `sarima` en 14, `ets` en 2 (Júcar y Segura) |
| Test | jul. 2019 - nov. 2026 | medir una sola vez |

En validación y en test se hacen previsiones a 12 meses desde orígenes móviles, uno cada 12
meses, que es el horizonte que usa la web. MAE medio en validación: SARIMA 7,9 · Holt-Winters
9,7 · ingenuo 10,7 puntos de %.

| Test (1.344 meses-cuenca) | MAE (pp) | RMSE (pp) | R² |
|---|---:|---:|---:|
| **Modelo elegido** | **6,5** | 9,2 | 0,82 |
| Línea base ingenua | 10,5 | 13,6 | 0,60 |

Gana a la línea base en **15 de 16 cuencas**. Pierde por muy poco en el Segura (7,9 frente a
7,7), una cuenca que depende del trasvase Tajo-Segura y se mueve poco.

## Resultados (nov. 2026)

| Cuenca | Llenado | `prob_sequia` | % meses < 40 % desde 1990 |
|---|---:|---:|---:|
| Segura | 47 % | 0,42 | 76 % |
| Duero | 43 % | 0,37 | 5 % |
| Júcar | 52 % | 0,32 | 56 % |
| Tajo | 51 % | 0,30 | 9 % |
| Ebro | 45 % | 0,26 | 3 % |
| Galicia Costa | 44 % | 0,19 | 1 % |

Riesgo hídrico por municipio: 2.099 bajo, 5.728 medio, 304 alto (Murcia, Alicante, Baleares,
Almería...).

## Limitaciones

- El umbral del 40 % es una referencia: cada plan de sequía usa sus propios índices de estado
  por sistema de explotación.
- La cuenca se asigna por los embalses cercanos y puede fallar cerca de una divisoria.
- Los pesos del índice son una decisión del equipo y no se han calibrado con restricciones
  reales a CPD.
- Las islas solo tienen la parte meteorológica y la de Aqueduct.
