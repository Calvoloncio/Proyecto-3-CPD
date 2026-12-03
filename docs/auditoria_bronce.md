# Auditoría de la capa Bronce (`data/raw`) — 2026-11-27

> **Actualización 2026-12-01:** el ADRH se volvió a descargar completo (`validate_raw`: 0 errores)
> y se añadieron las tablas del INE de ocupados por municipio (`ine_ocupados`, 104 tablas),
> viviendas vacías (`ine_censo`, tabla 59531) y coste del agua por CCAA (`ine_agua`, tabla 53456).
> El descargador del INE ahora comprueba que la última fila de cada CSV está completa.
> Siguen pendientes las descargas manuales: alquiler, suelo, zonas inundables, fibra y movilidad.

Comprobación con `python -m etl.validate_raw` (58 comprobaciones) y revisión manual de
cada fuente. Objetivo: saber si los datos descargados son correctos y qué falta para
la web de recomendación de municipios.

## 1. Estado de cada fuente

| Fuente | Estado | Cobertura comprobada | Observaciones para Plata |
|---|---|---|---|
| municipios (IGN 2022) | OK | 8.131 municipios, 52 provincias | Excluir códigos 53/54 (86) y fusionar 6 polígonos partidos |
| ine_padron | OK | 8.136 municipios, 2011-2025, 49,1 M hab. | — |
| **ine_adrh / indicadores_demograficos** | **ERROR: truncado** | Solo 3.067 municipios (provincias 01-19). La última fila está cortada (Guadalajara 19246) | **Volver a descargar** (la descarga falló por DNS, ver `_log_nuevas_fuentes_2.txt`) |
| ine_adrh / renta | OK | 8.139 municipios, 2015-2023 | CSV en UTF-8 con BOM, decimales con coma |
| ine_censo / estudios | OK | 7.563 municipios (≥50 hab.), 2021-2024 | El INE no publica los <50 hab. Los números llevan punto de miles ("2.503") |
| sepe_paro | OK | 2023-01 → 2026-09, ~8.135 municipios/mes | Cabecera en la fila 2, latin-1 |
| ree demanda / generación / precios / CO2 | OK | 2015-2025, 19 CCAA + peninsular; spot 132 meses | Faltan 8 ficheros de renovables de Ceuta 2015-2022 (REE no los publica): normal |
| ree_capacidad | OK (1 sola publicación) | 953 nudos, nov-2026 | Sin coordenadas: cruzar por nombre con subestaciones OSM |
| open_meteo | OK | 275 celdas, solo 2024 | Redundante con NASA POWER; mantener como contraste |
| nasa_power | OK | 275 celdas, 1990-2025 diario | Corregir temperatura por altitud (−6,5 °C/km) |
| elevacion | OK | 8.217 municipios | — |
| aqueduct | OK | 298 unidades en España | `-9999` = nulo; necesita geopandas para asignar a municipios |
| embalses (BD-Embalses) | OK | ZIP íntegro | Es un Access `.mdb`: hace falta `access-parser` o `mdbtools` para leerlo |
| natura2000 | OK | GML íntegro | Intersección con polígonos municipales (geopandas) |
| osm (8 capas) | OK | 3.455 subestaciones, 9.937 salidas de autopista, 54 aeropuertos… | Filtrar los puntos fuera de España |
| peeringdb | OK | 18 IXP, 69/72 CPD con coordenadas | 3 CPD sin coordenadas |
| sismicidad (EMSC) | OK | 45.224 eventos M≥2, 2000-2026 | Filtrar por distancia (incluye PT, FR, Marruecos) |
| cables_submarinos | OK | ~66 amarres cerca de España | — |
| eurostat_precios | OK | 8 países, semestral | — |

Arreglo en el código: `etl/validate_raw.py` leía los CSV del INE como ISO-8859-15 y buscaba
la columna `Municipios`, así que daba un falso error en el Censo. Ahora lee UTF-8 con BOM,
toma la primera columna como municipio y avisa si un fichero está truncado.

## 2. Filtros de la web y cobertura de datos

| Filtro / necesidad | ¿Tenemos datos? | Con qué |
|---|---|---|
| Provincia | Sí | municipios |
| Tamaño del CPD (MW que puede pedir) | Sí, aproximado | REE capacidad de acceso + subestaciones OSM (tensión, distancia) |
| Gasto mensual: electricidad | Sí | REE spot + Eurostat no doméstico (+ peajes como constante) |
| Gasto mensual: agua | **No** | Falta precio del agua |
| Gasto mensual: internet / conectividad | Parcial | Distancia a IXP y cables; falta cobertura de fibra |
| Gasto mensual: refrigeración (clima) | Sí | NASA POWER + altitud |
| Presupuesto (CAPEX) | Parcial | El coste de construcción por MW es un parámetro; **falta precio del suelo** |
| Riesgo / tiempo de retorno | Parcial | Sismicidad, Aqueduct, Natura 2000; **falta inundación** |
| Trabajadores especializados en el municipio | **No** | Solo nivel de estudios (Censo); faltan ocupados por sector/ocupación |
| De dónde vienen los trabajadores | **No** | Faltan los desplazamientos al lugar de trabajo |
| Viviendas disponibles | **No** | Faltan viviendas vacías y precio del alquiler |

## 3. Qué falta (por prioridad)

| # | Dataset | Para qué filtro | Fuente | Descarga |
|---|---|---|---|---|
| 1 | ADRH indicadores demográficos (re-descarga) | Demografía | INE tabla 30832 | Automática: `python -m etl.download_all ine_extra` (borrar antes el CSV truncado) |
| 2 | Ocupados por actividad / ocupación por municipio | Trabajadores especializados | INE Censo 2021 (mismo sistema de CSV masivo que los estudios) o afiliados a la Seguridad Social por municipio | Automatizable igual que `ine_censo` |
| 3 | Desplazamientos residencia → trabajo | De dónde vienen los trabajadores | INE Censo 2021, movilidad al lugar de trabajo | CSV del INE |
| 4 | Viviendas (principales / vacías) por municipio | Viviendas disponibles | INE Censo 2021, viviendas | CSV del INE |
| 5 | Precio del alquiler por municipio | Viviendas / coste personal | MIVAU, Sistema Estatal de Referencia del Precio del Alquiler | XLSX manual |
| 6 | Precio del agua (€/m³) | Gasto mensual | INE, Estadística sobre el suministro y saneamiento del agua (por CCAA) | Tabla del INE |
| 7 | Precio del suelo urbano/industrial | Presupuesto | MIVAU, precio medio del suelo urbano (solo municipios >50.000 hab.) | XLS manual |
| 8 | Zonas inundables SNCZI | Riesgo | MITECO | Manual (CAPTCHA) → `data/raw/snczi/` |
| 9 | Cobertura de banda ancha / fibra | Internet | Ministerio para la Transformación Digital, informe de cobertura por municipio | XLSX manual |
| 10 | Peligrosidad sísmica normativa | Riesgo | IGN / NCSE-02 | Manual (opcional: ya hay sismicidad observada) |

Lo que no necesita dataset y se fija como supuesto del modelo: coste de construcción por MW,
PUE/WUE por tipo de refrigeración, peajes eléctricos (tarifa 6.1TD), vida útil y salarios medios.
