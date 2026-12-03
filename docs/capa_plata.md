# Capa Plata (`data/silver`) — 2026-11-27

```bash
python -m etl.clean_all          # Bronce -> Plata (~3 min)
python -m etl.validate_silver    # 110 comprobaciones
python -m etl.clean_all --csv    # opcional: copia en CSV en data/clean para Excel
```

## Qué es

Una tabla Parquet (zstd) por fuente, limpia y tipada, en `data/silver/<carpeta>/<tabla>.parquet`.
Todavía **no** se cruzan las fuentes entre sí. Eso es la capa Oro: una fila por municipio
para la web y el modelo (`python -m etl.clean_all features`).

| Carpeta | Tablas |
|---|---|
| 00_maestro | `municipios` (8.131, clave `mun_code`), `municipios_geo` (GeoParquet para mapas) |
| 01_demografia | `poblacion_padron`, `indicadores_demograficos`, `nivel_estudios` |
| 02_socioeconomico | `renta_hogares`, `paro_registrado_mensual` |
| 03_energia | demanda, generación, renovables, CO2, precio spot horario y mensual, Eurostat, capacidad de acceso por nudo, subestaciones, centrales |
| 04_agua | `estres_hidrico_municipio`, `embalses_reservas_semanales`, `embalses_osm` |
| 05_clima | NASA POWER diario 1990-2025, Open-Meteo 2024, resumen anual por celda, climatología por municipio corregida por altitud |
| 06-09 | CPDs existentes, IXP, cables submarinos, autopistas, aeropuertos, puertos, ferrocarril, terremotos, Natura 2000 |

El catálogo y el diccionario de columnas están en `data/silver/LEEME.md` y `diccionario_datos.parquet`.

## Convenciones

- `mun_code` y demás códigos son texto (se conserva el 0 inicial).
- `fecha` es de tipo fecha; `fecha_hora_utc` es timestamp en UTC; los enteros con huecos son `Int64`.
- Cada tabla tiene una clave primaria sin nulos ni duplicados (comprobado en `validate_silver`).

## Reglas de limpieza aplicadas

| Fuente | Regla |
|---|---|
| Municipios | Fuera los códigos 53/54 (no son municipios); se fusionan los 6 polígonos partidos; superficie en ETRS89-LAEA; punto interior en vez de centroide |
| INE (CSV masivos) | UTF-8 con BOM; números en formato español ("2.503", "40,8"); solo filas de municipio (sin distritos ni secciones) |
| SEPE | Los valores `<5` (secreto estadístico) se imputan como 2 |
| Aqueduct | `-9999` pasa a nulo |
| NASA POWER | `-999` pasa a nulo; la temperatura se corrige por altitud (−6,5 °C/km) |
| Precio spot | Se guarda en UTC. **Corregido:** antes se perdía una hora en cada cambio de hora de octubre (14 horas en total) |
| Embalses | **Corregido:** capacidad 0 = sin dato (antes salía un llenado infinito en 18.960 filas). Llenados del 100-110 % se recortan a 100 y los de más del 110 % pasan a nulo |
| Natura 2000 | Superficie protegida sin contar dos veces los solapes LIC/ZEPA. **Optimizado:** de más de 20 min a 1 min, con resultado idéntico |

## Ampliación del 2026-12-01

| Tabla nueva | Contenido | Cobertura |
|---|---|---|
| `02_socioeconomico/ocupados_municipio` | Ocupados residentes por ocupación (3 grandes grupos) y por sector (agricultura, industria, construcción, servicios), 2021-2024; `pct_ocupados_cualificados` = directivos, profesionales y técnicos | 93 % de los municipios |
| `02_socioeconomico/viviendas_municipio` | Viviendas totales, vacías y de uso esporádico (Censo 2021, por consumo eléctrico); `pct_viviendas_vacias` | 3.139 municipios (el INE agrupa el resto en "Resto de provincia", que se descarta) |
| `04_agua/coste_agua_ccaa` | Coste unitario del agua (€/m³) por CCAA, 2000-2024, total y desglose suministro/saneamiento | 19 CCAA (Ceuta y Melilla comparten valor) |

El ADRH demográfico se volvió a descargar completo: ahora cubre el 100 % de los municipios.
Correcciones: 2 tablas de ocupados del INE vienen con la columna `Period` y números en formato
inglés ("2,216"), que se leían como decimales.

Limitación: el INE no publica los ocupados del sector TIC (CNAE J) por municipio, solo los
4 grandes sectores.

### Fuentes complementarias (`python -m etl.download_all complementarias`)

| Tabla | Contenido | Cobertura / notas |
|---|---|---|
| `02_socioeconomico/alquiler_municipio` | SERPAVI: alquiler mensual en €/m² y €/mes (mediana, p25, p75), superficie y nº de viviendas alquiladas, colectiva y unifamiliar, 2011-2024 | 90 % de los municipios con algún dato (incluye País Vasco y Navarra). Muchos huecos en municipios pequeños |
| `02_socioeconomico/suelo_precio` | €/m² de suelo urbano por provincia (o CCAA) y tramo de tamaño de municipio, trimestral 2004-2026 | No es por municipio: a cada municipio se le asigna el valor de su provincia y su tramo de población |
| `06_telecomunicaciones/banda_ancha_municipio` | % de viviendas con FTTH, HFC, 30 Mbps / 100 Mbps / 1 Gbps, 4G, 5G y 5G en 3,5 GHz, 2021-2025 | 100 % de los municipios |
| `02_socioeconomico/movilidad_zonas` | Municipio INE → zona municipio del Mitma | 8.131 municipios en 2.618 zonas (los pequeños se agrupan, sufijo `_AM`) |
| `02_socioeconomico/movilidad_obligada` | Personas que se desplazan de su zona de residencia a otra para trabajar o estudiar, octubre de 2024, por recurrencia | Para "de dónde vienen los trabajadores" conviene filtrar `recurrencia` ≥ 8 días: la mayoría de los viajes son ocasionales (1-2 días). Las cifras son estimaciones expandidas desde telefonía móvil |

Correcciones: el boletín de suelo usa nombres distintos para las regiones según la tabla
("Comunidad/Comunitat Valenciana", "Ceuta y Melilla" juntas); se resuelven contra el maestro y
el proceso falla si aparece un nombre sin código. Las filas de movilidad con edad y sexo son el
desglose de los totales y se excluyen para no contar dos veces. Las 49 zonas extranjeras del Mitma
se descartan.

**Zonas inundables (SNCZI): pendiente de descarga manual.** La página de descarga de MITECO
usa un control anti-bots (ALTCHA) y no se automatiza.

## Pendiente para la capa Oro

| Tema | Detalle |
|---|---|
| 5 municipios nuevos | `15026`, `15063`, `36011`, `36012` y `48916` aparecen en el padrón y el SEPE pero no en el mapa de 2022 (fusiones o segregaciones posteriores). Hay que asignarlos a su código actual |
| Nudos de REE sin coordenadas | Solo el 49 % de los nudos se casa por nombre con una subestación de OSM. Importa para el filtro de tamaño del CPD |
| Embalses sin coordenadas | Solo el 41 % de los embalses se casa por nombre con OSM |
| Avisos menores | Columnas OSM con muchos nulos (nombre, operador, potencia); `descenso_freatico_score` de Aqueduct vacío en el 97 % (no sirve como variable) |
