# Informe de origen de datos (borrador)

Unidad de análisis: **municipio**, identificado por el **código INE de 5 dígitos** (`mun_code`).
Todas las fuentes se unen a la tabla maestra de municipios por ese código, o por
proximidad geográfica (centroide del municipio → elemento más cercano) cuando la fuente
tiene coordenadas en vez de códigos.

## Fuentes descargadas automáticamente (`python -m etl.download_all`)

| Fuente | Qué aporta | Dimensión | Granularidad | Formato | Clave de unión | Licencia |
|---|---|---|---|---|---|---|
| Opendatasoft `georef-spain-municipio` (límites IGN, 2022) | Código INE, nombre, provincia, CCAA, centroide, polígono | Tabla maestra | Municipio | GeoJSON | `mun_code` | Licencia abierta (fuente IGN) |
| INE, padrón continuo (API Tempus, tablas 2854-2909) | Población total y por sexo, últimos 15 años | Socioeconómico | Municipio | JSON | `MetaData.Codigo` = `mun_code` | Uso libre citando al INE |
| REE REData | Demanda mensual, % renovable anual, precio spot horario | Energía / costes | CCAA (precio: nacional) | JSON | CCAA del municipio | Uso libre citando a REE |
| Open-Meteo (reanálisis ERA5) | Temperatura media/máx/mín, humedad, viento, precipitación diarias | Clima | Celda de 0,5° | JSON | `celdas.json` (municipio → celda) | CC BY 4.0 |
| PeeringDB | Puntos neutros (IXP) y CPDs existentes con coordenadas | Conectividad / etiquetas ML | Punto | JSON | Distancia al centroide | Uso libre (AUP de PeeringDB) |
| OpenStreetMap (Overpass) | Subestaciones ≥45 kV, centrales, salidas de autopista, aeropuertos, puertos, CPDs | Energía, logística | Punto | JSON | Distancia al centroide | ODbL |
| WRI Aqueduct 4.0 | Estrés hídrico actual y proyectado (2030-2080) | Agua | Subcuenca | ZIP (GDB/CSV) | Subcuenca que contiene el centroide | CC BY 4.0 |
| REE, capacidad de acceso de demanda (Circular CNMC 1/2024) | MW de consumo conectables por nudo de la red de transporte y de la distribución que cuelga de él | Energía | Nudo (~950) | CSV / XLSX mensual | Nombre de nudo ↔ subestación OSM | Uso libre citando a REE |
| Open-Meteo Elevation (Copernicus DEM 90 m) | Altitud del centroide de cada municipio | Clima (corrección) | Municipio | JSON | `mun_code` | CC BY 4.0 |
| EMSC (FDSN, integra IGN) | Terremotos M≥2 desde 2000 | Riesgos | Punto | JSON | Radio alrededor del centroide | Uso libre citando a EMSC |
| TeleGeography Submarine Cable Map | Cables submarinos y puntos de amarre | Conectividad | Punto / línea | GeoJSON | Distancia al centroide | CC BY-SA 4.0 |
| SEPE, paro registrado | Paro mensual por sexo, edad y sector | Socioeconómico | Municipio | CSV anual | Código de municipio | Uso libre citando al SEPE |
| Eurostat `nrg_pc_205` / `_c` | Precio de la electricidad no doméstica (y desglose) frente a PT, FR, DE, IE, NL, IT, UE | Costes | País, semestral | JSON-stat | — (modelo de costes) | CC BY 4.0 |
| MITECO, Red Natura 2000 | Polígonos LIC/ZEC y ZEPA | Ambiental | Polígono | GML (ZIP) | Intersección con el polígono municipal | Uso libre citando a MITECO |
| INE, Atlas de Distribución de Renta (ADRH) | Renta media/mediana (proxy de PIB municipal), edad media, % ≥65 años (envejecimiento) | Socioeconómico / demográfico | Municipio y sección censal | CSV masivo | Código INE en `Municipios` | Uso libre citando al INE |
| INE, Censo 2021 (serie anual) | Población 15+ por nivel de estudios | Demográfico (nivel educativo) | Municipio (≥50 hab.) | CSV masivo | Código INE | Uso libre citando al INE |
| MITECO, Boletín Hidrológico (BD-Embalses) | Reservas semanales por embalse desde 1988 | Agua (embalses, sequías) | Embalse | Access .mdb (ZIP) | Nombre ↔ capa OSM `embalses` | Uso libre citando a MITECO |
| NASA POWER (MERRA-2) | Clima diario 1990-2025: T media/máx/mín, humedad, viento, precipitación | Clima (extremos, sequías, series) | Celda 0,5° | JSON | `celdas.json` | Uso libre citando a NASA POWER |
| REE REData (ampliado) | Generación mensual por tecnología por CCAA; emisiones y factor de CO2 nacional | Energía / ambiental | CCAA / nacional | JSON | CCAA del municipio | Uso libre citando a REE |
| OSM (capas nuevas) | Embalses con nombre, playas de vías de ferrocarril | Agua, logística | Punto | JSON | Distancia al centroide | ODbL |

### Cobertura de las variables del enunciado

| Dimensión | Variable del enunciado | Fuente en el proyecto |
|---|---|---|
| Demográfico | Población, densidad, evolución | INE padrón + superficie de los polígonos municipales |
| | Tasa de envejecimiento | INE ADRH (indicadores demográficos) |
| | Tasa de desempleo | SEPE paro ÷ población 16-64 (padrón / ADRH) |
| | Nivel educativo | INE Censo 2021 |
| Energía | Producción eléctrica, % renovables | REE generación por CCAA |
| | Capacidad de la red / de transporte | REE capacidad de acceso por nudo |
| | Subestaciones cercanas | OSM subestaciones |
| | Consumo eléctrico municipal | **No hay fuente nacional abierta** (solo algunas CCAA, p. ej. ICAEN en Cataluña). Se aproxima con demanda CCAA × peso poblacional/industrial |
| Agua | Estrés hídrico, disponibilidad | WRI Aqueduct |
| | Embalses cercanos, sequías históricas | BD-Embalses + OSM; precipitación NASA POWER (SPI) |
| | Consumo hídrico municipal | Solo por CCAA (INE, Encuesta de suministro y saneamiento del agua): manual |
| | Calidad del agua | Manual (SINAC / NAYADE, Ministerio de Sanidad) |
| Clima | Temp. media, máxima histórica, humedad, días de calor extremo, viento | Open-Meteo 2024 + NASA POWER 1990-2025 |
| Telecomunicaciones | Puntos neutros, distancia a nodos principales | PeeringDB, cables submarinos |
| | Cobertura de fibra y 5G | Manual (digital.gob.es) |
| Logística | Autopistas, puertos, aeropuertos, ferrocarril | OSM |
| Suelo | Riesgo de inundación | SNCZI (manual, CAPTCHA) |
| | Riesgo sísmico | EMSC (automático) + peligrosidad IGN (manual) |
| | Precio del suelo industrial, parcelas, calificación urbanística | Manual (MIVAU / Catastro / SIOSE) |
| Socioeconómico | PIB municipal, atracción empresarial | Proxy: renta ADRH; ocupados por sector (Censo) |
| Ambiental | Huella de carbono, emisiones indirectas | Factor de emisión REE × consumo del CPD (parámetro del simulador) |
| | Restricciones ambientales | Red Natura 2000 |

## Decisiones y limitaciones

- **Clima por celdas**: ERA5 tiene ~25 km de resolución nativa y el plan gratuito de Open-Meteo
  permite 10.000 llamadas/día (1 año de 1 punto ≈ 26 llamadas). Pedir 8.100 municipios sería
  inviable y redundante, así que se usan 275 celdas de 0,5°. Limitación: en montaña (p. ej. Vall
  d'Aran) la altitud del centro de la celda puede diferir de la del núcleo urbano. Ejemplo real:
  la celda de Vielha tiene 1.512 m en el modelo (el pueblo, 974 m) y da Tmedia 7,4 °C en 2024;
  corrigiendo con el gradiente térmico (−6,5 °C/km × 0,54 km ≈ +3,5 °C) sale ~10,9 °C, cerca de los
  9,9 °C que da Open-Meteo pidiendo el punto exacto. **En la limpieza hay que aplicar esta corrección**
  con la altitud de cada municipio.
- **Energía a nivel de CCAA**: REE no publica demanda ni generación por municipio. La capacidad
  local se aproxima con la **distancia y tensión de la subestación más cercana** (OSM).
- **OSM es colaborativo**: algunas subestaciones no tienen tensión ni operador, y la capa
  incluye las que están cerca de la frontera dentro del área de España.
- **Aqueduct usa -9999 como "sin dato"** (13 de 298 unidades en España). Hay que convertirlo a
  nulo antes de agregar; si no, Murcia o Baleares parecen no tener estrés hídrico cuando en realidad
  tienen el máximo (5). La unidad es subcuenca × CCAA; para asignarla a municipios hacen falta los
  polígonos de la GDB del ZIP (geopandas).
- **Códigos 53xxx / 54xxx** de la capa de municipios no son municipios (territorios compartidos y
  plazas de soberanía): se excluyen. Hay 6 municipios con el polígono partido en dos: se fusionan.
- **Municipios**: la capa es de 2022; las fusiones posteriores pueden hacer que algún código no
  case con el padrón más reciente (lo detecta `etl/validate_raw.py`).

- **Capacidad de acceso de REE**: los nudos vienen por nombre y tensión (p. ej. "MORATA 400"),
  sin coordenadas. Se geolocalizan cruzándolos con las subestaciones de OSM por nombre normalizado
  y tensión; los que no casen se revisan a mano. El CSV tiene la cabecera en **dos filas** y
  separador `;`. La CNMC exige marcar los nudos "sin valor consensuado" aparte de los de capacidad
  nula: no confundirlos. Relanzar la descarga cada mes acumula un histórico (el nombre lleva la fecha).
- **Sismicidad**: es sismicidad observada (EMSC), no la peligrosidad normativa. Los recuadros
  incluyen parte de Portugal, Francia y el norte de África; se filtra por distancia al municipio.
- **Altitud**: es la del centroide del término municipal, que en municipios grandes de montaña
  puede no ser la del núcleo urbano.

## Fuentes añadidas el 2026-12-01

| Fuente | Qué aporta | Granularidad | Descarga |
|---|---|---|---|
| INE, Censo anual (tablas 70016-70171) | Ocupados por ocupación y gran sector | Municipio | `ine_extra` |
| INE, Censo 2021 (tabla 59531) | Viviendas totales y vacías | Municipio (~3.100) | `ine_extra` |
| INE, suministro y saneamiento del agua (tabla 53456) | Coste unitario del agua €/m³ | CCAA | `ine_extra` |
| MIVAU, SERPAVI | Precio del alquiler de vivienda | Municipio | `complementarias` |
| MIVAU, precios de suelo urbano | €/m² de suelo urbano | Provincia × tramo de municipio | `complementarias` |
| Mº Transformación Digital, cobertura de banda ancha | % de cobertura de fibra, 5G, 1 Gbps... | Municipio | `complementarias` |
| Mitma, estudio de movilidad con big data | Movilidad obligada residencia → trabajo/estudio | Zona municipio (2.618) | `complementarias` |

## Fuentes pendientes (necesitan clave o proceso manual)

| Fuente | Para qué | Cómo conseguirla |
|---|---|---|
| AEMET OpenData | Clima de estaciones reales (contraste con ERA5) | API key gratuita en https://opendata.aemet.es → `.env` |
| ESIOS (REE) | Precios y demanda con más detalle | Token gratuito pidiéndolo a consultasios@ree.es → `.env` |
| Capacidad de acceso de las **distribuidoras** (i-DE, e-distribución, UFD, Viesgo) | MW en nudos de media/alta tensión de distribución | Visores web de cada distribuidora; sin descarga masiva estable. La de REE ya está automatizada |
| Zonas inundables SNCZI (T=100 y T=500 años) | Riesgo de inundación | https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/zi-lamina.html → `laminasPB-q100.zip`, `laminasPB-q500.zip` (y Canarias). **Tiene CAPTCHA: descarga manual** a `data/raw/snczi/` |
| Cobertura de banda ancha por municipio | % fibra, 5G | Cuadros de mando de digital.gob.es (informes de cobertura). Sin enlace directo: exportar a mano a `data/raw/banda_ancha/` |
| Tipos de IBI / IAE por municipio | Costes fiscales | Buscador de la sede del Catastro (tipos impositivos municipales); sin descarga masiva |
| Peligrosidad sísmica normativa (IGN 2015 / NCSE-02) | Riesgo sísmico oficial | Mapa de peligrosidad del IGN (https://www.ign.es) / anejo de la NCSE-02 con la aceleración básica por municipio |
| Suelo industrial (SIOSE / Corine Land Cover) | Disponibilidad de suelo | Centro de Descargas del CNIG / Copernicus Land (requieren registro) |
| Copernicus ERA5 directo | Clima horario para calcular horas de free-cooling | Cuenta gratuita en el Climate Data Store |
