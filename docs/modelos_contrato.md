# Contrato de los modelos

Cada compañero entrega su modelo igual, para que la tabla final y la web los lean sin tocar nada.
Esto se acuerda **una vez** y no se cambia sin avisar al grupo.

## Reglas

1. **Reparto 60/20/20.** 60 % entrenar · 20 % validar (elegir modelo y ajustar hiperparámetros) · 20 % test (se mira **una sola vez**, con el modelo ya elegido).
   - Serie temporal → `entrega.split_temporal_60_20_20(df)`: por fechas, sin mezclar.
   - Modelo por municipio → `entrega.split_grupos_60_20_20(df["prov_code"])`: provincias enteras.
   - Series de menos de 10 fechas (anuales): no se puede 60/20/20; usar backtest de origen móvil y decirlo en `notas`.
2. `random_state = 42` (`entrega.SEMILLA`). Precios y alquileres, en logaritmo.
3. **Siempre una línea base ingenua** con la que comparar. Si el modelo no la gana, se dice.
4. `mun_code` siempre **texto de 5 dígitos** (`"01001"`, nunca `1001`).
5. Una rama por modelo: `modelo/<ID>-<nombre>` (p. ej. `modelo/C1-alquiler`). Una columna del contrato la entrega **un solo** modelo.

## Qué se entrega

```
notebooks/<ID>_<nombre>.ipynb
data/gold/modelos/<ID>/
    predicciones.parquet   salida natural del modelo (por municipio, o año/fecha + región)
    por_municipio.parquet  solo si lo anterior NO tiene mun_code: mun_code + columnas del contrato
    metricas.json          lo escribe entrega.guardar_entrega()
```

Todo se escribe con **`entrega.guardar_entrega(id, predicciones, metricas, por_municipio=None)`**, que
comprueba el contrato y lanza un error claro si algo falla (mun_code mal, columnas que faltan, duplicados...).

## Columnas por modelo (nombres y unidades fijos)

| Modelo | Columnas por municipio | Filtro de la web |
|---|---|---|
| A3 | `precio_luz_eur_mwh_p10`, `_p50`, `_p90` (€/MWh) | gasto mensual, riesgo |
| A4 | `factor_precio_industrial` (precio final / spot) | gasto mensual |
| B1 | `prob_sequia` (0-1) | riesgo |
| B3 | `pue_estimado`, `dias_free_cooling` | gasto mensual |
| B5 | `precio_agua_eur_m3` | gasto mensual |
| C1 | `alquiler_eur_m2`, `alquiler_es_real` (bool) | presupuesto, viviendas |
| C5 | `ocupados_industria`, `paro_industria` | trabajadores especializados |
| C6 | `suelo_eur_m2_2030` | presupuesto |
| D2 | `prob_sismo_m5_30a` (0-1) | riesgo |
| D3 | `trabajadores_30min`, `trabajadores_60min` | de dónde vienen los trabajadores |
| D6 | `van_p10`, `van_p50`, `van_p90`, `prob_van_positivo`, `anios_retorno` | riesgo |
| E1 | `prob_cpd_pu` (0-1, parecido con los municipios donde ya hay CPD) | contraste de la nota de viabilidad |

Se pueden añadir columnas extra (p. ej. C1 entrega `alquiler_error_log_sd` para el Montecarlo), con nombre que no choque con otro modelo.
Para un modelo que no esté en la tabla, **añadirlo a `CONTRATO` en `entrega.py` antes** de entregarlo.

## Entregas en uso

| Modelo | Autor | Código | Estado |
|---|---|---|---|
| A1 · Demanda eléctrica por comunidad | Marvin | `proyecto_3_cpd/modelos/a1_demanda.py` | En uso |
| A3 · Escenarios del precio de la luz | Marvin | `proyecto_3_cpd/modelos/a3_precio.py` | **En uso** |
| A3 · Escenarios del precio de la luz | Javier | (notebook borrado de `main`) | Conservado en `data/gold/modelos/_comparar/A3_javier/`, **no en uso**: entrenado con la serie de precios antigua (ver su `LEEME.md`) |
| C1 · Imputación del alquiler | Javier | `notebooks/C1_alquiler.ipynb` (borrado de `main`) | En uso |
| B3 · PUE futuro | Lukas | `proyecto_3_cpd/modelos/b3_pue.py` · [docs/B3_pue.md](B3_pue.md) | Entregado |
| B1 · Sequía y embalses | Lukas | `proyecto_3_cpd/modelos/b1_sequia.py` · [docs/B1_sequia.md](B1_sequia.md) | Entregado |

El motor de la web lee las entregas con `proyecto_3_cpd/core/modelos_grupo.py` (ver el
README, «Modelos dentro del motor»).

Las carpetas de `data/gold/modelos/` que empiezan por `_` no son entregas: `tabla_final` y la web no las leen.

## Tabla final

```
python -m proyecto_3_cpd.modelos.tabla_final
```

Une todas las entregas a la identificación del municipio y escribe `data/gold/tabla_final.parquet`.
Imprime qué modelos están y qué % de municipios cubre cada uno. Falla si dos modelos entregan la misma columna.

## Orden de trabajo (plazo: antes del miércoles 9)

1. Imprescindibles para los filtros: C1, A3, B3, B5, D3, C6.
2. Riesgo: B1, D2 y, al final, D6 (necesita A3, A4, B3 y C1 ya entregados).
3. El resto, si queda tiempo.
