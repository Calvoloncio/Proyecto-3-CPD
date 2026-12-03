# Capa Oro (`data/gold`) — 2026-12-01

```bash
python -m etl.build_gold       # Plata -> Oro (~10 s)
python -m etl.validate_gold    # 35 comprobaciones
```

Es lo único que deben leer la web y el modelo. Una fila por municipio, sin cruces pendientes.

| Tabla | Filas | Para qué |
|---|---:|---|
| `municipios.parquet` | 8.131 × 90 | Todas las variables de los filtros y del modelo |
| `municipios_geo.parquet` | 8.131 | Polígonos para el mapa (GeoParquet) |
| `movilidad_origenes.parquet` | 104.797 | Ficha del municipio: de qué zonas vienen sus trabajadores |
| `precio_electricidad.parquet` | 7 | €/kWh para empresas por banda de consumo (modelo de costes) |
| `diccionario.parquet` | — | Descripción de cada columna |

## Filtros de la web y columnas que los cubren

| Filtro | Columnas | Notas |
|---|---|---|
| Provincia | `prov_code`, `prov_name`, `ccaa_name` | |
| Tamaño del CPD (MW) | `capacidad_max_nudo_25km_mw`, `capacidad_max_nudo_50km_mw`, `dist_nudo_con_capacidad_km`, `dist_subestacion_220kv_km`, `dist_subestacion_400kv_km` | Capacidad de acceso de REE (nov. 2026). El 26 % de los nudos no se ha podido ubicar: la capacidad real puede ser algo mayor de la que se muestra |
| Presupuesto (CAPEX) | `precio_suelo_eur_m2` (+ coste por MW como parámetro) | Suelo por provincia y tramo de tamaño del municipio, no por municipio |
| Gasto mensual | `precio_electricidad.parquet`, `coste_agua_eur_m3`, `temp_media_corr_c_normal`, `dias_media_bajo_18c_normal` (refrigeración libre) | Electricidad: mismo precio en toda España; el clima cambia cuánta se consume (PUE) |
| Internet | `pct_ftth`, `pct_cobertura_1gbps`, `pct_5g`, `dist_ixp_km`, `dist_amarre_cable_km` | |
| Riesgo | `estres_hidrico_score`, `estres_hidrico_tendencial_2050_score`, `riesgo_inundacion_fluvial_score`, `n_terremotos_m4_50km`, `pct_superficie_natura` | Sin zonas inundables SNCZI (descarga manual pendiente) |
| Trabajadores especializados | `ocupados_cualificados_30km`, `ocupados_cualificados_60km`, `pct_ocupados_cualificados`, `pct_estudios_superiores` | Bolsa de directivos/profesionales/técnicos que viven cerca |
| De dónde vienen los trabajadores | `trabajadores_habituales_zona`, `pct_trabajadores_de_fuera_zona`, `n_zonas_origen_trabajadores`, `parados_30km` + `movilidad_origenes.parquet` | Movilidad del Mitma, oct. 2024, solo viajes habituales (≥8 días) |
| Viviendas disponibles | `alquiler_mensual_eur`, `pct_viviendas_vacias`, `viviendas_vacias` | Viviendas vacías solo en ~3.100 municipios: no usar como filtro obligatorio |

## Reglas de construcción

- **Último dato disponible** de cada fuente; `anio_*` indica el año cuando varía.
- **Relleno desde un nivel superior** cuando no hay dato municipal, indicado en `*_nivel`:
  alquiler (mediana provincial) y suelo (provincia + tramo → provincia → CCAA → nacional).
- **Vecino más cercano** para los ~89 municipios costeros cuyo punto cae fuera de los
  polígonos de Aqueduct (riesgo de sequía y riesgo hídrico global).
- Distancias en línea recta desde un punto interior del municipio.

## Geolocalización de los nudos de REE (mejorada)

REE publica los nudos solo con nombre y tensión. Ahora se ubican así:

| Método | Nudos | Con capacidad > 0 |
|---|---:|---:|
| Nombre igual a una subestación de OSM | 562 | 204 |
| Nombre de OSM muy parecido (misma tensión) | 61 | 30 |
| Municipio homónimo en la misma CCAA (aproximado) | 75 | 40 |
| Sin ubicar | 239 | 100 |

Antes solo se ubicaba el 49 %; ahora el 74 %.

## Limitaciones conocidas

- 5 códigos de municipio posteriores al mapa de 2022 (`15026`, `15063`, `36011`, `36012`,
  `48916`) no están en la tabla: sus datos se pierden hasta actualizar los límites municipales.
- La movilidad del Mitma agrupa los municipios pequeños en zonas: varios municipios comparten
  `zona_movilidad` y sus valores de movilidad.
- Las cifras de movilidad son estimaciones a partir de telefonía móvil.
