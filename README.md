# Proyecto 3 - CPD · Atlas CPD

Plataforma Big Data que estima la **viabilidad de instalar un centro de datos (CPD)** en
cualquiera de los 8.131 municipios de España. El usuario elige el tipo de CPD y sus
requisitos (presupuesto, retorno, red eléctrica, agua, fibra…) y la web le recomienda los
mejores municipios, con su puntuación, costes, previsiones y el porqué.

Proyecto 3 del Máster en IA y Big Data (Stucom) · Grupo 2: Marvin Esteban y Lukas Meiselbach.

---

## Qué incluye

| Parte | Dónde | Qué hace |
|---|---|---|
| **ETL** | `etl/` | Descarga las fuentes (Bronce), las limpia (Plata) y construye las tablas finales (Oro), con validaciones en cada capa. |
| **Motor de viabilidad** | `proyecto_3_cpd/core/` | Puntuación por percentiles en 8 dimensiones con pesos según el tipo de CPD, modelo de costes (PUE, CAPEX, OPEX, VAN, TIR, retorno) y recomendador con filtros. |
| **Series temporales** | `proyecto_3_cpd/modelos/` | Previsión de demanda eléctrica (ETS) a 10 años y de precio de la electricidad (SARIMA), con backtest frente a un modelo ingenuo. |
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
  modelos/           series temporales (demanda y precio)
  api/               FastAPI: endpoints, esquemas y capas del mapa
frontend/src/
  paginas/           Explorador, Simulador, Previsiones, Fórmulas, Datos y modelos
  componentes/       Mapa, controles, resultados y colores
tests/               tests del motor y de la API
```

## Pendiente

- Modelo PU (Random Forest con SHAP) a partir de los CPD existentes.
- Regresión para imputar el alquiler donde falta.
- Data warehouse en DuckDB, documento del modelo de costes y Docker.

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
