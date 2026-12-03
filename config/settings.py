"""Configuración global: rutas, endpoints y parámetros de descarga."""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
CLEAN_DIR = DATA_DIR / "clean"  # exportación opcional en CSV (para Excel / compartir)
SILVER_DIR = (
    DATA_DIR / "silver"
)  # capa Plata: Parquet limpio y tipado, una tabla por fuente
GOLD_DIR = DATA_DIR / "gold"
MANIFEST_PATH = RAW_DIR / "_manifest.json"

USER_AGENT = "MasterIABD-P3-CPD/1.0 (proyecto academico)"

# --- Municipios (centroides + polígonos, código INE de 5 dígitos) ---
MUNICIPIOS_URL = (
    "https://public.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
    "georef-spain-municipio/exports/geojson"
)

# --- INE: padrón municipal, una tabla por provincia (Tempus API) ---
INE_DATOS_TABLA_URL = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{tabla}"
# Tablas 2854..2909 = 52 provincias. Los ids 2867, 2887, 2897 y 2898 no existen.
INE_PADRON_TABLAS = [t for t in range(2854, 2910) if t not in (2867, 2887, 2897, 2898)]
INE_PADRON_ULTIMOS_ANIOS = 15

# --- REE REData (sin API key) ---
REE_API_URL = "https://apidatos.ree.es/es/datos/{categoria}/{widget}"
# geo_id de REE -> comunidad autónoma (verificado por magnitud de demanda, ene-2024)
REE_CCAA = {
    4: "Andalucía",
    5: "Aragón",
    6: "Cantabria",
    7: "Castilla-La Mancha",
    8: "Castilla y León",
    9: "Cataluña",
    10: "País Vasco",
    11: "Principado de Asturias",
    13: "Comunidad de Madrid",
    14: "Comunidad Foral de Navarra",
    15: "Comunitat Valenciana",
    16: "Extremadura",
    17: "Galicia",
    20: "La Rioja",
    21: "Región de Murcia",
    8742: "Canarias",
    8743: "Illes Balears",
    8744: "Ceuta",
    8745: "Melilla",
}
REE_PENINSULAR_ID = 8741
REE_ANIOS = list(range(2015, 2026))

# --- Open-Meteo (histórico ERA5, sin API key, límite 10.000 llamadas/día) ---
OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_GRID_DEG = 0.5  # resolución de la rejilla de celdas
OPEN_METEO_ANIOS = [2024]  # añadir años aquí; la descarga es reanudable
OPEN_METEO_DAILY_VARS = [
    "temperature_2m_mean",
    "temperature_2m_max",
    "temperature_2m_min",
    "relative_humidity_2m_mean",
    "wind_speed_10m_mean",
    "precipitation_sum",
]
OPEN_METEO_BATCH = 25  # localizaciones por petición

# --- PeeringDB (puntos neutros y CPDs existentes) ---
PEERINGDB_URL = "https://www.peeringdb.com/api/{objeto}"

# --- OpenStreetMap vía Overpass ---
# El servidor oficial va primero: el espejo de kumi.systems tenía datos de meses atrás.
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

# --- WRI Aqueduct 4.0 (estrés hídrico, actual y proyectado) ---
AQUEDUCT_URL = "https://files.wri.org/aqueduct/aqueduct-4-0-water-risk-data.zip"

# --- REE: capacidad de acceso para DEMANDA en nudos de la red de transporte ---
# Publicación mensual (Circular CNMC 1/2024). El nombre del fichero lleva la fecha,
# así que se busca el enlace más reciente en la página.
REE_CAPACIDAD_PAGINA = "https://www.ree.es/es/clientes/consumidor/acceso-conexion/conoce-la-capacidad-de-acceso"
REE_CAPACIDAD_PATRON = r'href="(/sites/default/files/[^"]*GRT_demanda\.(?:csv|xlsx))"'
REE_BASE = "https://www.ree.es"

# --- Open-Meteo Elevation (Copernicus DEM 90 m, sin API key, 100 puntos por llamada) ---
OPEN_METEO_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"

# --- EMSC (FDSN): catálogo de terremotos (incluye los del IGN) ---
EMSC_FDSN_URL = "https://www.seismicportal.eu/fdsnws/event/1/query"
SISMICIDAD_ANIOS = list(range(2000, 2027))
SISMICIDAD_MAG_MIN = 2.0
# (nombre, minlat, maxlat, minlon, maxlon). Incluye algo de Portugal, Francia y norte
# de África: se filtra por distancia al municipio en la limpieza.
SISMICIDAD_ZONAS = [
    ("peninsula_baleares", 35.0, 44.5, -10.0, 5.0),
    ("canarias", 27.0, 29.8, -18.8, -13.0),
]

# --- TeleGeography Submarine Cable Map (CC BY-SA 4.0) ---
CABLES_URLS = {
    "landing_points": "https://www.submarinecablemap.com/api/v3/landing-point/landing-point-geo.json",
    "cables": "https://www.submarinecablemap.com/api/v3/cable/cable-geo.json",
}

# --- SEPE: paro registrado mensual por municipio (datos abiertos) ---
SEPE_PARO_URL = (
    "https://sede.sepe.gob.es/es/portaltrabaja/resources/sede/datos_abiertos/"
    "datos/Paro_por_municipios_{anio}_csv.csv"
)
SEPE_ANIOS = [2023, 2024, 2025, 2026]

# --- Eurostat: precio de la electricidad para consumidores no domésticos (semestral) ---
EUROSTAT_URL = (
    "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{tabla}"
)
EUROSTAT_TABLAS = [
    "nrg_pc_205",
    "nrg_pc_205_c",
]  # precio total / desglose por componentes
EUROSTAT_PAISES = ["ES", "PT", "FR", "DE", "IE", "NL", "IT", "EU27_2020"]

# --- MITECO: Red Natura 2000 (LIC/ZEC + ZEPA), GML nacional ---
NATURA_PAGINA = (
    "https://www.miteco.gob.es/es/biodiversidad/servicios/banco-datos-naturaleza/"
    "informacion-disponible/rednatura2000_descargas.html"
)
NATURA_PATRON = r'href="([^"]*Natura2000_\d{4}_gml\.zip)"'
MITECO_BASE = "https://www.miteco.gob.es"

# --- INE: descarga masiva en CSV (la API JSON rechaza tablas grandes: "restricciones de volumen") ---
# Aunque cada tabla del ADRH está catalogada por provincia, el CSV masivo trae TODA España
# (municipio, distrito y sección censal), así que basta una tabla por indicador.
INE_CSV_URL = "https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{tabla}.csv"
INE_ADRH_TABLAS = {
    "renta_media_mediana": 30824,  # renta neta/bruta media por persona y hogar (~380 MB)
    "indicadores_demograficos": 30832,  # edad media, % >=65 (envejecimiento), % <18, tamaño hogar
}
# Censo 2021 (serie anual): nivel de estudios completados por municipio
INE_CENSO_TABLAS = {
    "estudios_mun_500_o_mas": 66620,  # municipios de 500 habitantes o más
    "estudios_mun_50_a_500": 66623,  # municipios de 50 a 500 habitantes
}
# Tablas "px" del INE (otra ruta de descarga que las jaxiT3)
INE_PX_CSV_URL = "https://www.ine.es/jaxi/files/tpx/es/csv_bdsc/{tabla}.csv"
# Censo 2021: viviendas totales y vacías por municipio (vacía = sin consumo eléctrico en un año)
INE_CENSO_PX_TABLAS = {"viviendas_vacias_mun": 59531}
# Censo anual: población ocupada por municipio (y sección). Una tabla por provincia y variable,
# en tríos consecutivos (ocupación, actividad económica, situación profesional) desde la 70016
# hasta la 70171 (01 Álava ... 52 Melilla y, al final, 03 Alicante). Comprobado el 2026-12-01.
INE_OCUPADOS_TABLAS = {
    **{
        f"ocupacion_{t}": t for t in range(70016, 70170, 3)
    },  # CNO: técnicos, profesionales...
    **{
        f"actividad_{t}": t for t in range(70017, 70171, 3)
    },  # CNAE: J = información y comunicaciones
}
# --- MIVAU: SERPAVI, precio del alquiler por municipio, distrito y sección (2011-2024) ---
# El nombre del fichero cambia con cada edición: se busca el enlace .xlsx en la página.
SERPAVI_PAGINA = "https://www.mivau.gob.es/vivienda/alquila-bien-es-tu-derecho/serpavi"
SERPAVI_PATRON = r'href="(https://cdn\.mivau\.gob\.es/[^"]*bd_SERPAVI[^"]*\.xlsx)"'

# --- MIVAU: Estadística de precios de suelo urbano (boletín estadístico, XLS trimestrales) ---
SUELO_XLS_URL = "https://cdn.transportes.gob.es/estadistica/BoletinOnline2/{tabla}.xls"
SUELO_TABLAS = {
    "precio_m2_ccaa_provincias": 36400500,
    "precio_m2_mun_menos_1000": 36401000,
    "precio_m2_mun_1000_5000": 36401500,
    "precio_m2_mun_5000_10000": 36402000,
    "precio_m2_mun_10000_50000": 36402500,
    "precio_m2_mun_mas_50000": 36403000,
}

# --- Ministerio para la Transformación Digital: cobertura de banda ancha por municipio ---
BANDA_ANCHA_URLS = {
    "cobertura_2021_2025": "https://digital.gob.es/content/dam/portal-mtdfp/avance-digital/"
    "telecomunicacion-e-infraestructuras-digitales/areas_interes/banda-ancha/cobertura/documents/"
    "Cobertura_BA_Espa%C3%B1a_2021-2025_MUN_PROV_CCAA_Nacional_datosgob_DEF.xlsx",
}

# --- Mitma: estudio de movilidad con big data, movilidad obligada (residencia -> trabajo/estudio) ---
MOVILIDAD_BASE = "https://movilidad-opendata.mitma.es"
MOVILIDAD_MESES = [
    "202410"
]  # octubre = mes laboral típico; añadir meses aquí (~50 MB cada uno)
MOVILIDAD_FICHEROS = {
    "relacion_ine_zonificacion.csv": "/zonificacion/relacion_ine_zonificacionMitma.csv",
    **{
        f"{m}_Movilidad_obligada_distritos.csv.gz": f"/estudios_completos/por-distritos/movilidad_obligada/meses-completos/{m}_Movilidad_obligada_distritos.csv.gz"
        for m in MOVILIDAD_MESES
    },
}

# Estadística sobre el suministro y saneamiento del agua: coste unitario (€/m³) por CCAA, 2000-2024
INE_AGUA_PX_TABLAS = {"coste_unitario_agua_ccaa": 53456}

# --- MITECO: Boletín Hidrológico, histórico semanal de reservas por embalse (desde 1988) ---
EMBALSES_PAGINA = (
    "https://www.miteco.gob.es/es/agua/temas/evaluacion-de-los-recursos-hidricos/"
    "boletin-hidrologico.html"
)
EMBALSES_PATRON = r'href="([^"]*BD-Embalses\.zip)"'

# --- NASA POWER: clima diario histórico (MERRA-2, 0,5°), sin API key, 1 llamada por punto ---
# Complementa a Open-Meteo: 35 años permiten la temperatura máxima histórica, los días de
# calor extremo y las sequías (precipitación). Usa las mismas celdas que Open-Meteo.
NASA_POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
NASA_POWER_PARAMS = ["T2M", "T2M_MAX", "T2M_MIN", "RH2M", "WS10M", "PRECTOTCORR"]
NASA_POWER_INICIO, NASA_POWER_FIN = "19900101", "20251231"
