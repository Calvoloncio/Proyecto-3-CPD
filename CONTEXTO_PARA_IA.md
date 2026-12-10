# CONTEXTO DEL PROYECTO — léelo antes de ayudar

> **Para la IA que lea esto:** es el contexto completo del Proyecto 3 del Máster en IA y Big
> Data. Úsalo para entender qué se ha hecho, por qué y cómo hay que seguir trabajando. Antes de
> proponer cambios, respeta las convenciones de la sección 6 y las decisiones de la sección 7.
> No inventes datos ni fuentes: si algo no está aquí ni en `docs/`, dilo.
>
> **Para los compañeros:** puedes pegar este archivo entero en ChatGPT, Claude, Gemini, etc.
> como primer mensaje, y después preguntar lo que necesites.

Última actualización: 2026-12-03.

---

## 1. Qué es el proyecto

**Asignatura:** Proyecto 3 (P3), módulo de Sistemas de Big Data, Máster en IA y Big Data.
**Grupo 2:** Marvin Esteban, Lukas Meiselbach y Javier Givica.
**Defensa:** semana del 14 de diciembre de 2026.

**Enunciado oficial (resumen):** crear una plataforma Big Data que analice y prediga la
viabilidad de instalar un **Centro de Procesamiento de Datos (CPD)** en cualquier municipio
español. Usa variables técnicas, energéticas, medioambientales, demográficas, económicas y de
infraestructuras, da una puntuación de viabilidad y hace previsiones a corto y medio plazo.
Pide: fuentes de datos, ETL, limpieza, data lake / data warehouse, EDA, correlaciones, modelos de
machine learning, simulador de escenarios, dashboards y series temporales (p. ej. demanda
eléctrica a 10 años).

**Nuestro enfoque:** somos **una web independiente que recomienda el mejor sitio**. No somos
una constructora ni la empresa que quiere el CPD. El usuario pone **filtros o requisitos** que
debe cumplir el municipio:

- presupuesto;
- tamaño del CPD (MW / hardware);
- riesgo (tiempo de recuperación de la inversión);
- gasto mensual (electricidad, agua, internet...);
- provincia;
- trabajadores especializados en la zona y de dónde vienen;
- viviendas disponibles.

La web muestra los municipios que **cumplen todos los filtros**. Si ninguno los cumple, muestra
**la opción más cercana**: la que cumple más filtros o la que se queda más cerca de los que no
cumple.

**Entregables:** especificación, prototipo funcional, vídeo con casos de prueba, manual de
instalación y despliegue, manual de usuario, código comentado en control de versiones e
informes de origen de datos, análisis, visualización, cuadro de mando y sistema de
almacenamiento.

---

## 2. Arquitectura: data lake en capas (Bronce → Plata → Oro)

```
Fuentes públicas (INE, REE, MITECO, Mitma, MIVAU, OSM, NASA...)
        │  etl/download/*.py        (solo librería estándar; descargas reanudables)
        ▼
BRONCE  data/raw/<fuente>/          datos tal cual llegan (2,8 GB, NO están en este Drive)
        │  etl/clean/*.py           (limpieza, tipado, una tabla por fuente)
        ▼
PLATA   data/silver/<carpeta>/*.parquet   46 tablas limpias y validadas
        │  etl/build_gold.py        (cruces, distancias, rellenos, una fila por municipio)
        ▼
ORO     data/gold/*.parquet         lo único que leen la web y los modelos
```

- **Unidad de análisis:** el municipio, identificado por el **código INE de 5 dígitos**
  (`mun_code`, siempre texto: "01001").
- **Formato:** Parquet con compresión zstd. Se puede leer con pandas o DuckDB.
- **Cada capa tiene su validador**, que hay que pasar después de cada cambio.

### Comandos (desde la raíz del proyecto)

```bash
pip install -r requirements.txt

python -m etl.download_all          # Bronce: todas las descargas (horas por el clima)
python -m etl.download_all ine_extra complementarias   # solo algunas fuentes
python -m etl.validate_raw          # 57 comprobaciones

python -m etl.clean_all             # Plata (~3 min)
python -m etl.clean_all energia     # solo un paso: maestro, demografia, socioeconomico,
                                    # empleo_vivienda, complementarias, energia, agua,
                                    # clima, infraestructuras
python -m etl.validate_silver       # ~137 comprobaciones

python -m etl.build_gold            # Oro (~10 s)
python -m etl.validate_gold         # 35 comprobaciones
```

**Estado a 2026-12-03:** Bronce con 0 errores, Plata con 0 errores (46 tablas), Oro con 0
errores.

---

## 3. Qué hay en este Drive

```
CONTEXTO_PARA_IA.md      este archivo
README.md                instrucciones rápidas
requirements.txt
config/                  settings.py (rutas, URLs, parámetros) · enums.py (lista de fuentes)
etl/                     todo el código (descarga, limpieza, oro y validadores)
docs/                    informes: fuentes_datos.md, auditoria_bronce.md, capa_plata.md, capa_oro.md
data/silver/             capa Plata (Parquet), con LEEME.md y diccionario_datos.parquet
data/gold/               capa Oro (Parquet), con diccionario.parquet
```

Bronce (`data/raw`) no se sube porque ocupa 2,8 GB y se regenera con
`python -m etl.download_all`. La única fuente que necesita un paso manual son las zonas inundables
del SNCZI (ver sección 8).

### Leer los datos

```python
import pandas as pd

m = pd.read_parquet("data/gold/municipios.parquet")  # 8.131 municipios × 90 columnas
d = pd.read_parquet("data/gold/diccionario.parquet")  # qué significa cada columna
```

```sql
-- DuckDB
SELECT mun_name, prov_name, capacidad_max_nudo_50km_mw, ocupados_cualificados_30km
FROM 'data/gold/municipios.parquet'
WHERE capacidad_max_nudo_50km_mw >= 100 AND pct_ftth >= 90 AND estres_hidrico_score <= 3
ORDER BY capacidad_max_nudo_50km_mw DESC;
```

---

## 4. Capa Oro (`data/gold`)

| Tabla | Filas | Contenido |
|---|---:|---|
| `municipios.parquet` | 8.131 | Una fila por municipio con todas las variables |
| `movilidad_origenes.parquet` | ~105.000 | Para cada zona de destino, zonas de las que llegan sus trabajadores habituales |
| `precio_electricidad.parquet` | 7 | €/kWh para empresas en España por banda de consumo anual (Eurostat, sin IVA) |
| `municipios_geo.parquet` | 8.131 | Polígonos simplificados para mapas (GeoParquet, EPSG:4326) |
| `diccionario.parquet` | — | Descripción de las columnas |

### Columnas de `municipios.parquet` por filtro de la web

| Filtro | Columnas |
|---|---|
| Identificación | `mun_code`, `mun_name`, `prov_code`, `prov_name`, `ccaa_code`, `ccaa_name`, `lat`, `lon`, `area_km2`, `elevacion_m` |
| Demografía | `poblacion`, `densidad_hab_km2`, `var_poblacion_10a_pct`, `edad_media`, `pct_65_o_mas`, `tamano_medio_hogar`, `pct_estudios_superiores`, `renta_neta_media_persona`, `renta_mediana_unidad_consumo`, `paro_medio_12m`, `paro_por_100_hab` |
| **Tamaño del CPD (energía)** | `capacidad_max_nudo_25km_mw`, `capacidad_max_nudo_50km_mw` (MW libres en la red de REE cerca), `capacidad_disponible_nudo_mw`, `dist_nudo_con_capacidad_km`, `dist_subestacion_{45,132,220,400}kv_km`, `n_subestaciones_{220,400}kv_25km`, `n_centrales_renovables_25km`, `pct_renovable_ccaa` |
| **Presupuesto** | `precio_suelo_eur_m2`, `precio_suelo_nivel`, `tramo_poblacion` |
| **Gasto mensual** | `coste_agua_eur_m3` + `precio_electricidad.parquet` + clima (`temp_media_corr_c_normal`, `dias_media_bajo_18c_normal` = días aptos para refrigerar con aire exterior) |
| **Internet** | `pct_ftth`, `pct_cobertura_1gbps`, `pct_5g`, `dist_ixp_km`, `dist_amarre_cable_km`, `dist_cpd_existente_km`, `n_cpd_existente_50km` |
| **Riesgo** | `estres_hidrico_score`, `estres_hidrico_tendencial_2030_score`, `estres_hidrico_tendencial_2050_score`, `riesgo_sequia_score`, `riesgo_inundacion_fluvial_score`, `riesgo_hidrico_global_score`, `n_terremotos_m3_50km`, `n_terremotos_m4_50km`, `pct_superficie_natura` |
| Clima | `temp_media_corr_c_normal`, `temp_max_abs_corr_c_normal`, `humedad_media_pct_normal`, `viento_medio_ms_normal`, `precipitacion_mm_normal`, `dias_max_35c_normal`, `temp_media_corr_c_ultimos5` |
| Logística | `dist_salida_autopista_km`, `dist_aeropuerto_km`, `dist_puerto_km`, `dist_ferrocarril_mercancias_km`, `dist_embalse_km` |
| **Trabajadores especializados** | `ocupados`, `ocupados_cualificados`, `pct_ocupados_cualificados`, `ocupados_cualificados_30km`, `ocupados_cualificados_60km`, `pct_ocupados_industria`, `pct_ocupados_servicios`, `parados_30km`, `parados_60km` |
| **De dónde vienen los trabajadores** | `zona_movilidad`, `trabajadores_habituales_zona`, `pct_trabajadores_de_fuera_zona`, `n_zonas_origen_trabajadores` + `movilidad_origenes.parquet` |
| **Viviendas** | `alquiler_mensual_eur`, `anio_alquiler`, `alquiler_nivel`, `viviendas_vacias`, `pct_viviendas_vacias` |

---

## 5. Fuentes de datos

Detalle completo, licencias y limitaciones en `docs/fuentes_datos.md`.

| Fuente | Qué aporta | Nivel |
|---|---|---|
| IGN (Opendatasoft) | Límites municipales 2022, tabla maestra | Municipio |
| INE padrón | Población 2011-2025 | Municipio |
| INE ADRH | Renta, edad media, envejecimiento, hogares | Municipio |
| INE Censo | Nivel de estudios, ocupados por ocupación y sector, viviendas vacías | Municipio |
| INE ESSA | Coste del agua €/m³ 2000-2024 | Comunidad autónoma |
| SEPE | Paro registrado mensual 2023-2026 | Municipio |
| REE REData | Demanda, generación, renovables, CO2, precio spot horario 2015-2025 | CCAA / nacional |
| REE capacidad de acceso | MW disponibles por nudo de la red de transporte (nov. 2026) | Nudo |
| Eurostat | Precio de la electricidad para empresas | País |
| OpenStreetMap | Subestaciones, centrales, autopistas, aeropuertos, puertos, ferrocarril, CPD | Punto |
| PeeringDB | Puntos neutros (IXP) y CPD existentes | Punto |
| TeleGeography | Cables submarinos | Punto |
| WRI Aqueduct 4.0 | Estrés hídrico actual y 2030/2050/2080 | Subcuenca |
| MITECO | Embalses (desde 1988), Red Natura 2000 | Embalse / polígono |
| NASA POWER + Open-Meteo | Clima diario 1990-2025 | Celda de 0,5° |
| Copernicus DEM | Altitud | Municipio |
| EMSC | Terremotos M≥2 desde 2000 | Punto |
| MIVAU SERPAVI | Precio del alquiler 2011-2024 | Municipio |
| MIVAU | Precio del suelo urbano 2004-2026 | Provincia × tramo de tamaño |
| Mº Transformación Digital | Cobertura de fibra, 1 Gbps, 5G 2021-2025 | Municipio |
| Mitma (big data móvil) | Movilidad residencia → trabajo, oct. 2024 | Zona municipio (2.618) |

---

## 6. Convenciones (obligatorias)

1. **`mun_code` siempre como texto de 5 dígitos.** Nunca como número: se pierde el 0
   ("01001" → 1001).
2. **No se modifica `data/raw`.** Bronce es la copia fiel de la fuente; toda corrección va en el
   código de limpieza.
3. **Una fuente = un script de descarga + una función de limpieza.** Las URL y los parámetros van
   en `config/settings.py`, no dentro del código.
4. **Las descargas son reanudables** (si el fichero existe, no se vuelve a bajar) y se registran
   en `data/raw/_manifest.json`.
5. **Plata:** Parquet zstd, tipos explícitos (códigos como texto, `fecha` como fecha,
   `fecha_hora_utc` en UTC, enteros con nulos como `Int64`), columnas en castellano y
   snake_case, y clave primaria sin duplicados. Se escribe siempre con `guardar()` de
   `etl/clean/common.py`, que además documenta las columnas en el catálogo.
6. **Oro:** una fila por municipio, el último dato disponible de cada fuente y, cuando falta el
   dato municipal, el de un nivel superior indicado en una columna `*_nivel`.
7. **Validar después de cada cambio** (`validate_raw`, `validate_silver`, `validate_gold`). Si
   aparece un dato raro, primero se comprueba en la fuente; no se "arregla" a ojo.
8. **Documentar en `docs/`** cualquier regla de limpieza o decisión nueva.
9. Distancias en línea recta (haversine) desde un **punto interior** del municipio, no desde el
   centroide (que puede caer fuera del término municipal).

---

## 7. Decisiones tomadas y por qué

| Decisión | Motivo |
|---|---|
| Clima por celdas de 0,5° (275 celdas), no por municipio | Límite de llamadas de las APIs; ERA5 tiene ~25 km de resolución nativa |
| Temperatura corregida por altitud (−6,5 °C/km) | La celda puede estar a una altitud muy distinta del municipio (Vielha: 1.512 m frente a 974 m) |
| Energía solo por comunidad autónoma | REE no publica consumo municipal; la capacidad local se aproxima con subestaciones y nudos de REE cercanos |
| Nudos de REE ubicados por nombre | REE no da coordenadas. Orden: nombre igual en OSM → nombre parecido en OSM → municipio homónimo. Se ubica el 74 %; la columna `geolocalizacion` dice cómo |
| Aqueduct: `-9999` → nulo | Si no, Murcia o Baleares parecen sin estrés hídrico cuando tienen el máximo |
| SEPE: `<5` → 2 | Secreto estadístico; 2 es el punto medio aproximado de 1-4 |
| Precio spot en UTC | Con hora local se perdía una hora en cada cambio de hora de octubre |
| Embalses: capacidad 0 → nulo; llenado > 110 % → nulo; 100-110 % → 100 | Capacidad 0 es "sin dato"; por encima del 110 % el dato es incoherente |
| Natura 2000 sin contar dos veces los solapes LIC/ZEPA | Los espacios se solapan; se une la superficie por municipio |
| Movilidad: solo filas sin edad ni sexo y viajes habituales (recurrencia ≥ 8 días) en Oro | Las filas con edad y sexo repiten los totales; la mayoría de viajes son ocasionales (1-2 días) |
| Suelo: precio de la provincia y del tramo de tamaño del municipio | La estadística no da precio por municipio |
| Alquiler sin dato → mediana de la provincia (`alquiler_nivel = provincia`) | SERPAVI no publica municipios con pocos contratos |
| Viviendas vacías solo en ~3.100 municipios | El INE agrupa los pequeños en "Resto de provincia"; esas filas se descartan |
| Ocupados: se quita cualquier separador de miles | 2 tablas del INE vienen en formato inglés ("2,216") y se leían como decimales |
| Descargas del INE: se comprueba que la última fila esté completa | El INE no envía el tamaño del fichero; el ADRH llegó truncado sin avisar |

---

## 8. Limitaciones conocidas y pendientes

- **Zonas inundables (SNCZI) sin descargar:** la web de MITECO tiene un control anti-bots
  (ALTCHA). Hay que bajar a mano los ZIP T=100 y T=500 (Península y Baleares + Canarias) desde
  https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/zi-lamina.html a
  `data/raw/snczi/`. Después habrá que escribir su limpieza.
- **5 códigos de municipio posteriores a 2022** (`15026`, `15063`, `36011`, `36012`, `48916`)
  no están en la tabla maestra.
- **26 % de los nudos de REE sin ubicar:** la capacidad cercana real puede ser algo mayor.
- **Sin ocupados del sector TIC por municipio:** el INE solo da 4 grandes sectores.
- **El suelo y la electricidad no varían por municipio** (provincia × tramo y precio nacional).
- **La movilidad son estimaciones** a partir de telefonía móvil, agrupadas por zonas.
- **Viviendas vacías solo en el 39 % de los municipios:** no usarlo como filtro obligatorio.
- **Capacidad de acceso de REE:** solo una publicación (nov. 2026). Si se relanza
  `python -m etl.download_all ree_capacidad` cada mes, se forma un histórico.

---

## 9. Próximos pasos (plan acordado)

1. **Motor de recomendación:** filtros → municipios que cumplen todo; si no hay ninguno, ranking
   por nº de filtros cumplidos y distancia normalizada a los no cumplidos.
2. **Modelo de costes (fórmulas, no ML):** a partir de los MW pedidos:
   - inversión = MW × coste/MW + suelo;
   - gasto mensual = consumo × PUE (según clima) × precio eléctrico + agua + personal;
   - años de retorno = el filtro de "riesgo".
   Los supuestos (coste/MW, ingresos/MW, plantilla) se documentan.
3. **Modelos de IA:**
   - **Puntuación de viabilidad:** Random Forest con aprendizaje PU (solo positivos y sin
     etiquetar), usando los ~100 CPD existentes como positivos. Se evalúa con ROC-AUC y
     precisión en los primeros puestos, validando por provincias. Se explica con importancia de
     variables / SHAP.
   - **Precio de la electricidad:** previsión a 1-3 años con SARIMA/Prophet frente a Gradient
     Boosting con lags (MAPE).
   - **Demanda eléctrica por comunidad a 10 años:** Holt-Winters/SARIMA (lo pide el enunciado).
   - **Alquiler (y suelo) de los municipios sin dato:** Random Forest de regresión (MAE, R²).
   - Opcionales: tendencia de temperatura a 2035; perfiles de municipio con K-means.
4. **Web / dashboard en Streamlit + DuckDB** leyendo solo `data/gold`: filtros, mapa, ficha
   del municipio, simulador.
5. **Entregables:** informes, manuales, vídeo.

---

## 10. Glosario

- **CPD:** centro de procesamiento de datos (data center).
- **PUE:** energía total del CPD / energía de TI. Con clima frío es menor, y el CPD es más barato.
- **WUE:** litros de agua por kWh de TI.
- **Nudo de REE / capacidad de acceso:** punto de la red de transporte eléctrico y MW que admite
  para nuevos consumos. Un CPD es demanda "no CEP".
- **Bronce / Plata / Oro:** capas del data lake (bruto / limpio por fuente / final para uso).
- **ADRH:** Atlas de Distribución de Renta de los Hogares (INE).
- **SERPAVI:** Sistema Estatal de Referencia del Precio del Alquiler de Vivienda (MIVAU).
- **Zona municipio del Mitma:** unidad del estudio de movilidad; agrupa los municipios pequeños
  (sufijo `_AM`).
- **Recurrencia:** días del periodo de estudio en que una persona repite el viaje.
- **Aprendizaje PU:** clasificación con ejemplos positivos y no etiquetados (no hay negativos
  seguros).

---

## 11. Cómo debe trabajar una IA en este proyecto

- Lee primero este archivo y el `docs/` correspondiente al tema.
- Para análisis, modelos y la web, **usa `data/gold`**. Plata solo si necesitas series
  temporales o detalle que Oro no tiene (p. ej. `03_energia/precio_spot_mensual`,
  `03_energia/demanda_electrica_ccaa_mensual`).
- Escribe código en castellano (nombres y comentarios), siguiendo la estructura de `etl/`.
- No cambies las convenciones de la sección 6 sin avisar. Si propones algo distinto, explica por
  qué.
- Ante un valor sospechoso, compruébalo en la fuente antes de corregirlo, y documenta la regla.
- Indica siempre qué has comprobado (por ejemplo, que ha pasado el validador) y qué no.
