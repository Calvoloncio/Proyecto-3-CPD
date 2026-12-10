# Proyecto 3 - CPD · Atlas CPD

Plataforma Big Data que estima la **viabilidad de instalar un centro de datos (CPD)** en
cualquiera de los 8.131 municipios de España. El usuario elige el tipo de CPD y sus
requisitos (presupuesto, retorno, red eléctrica, agua, fibra…) y la web le recomienda los
mejores municipios, con su puntuación, costes, previsiones y el porqué.

Proyecto 3 del Máster en IA y Big Data (Stucom) · Grupo 2: Marvin Esteban, Lukas Meiselbach y Javier Givica.

---

## Qué incluye

| Parte | Dónde | Qué hace |
|---|---|---|
| **ETL** | `etl/` | Descarga las fuentes (Bronce), las limpia (Plata) y construye las tablas finales (Oro), con validaciones en cada capa. |
| **Motor de viabilidad** | `proyecto_3_cpd/core/` | Puntuación por percentiles en 8 dimensiones con pesos según el tipo de CPD, modelo de costes (PUE, CAPEX, OPEX, VAN, TIR, retorno) y recomendador con filtros. |
| **Modelos** | `proyecto_3_cpd/modelos/`, `docs/` | A1: demanda eléctrica por comunidad hasta 2035. A3: escenarios de precio de la luz hasta 2045. A4: precio industrial real por banda de consumo. B1: sequía y embalses por cuenca. B3: PUE futuro por municipio. C1: alquiler de los municipios sin dato. D6: VAN por Montecarlo. E1: parecido con los sitios que ya tienen CPD. Formato de entrega común en [`docs/modelos_contrato.md`](docs/modelos_contrato.md). |
| **API** | `proyecto_3_cpd/api/` | FastAPI: evaluación, ficha de un municipio, comparador, mapa, capas, movilidad, series y catálogo de datos. |
| **Web** | `frontend/` | React + MapLibre + deck.gl: explorador con mapa, simulador, previsiones, fórmulas y página de datos y modelos. |

### Páginas de la web

- **Explorador**: mapa de España coloreado por puntuación, selector de tipo de CPD,
  parámetros, filtros, escenario futuro, ranking y ficha de cada municipio
  (radar, economía e impacto). Capas opcionales: nudos de REE, CPD existentes, IXP, cables
  submarinos, subestaciones, renovables, terremotos y aeropuertos.
- **Simulador**: flujo de caja, sensibilidad del VAN (tornado) y comparación de los 5 tipos.
- **Previsiones**: demanda eléctrica por comunidad y precio de la electricidad.
- **Fórmulas**: las ecuaciones del modelo (PUE, puntuación, VAN/TIR…) con gráficos interactivos.
- **Datos y modelos**: arquitectura, modelos usados y pendientes, variables y catálogo de Plata.

---

## Arquitectura de datos (data lake)

```
BRONCE  data/raw/      datos tal cual llegan de cada fuente (no se modifican)
PLATA   data/silver/   45 tablas parquet limpias y normalizadas
ORO     data/gold/     tablas listas para la web (municipios.parquet: 8.131 × 90)
```

La carpeta `data/` **no está en Git** (pesa demasiado). Para trabajar sin descargar todo,
copia `data/silver` y `data/gold` del ZIP compartido en el Drive del grupo dentro de
`data/`. También se puede apuntar a otra carpeta con la variable `CPD_DATA_DIR`.

El detalle de capas, fuentes y columnas está en [`docs/`](docs/):
[fuentes](docs/fuentes_datos.md), [auditoría Bronce](docs/auditoria_bronce.md),
[Plata](docs/capa_plata.md) y [Oro](docs/capa_oro.md).

---

## Descargar el proyecto

```bash
git clone https://github.com/Calvoloncio/Proyecto-3-CPD.git
cd Proyecto-3-CPD
```

## Preparar el entorno

Requisitos: [uv](https://docs.astral.sh/uv/) (Python 3.12) y Node.js 20.19+ o 22.12+.

```bash
uv sync
cd frontend && npm install && cd ..
```

Instalar Pre-commit (Windows / PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pre_commit install
```

## Regenerar los datos (ETL)

Solo hace falta si no tienes `data/` o quieres actualizarlo. Desde la raíz:

```bash
uv run python -m etl.download_all      # Bronce (horas, sobre todo por el clima)
uv run python -m etl.validate_raw
uv run python -m etl.clean_all         # Plata (~3 min)
uv run python -m etl.validate_silver
uv run python -m etl.build_gold        # Oro (~10 s)
uv run python -m etl.validate_gold
```

## Entrenar los modelos

Los resultados de los modelos van a `data/gold/modelos/<id>/` (`predicciones.parquet`, `backtest.parquet` y `metricas.json`). Como `data/` no se sube a git, cada uno los regenera en su equipo:

```bash
uv run python -m proyecto_3_cpd.modelos.entrenar         # todos (~2 min)
uv run python -m proyecto_3_cpd.modelos.entrenar A1      # solo uno
```

Si no están entrenados, la web sigue funcionando: la demanda se calcula al vuelo con un ETS y la tarjeta de escenarios de precio no aparece. B1, B3 y E1 se entrenan con su propio comando y tienen su documentación en `docs/` (por ejemplo, `python -m proyecto_3_cpd.modelos.b1_sequia`).

| Modelo | Qué predice | Validación |
|---|---|---|
| **A1** | Demanda eléctrica mensual por comunidad hasta 2035: ingenuo, ETS, SARIMA, SARIMAX con grados-día y GBM | Origen móvil: se elige con 2022-2024 y se evalúa en 2025 |
| **A3** | Precio spot medio anual hasta 2045 en tres escenarios (P10/P50/P90), con 10.000 trayectorias simuladas | Origen móvil 2019-2025 a 1 y 2 años, y cobertura del intervalo |
| **A4** | Precio industrial sin IVA por banda de consumo, a partir del spot de A3 | 60/20/20 temporal por semestres |
| **B1** | Reservas de embalses por cuenca, SPI-12 y estrés hídrico de Aqueduct | 60/20/20 temporal |
| **B3** | Temperatura 2026-2040 y PUE de cada municipio | 60/20/20 temporal (1990-2025) |
| **C1** | Alquiler €/m² de los municipios sin dato del Mitma | 60/20/20 por provincias |
| **D6** | VAN P10/P50/P90 y probabilidad de VAN positivo (10.000 simulaciones), con el spot de A3, el factor industrial de A4, el PUE de B3 y el alquiler de C1 | Simulación de riesgo, sin test |
| **E1** | Probabilidad de parecerse a los municipios que ya tienen CPD (PU learning) | 60/20/20 por provincias |

## Modelos dentro del motor

Desde `core/modelos_grupo.py` el motor usa las entregas de `data/gold/modelos/` (interruptor
«Usar los modelos del grupo» en la web, `usar_modelos` en la API; activo por defecto):

| Modelo | Qué cambia en el motor |
|---|---|
| **B3** | PUE con el clima de la vida útil (aire o evaporativa) + extra del tier |
| **A3 × A4** | Precio de la luz: precio industrial medio 2026-2045 de la banda de consumo |
| **C1** | Alquiler de los municipios sin dato del Mitma (antes, mediana de la provincia) |
| **B1** | Riesgo de sequía con reservas de la cuenca, SPI-12 y Aqueduct |
| **A3, B3** | Botones de escenario del simulador: precio bajo/medio/alto y clima 2026-2040/2050 |
| **D6, E1, A1** | Pestaña «Modelos» de la ficha: rango del VAN, parecido con los sitios con CPD y demanda de la comunidad |

La pestaña «Modelos» de cada ficha compara el motor base con el motor con modelos. Si falta una
entrega, el motor usa su valor base.

## Arrancar la web

### En desarrollo (dos terminales)

```bash
# 1) API en http://127.0.0.1:8000  (documentación en /docs)
uv run uvicorn proyecto_3_cpd.api.main:app --reload --reload-dir proyecto_3_cpd

# 2) Web en http://localhost:5173  (redirige /api al backend)
cd frontend
npm run dev
```

### Como en producción (un solo servidor)

```bash
cd frontend && npm run build && cd ..
uv run uvicorn proyecto_3_cpd.api.main:app
```

FastAPI sirve la web compilada (`frontend/dist`) en http://127.0.0.1:8000.

La primera vez que se abre el mapa, la API genera y guarda en `data/gold/_cache/` los
polígonos simplificados de municipios y provincias (tarda un minuto); después es inmediato.

---

## API

| Método | Ruta | Para qué |
|---|---|---|
| GET | `/api/salud` | Comprobar que la API está viva |
| GET | `/api/tipos-cpd` | Los 5 tipos de CPD y sus parámetros por defecto |
| GET | `/api/territorios` | Comunidades y provincias para los filtros |
| GET | `/api/variables` | Variables que usa la puntuación |
| POST | `/api/evaluar` | Puntúa todos los municipios con un perfil y filtros; devuelve ranking y mapa |
| POST | `/api/ficha` | Ficha completa de un municipio (rasgos, costes, flujos) |
| POST | `/api/comparar` | Fichas de hasta 4 municipios a la vez, para compararlos |
| GET | `/api/buscar?q=` | Buscador de municipios (sin acentos) |
| GET | `/api/geo/provincias` | Polígonos de las 52 provincias |
| GET | `/api/geo/municipios/{prov}` | Polígonos de los municipios de una provincia |
| GET | `/api/geo/municipios` | Polígonos de todos los municipios |
| GET | `/api/ciudades` | Ciudades para rotular el mapa |
| GET | `/api/capas`, `/api/capas/{nombre}` | Capas de puntos (REE, CPD, IXP…) |
| GET | `/api/movilidad/{mun_code}` | De dónde vienen los trabajadores de un municipio |
| GET | `/api/series/demanda`, `/api/series/precio` | Históricos de demanda y precio |
| GET | `/api/previsiones/demanda`, `/api/previsiones/precio` | Previsiones con su backtest |
| GET | `/api/modelos` | Métricas guardadas de los modelos entrenados (A1, A3) |
| GET | `/api/previsiones/precio-escenarios` | Escenarios de precio a 20 años (A3; 404 si no está entrenado) |
| GET | `/api/geo/sin-municipio` | Terrenos compartidos que no son de ningún municipio |
| GET | `/api/datos/catalogo` | Catálogo de tablas de Plata |

Documentación interactiva en http://127.0.0.1:8000/docs.

### Rendimiento del mapa

Para que el mapa vaya fluido no se pintan los 8.131 municipios a la vez:

- De lejos se ven las **52 provincias**, coloreadas por la mejor nota de sus municipios.
- A partir del zoom 7 se descargan solo los **municipios de las provincias en pantalla**
  (las más cercanas al centro, hasta 8 provincias o 1.500 polígonos), y se guardan en memoria.
- Las animaciones (pulso del top 10, onda del seleccionado) duran unos segundos tras un
  cambio y luego se paran; los rótulos de ciudades se reparten para no solaparse.

---

## Comprobaciones

```bash
make test        # uv lock --check, ruff, formato, mypy estricto y pytest
cd frontend && npm run build   # tipos de TypeScript y build de la web
```

## Estructura

```
config/              rutas y ajustes del ETL
docs/                documentación de las capas y fuentes de datos
etl/                 download/ (Bronce), clean/ (Plata), build_gold.py (Oro), validaciones
proyecto_3_cpd/
  core/              datos, puntuación, costes, tipos de CPD y recomendador
  modelos/           modelos del plan (A1, A3...), series y entrenar.py
  api/               FastAPI: endpoints, esquemas y capas del mapa
frontend/src/
  paginas/           Explorador, Simulador, Previsiones, Fórmulas, Datos y modelos
  componentes/       Mapa, controles, resultados y colores
tests/               tests del motor y de la API
```

## Pendiente

Lo que falta para cumplir el enunciado (entregables: memoria, prototipo, vídeo y manuales).

**Modelos** (los 8 principales están entregados: A1, A3, A4, B1, B3, C1, D6 y E1)
- Contrastar con el grupo los cambios que trae la integración (por ejemplo, la luz de A3 × A4
  sale más barata que el último dato de Eurostat y B1 baja el riesgo de sequía del norte).
- C1 solo se entrena desde su notebook: pasarlo a `proyecto_3_cpd/modelos/` para que
  `python -m proyecto_3_cpd.modelos.entrenar` lo incluya (ya entrena A1, A3, A4, B1, B3, E1 y D6).
- Revisión detallada de B1, B3, C1, D6 y E1 en la página «Modelos y datos» (hoy tienen su
  tarjeta con métricas; A1, A3 y A4 tienen además la revisión completa).

**Datos**
- Data warehouse en DuckDB con esquema en estrella (hechos por municipio y por fecha;
  dimensiones municipio, tiempo, tipo de CPD y fuente).
- Notebook de EDA general de la tabla Oro: descriptiva, ausentes, atípicos y correlaciones.
- Zonas inundables SNCZI (descarga manual).

**Entrega**
- Memoria completa (secciones 3 a 10) a partir de `docs/` y de este README.
- Manual de usuario con capturas y casos de prueba.
- Vídeo del sistema con varios casos de prueba.
- Docker para levantar la API y la web con un comando.

---

## Trabajar con Git y subir cambios

Actualizar el proyecto:

```bash
git pull origin main
```

Crear una rama:

```bash
git checkout -b feature/nombre
```

Guardar y subir cambios:

```bash
git add .
git commit -m "Descripción de los cambios"
git push -u origin feature/nombre
```

Después, crear un Pull Request en GitHub para incorporar los cambios a `main`.
