"""Utilidades comunes de la capa Plata (data/raw -> data/silver).

Cada script de limpieza escribe sus tablas con `guardar()`, que además apunta el
archivo y la descripción de sus columnas en un catálogo. Al final, `etl.clean_all`
usa ese catálogo para generar el diccionario de datos y el LEEME de la capa.

Convenciones de la capa Plata:
- Un Parquet por tabla en data/silver/<carpeta>/<nombre>.parquet (compresión zstd).
- Tipos explícitos: `mun_code` y demás códigos como texto (no se pierde el 0 inicial),
  `fecha` como fecha, `fecha_hora_utc` como timestamp en UTC, enteros con nulos (Int64).
- Columnas en snake_case y en castellano; sin filas duplicadas en la clave.
- Opcional (`--csv` en clean_all): copia en CSV UTF-8 con BOM en data/clean para Excel.
"""

import json
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from config.settings import CLEAN_DIR, RAW_DIR, SILVER_DIR

CATALOGO_PATH = SILVER_DIR / "_catalogo.json"
EXPORTAR_CSV = False  # lo activa `python -m etl.clean_all --csv`

# Columnas de texto que son códigos (nunca numéricas)
COLUMNAS_CODIGO = {
    "mun_code",
    "prov_code",
    "ccaa_code",
    "celda",
    "celda_clima",
    "osm_id",
    "id",
    "cod_subestacion",
    "codigo",
    "pfaf_id",
}
RADIO_TIERRA_KM = 6371.0088

# Código de CCAA del INE (acom_code) -> id de REE (geo_ids de REData)
INE_A_REE = {
    "01": 4,
    "02": 5,
    "03": 11,
    "04": 8743,
    "05": 8742,
    "06": 6,
    "07": 8,
    "08": 7,
    "09": 9,
    "10": 15,
    "11": 16,
    "12": 17,
    "13": 13,
    "14": 21,
    "15": 14,
    "16": 10,
    "17": 20,
    "18": 8744,
    "19": 8745,
}


# ----------------------------------------------------------------- catálogo
def _catalogo():
    if CATALOGO_PATH.exists():
        return json.loads(CATALOGO_PATH.read_text(encoding="utf-8"))
    return {}


def tipar(df):
    """Tipos explícitos para Parquet: códigos y textos como string, fechas como fecha,
    enteros con nulos como Int64. No cambia los valores."""
    df = df.copy()
    for c in df.columns:
        s = df[c]
        if c in COLUMNAS_CODIGO or c.endswith("_code"):
            df[c] = s.astype("string")
        elif c.startswith("fecha_hora"):
            df[c] = pd.to_datetime(s, errors="coerce", utc=c.endswith("_utc"))
        elif c == "fecha" or c.startswith("fecha_"):
            # día sin hora -> tipo date (Parquet date32)
            df[c] = pd.to_datetime(s, errors="coerce").dt.date
        elif c == "anio":
            df[c] = pd.to_numeric(s, errors="coerce").astype("Int64")
        elif s.dtype == object:
            # columnas mixtas (p. ej. etiquetas OSM): número si todo es número, si no, texto
            num = pd.to_numeric(s, errors="coerce")
            df[c] = (
                num
                if num.notna().sum() == s.notna().sum() and s.notna().any()
                else s.astype("string")
            )
    return df


def guardar(df, carpeta, nombre, descripcion, fuente, columnas=None, index=False):
    """Guarda `df` en data/silver/<carpeta>/<nombre>.parquet y lo registra en el catálogo.

    columnas: {columna: descripción}. Las que falten se documentan como "".
    """
    df = tipar(df.reset_index(drop=True) if not index else df.reset_index())
    dest = SILVER_DIR / carpeta / f"{nombre}.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(dest, index=False, compression="zstd")
    if EXPORTAR_CSV:
        csv = CLEAN_DIR / carpeta / f"{nombre}.csv"
        csv.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(csv, index=False, encoding="utf-8-sig", float_format="%.6g")
    columnas = columnas or {}
    cat = _catalogo()
    cat[f"{carpeta}/{nombre}.parquet"] = {
        "carpeta": carpeta,
        "archivo": f"{nombre}.parquet",
        "descripcion": descripcion,
        "fuente": fuente,
        "filas": int(len(df)),
        "columnas": {c: columnas.get(c, "") for c in df.columns},
        "tipos": {c: str(t) for c, t in df.dtypes.items()},
    }
    CATALOGO_PATH.parent.mkdir(parents=True, exist_ok=True)
    CATALOGO_PATH.write_text(
        json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"  -> {carpeta}/{nombre}.parquet  ({len(df):,} filas x {df.shape[1]} col)")
    return dest


def leer_silver(rel):
    """Lee una tabla de la capa Plata: leer_silver('01_demografia/poblacion_padron')."""
    p = SILVER_DIR / f"{rel}.parquet"
    return pd.read_parquet(p) if p.exists() else None


def registrar_extra(ruta_relativa, descripcion, fuente, filas=None):
    """Registra en el catálogo un archivo no CSV (p. ej. el GeoJSON de municipios)."""
    cat = _catalogo()
    carpeta, archivo = ruta_relativa.split("/", 1)
    cat[ruta_relativa] = {
        "carpeta": carpeta,
        "archivo": archivo,
        "descripcion": descripcion,
        "fuente": fuente,
        "filas": filas,
        "columnas": {},
    }
    CATALOGO_PATH.write_text(
        json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8"
    )


# ---------------------------------------------------------------- lectura
def raw(*partes) -> Path:
    return RAW_DIR.joinpath(*partes)


def leer_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def arreglar_mojibake(texto):
    """'PaÃ\xads Vasco' -> 'País Vasco' (texto UTF-8 leído como latin-1)."""
    if not isinstance(texto, str):
        return texto
    try:
        return texto.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return texto


def normalizar(texto):
    """Mayúsculas, sin tildes ni signos: para casar nombres entre fuentes."""
    if not isinstance(texto, str):
        return ""
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9 ]+", " ", t.upper()).strip()


def numero_es(serie):
    """'17.698' / '40,8' (formato español del INE) -> float."""
    s = serie.astype("string").str.strip()
    s = s.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    return pd.to_numeric(s, errors="coerce")


# ------------------------------------------------------------ municipios
_MUNI_CACHE = {}


def municipios():
    """Tabla maestra limpia (requiere haber ejecutado clean_maestro)."""
    if "df" not in _MUNI_CACHE:
        _MUNI_CACHE["df"] = pd.read_parquet(
            SILVER_DIR / "00_maestro" / "municipios.parquet"
        )
    return _MUNI_CACHE["df"]


def municipios_gdf():
    """Polígonos municipales (GeoDataFrame EPSG:4326), uno por mun_code."""
    import geopandas as gpd

    if "gdf" not in _MUNI_CACHE:
        gdf = gpd.read_file(raw("municipios", "municipios.geojson"))
        gdf = gdf[
            gdf["mun_code"].str.match(r"^\d{5}$")
            & ~gdf["mun_code"].str[:2].isin(["53", "54"])
        ]
        _MUNI_CACHE["gdf"] = gdf.dissolve(by="mun_code", as_index=False)[
            ["mun_code", "geometry"]
        ]
    return _MUNI_CACHE["gdf"]


# ------------------------------------------------------------- distancias
def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * RADIO_TIERRA_KM * np.arcsin(np.sqrt(a))


def vecino_mas_cercano(origen, destino, radios_km=()):
    """Para cada fila de `origen` (lat, lon): distancia (km) e índice del punto más
    cercano de `destino`, y nº de puntos de `destino` dentro de cada radio.

    Devuelve un DataFrame alineado con `origen`.
    """
    from sklearn.neighbors import BallTree

    out = pd.DataFrame(index=origen.index)
    dest = destino.dropna(subset=["lat", "lon"])
    if dest.empty:
        out["dist_km"], out["idx"] = np.nan, None
        for r in radios_km:
            out[f"n_{r}km"] = 0
        return out
    arbol = BallTree(np.radians(dest[["lat", "lon"]].to_numpy()), metric="haversine")
    q = np.radians(origen[["lat", "lon"]].to_numpy())
    dist, idx = arbol.query(q, k=1)
    out["dist_km"] = dist[:, 0] * RADIO_TIERRA_KM
    out["idx"] = dest.index.to_numpy()[idx[:, 0]]
    for r in radios_km:
        out[f"n_{r}km"] = arbol.query_radius(q, r=r / RADIO_TIERRA_KM, count_only=True)
    return out


def puntos_osm(nombre):
    """Capa OSM de data/raw/osm/<nombre>.json -> DataFrame (osm_id, tipo, lat, lon, etiquetas...)."""
    path = raw("osm", f"{nombre}.json")
    if not path.exists():
        return None
    filas = []
    for e in leer_json(path):
        c = e.get("center") or {"lat": e.get("lat"), "lon": e.get("lon")}
        filas.append(
            {
                "osm_id": f"{e['type']}/{e['id']}",
                "lat": c.get("lat"),
                "lon": c.get("lon"),
                **(e.get("tags") or {}),
            }
        )
    return pd.DataFrame(filas)
