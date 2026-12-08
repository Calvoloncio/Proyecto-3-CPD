"""Datos geográficos del mapa: polígonos, capas de puntos y movilidad."""

from __future__ import annotations

import json
import warnings
from functools import lru_cache
from typing import Any

import pandas as pd

from proyecto_3_cpd.core import datos

CACHE_DIR = datos.GOLD_DIR / "_cache"

# Capas de puntos: tabla de Plata, columnas que se envían y filtro opcional.
CAPAS: dict[str, dict[str, Any]] = {
    "cpd_existentes": {
        "tabla": "06_telecomunicaciones/centros_datos_existentes",
        "columnas": ["nombre", "operador", "ciudad", "n_redes"],
        "titulo": "CPD existentes",
    },
    "ixp": {
        "tabla": "06_telecomunicaciones/puntos_neutros_ixp",
        "columnas": ["nombre", "nombre_largo", "ciudad", "n_redes"],
        "titulo": "Puntos neutros de Internet",
    },
    "cables_submarinos": {
        "tabla": "06_telecomunicaciones/cables_submarinos_amarres",
        "columnas": ["nombre"],
        "titulo": "Amarres de cables submarinos",
    },
    "nudos_ree": {
        "tabla": "03_energia/capacidad_acceso_nudos",
        "columnas": [
            "nudo",
            "tension_kv",
            "disponible_demanda_rdd_mw",
            "geolocalizacion",
        ],
        "titulo": "Nudos de REE con capacidad",
        "filtro": lambda d: d[d["disponible_demanda_rdd_mw"] > 0],
    },
    "subestaciones": {
        "tabla": "03_energia/subestaciones",
        "columnas": ["nombre", "tension_max_kv"],
        "titulo": "Subestaciones ≥220 kV",
        "filtro": lambda d: d[d["tension_max_kv"] >= 220],
    },
    "renovables": {
        "tabla": "03_energia/centrales_electricas",
        "columnas": ["nombre", "fuente", "potencia_mw"],
        "titulo": "Centrales renovables",
        "filtro": lambda d: d[d["fuente"].isin(["solar", "wind", "hydro", "biomass"])],
    },
    "terremotos": {
        "tabla": "08_riesgos/terremotos",
        "columnas": ["magnitud", "fecha_hora_utc", "region"],
        "titulo": "Terremotos M≥4 desde 2000",
        "filtro": lambda d: d[d["magnitud"] >= 4],
    },
    "aeropuertos": {
        "tabla": "07_logistica/aeropuertos",
        "columnas": ["nombre", "iata"],
        "titulo": "Aeropuertos",
    },
}


def _limpio(v: Any) -> Any:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if hasattr(v, "item"):
        return v.item()
    if isinstance(v, pd.Timestamp):
        return v.isoformat()
    return v if isinstance(v, int | float | str | bool) else str(v)


@lru_cache(maxsize=len(CAPAS))
def capa(nombre: str) -> dict[str, Any]:
    """Puntos de una capa como lista de diccionarios con lat/lon."""
    cfg = CAPAS[nombre]
    df = datos.tabla_plata(cfg["tabla"])
    if "filtro" in cfg:
        df = cfg["filtro"](df)
    df = df.dropna(subset=["lat", "lon"])
    cols = ["lat", "lon", *cfg["columnas"]]
    puntos = [
        {c: _limpio(v) for c, v in zip(cols, fila, strict=True)}
        for fila in df[cols].itertuples(index=False)
    ]
    return {
        "nombre": nombre,
        "titulo": cfg["titulo"],
        "n": len(puntos),
        "puntos": puntos,
    }


def geojson_municipios() -> bytes:
    """Polígonos de los municipios simplificados para la web (se cachean en disco).

    Se simplifican (~100 m de tolerancia) y se redondean las coordenadas a 4
    decimales (~10 m): el fichero baja de decenas de MB a unos pocos.
    """
    destino = CACHE_DIR / "municipios.geojson"
    if destino.exists():
        return destino.read_bytes()

    import geopandas as gpd
    import shapely

    g = gpd.read_parquet(datos.GOLD_DIR / "municipios_geo.parquet")
    g["geometry"] = shapely.set_precision(
        g.geometry.simplify(0.001, preserve_topology=True), 0.0001
    )
    g = g[["mun_code", "mun_name", "geometry"]]
    texto = g.to_json(drop_id=True)
    # Quita espacios para que pese menos
    contenido = json.dumps(json.loads(texto), separators=(",", ":")).encode()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    return contenido


@lru_cache(maxsize=1)
def _municipios_por_provincia() -> dict[str, bytes]:
    """Parte el GeoJSON de municipios en uno por provincia (código INE de 2 cifras).

    El mapa solo pide las provincias que tiene en pantalla: ~50 KB cada una en
    lugar de los ~2 MB de toda España.
    """
    todo = json.loads(geojson_municipios())
    grupos: dict[str, list[Any]] = {}
    for f in todo["features"]:
        grupos.setdefault(f["properties"]["mun_code"][:2], []).append(f)
    return {
        prov: json.dumps(
            {"type": "FeatureCollection", "features": fs}, separators=(",", ":")
        ).encode()
        for prov, fs in grupos.items()
    }


def geojson_municipios_provincia(prov_code: str) -> bytes | None:
    """Municipios de una provincia, o None si el código no existe."""
    return _municipios_por_provincia().get(prov_code)


def geojson_sin_municipio() -> bytes:
    """Terrenos que no son de ningún municipio (se cachea en disco).

    En España hay montes y sierras compartidos entre varios pueblos (Bardenas
    Reales, comunidades de tierras de Burgos y Soria, parzonerías de Álava...).
    El IGN los da con códigos 53/54, que el ETL descarta por no ser municipios,
    así que en el mapa quedaban como huecos negros. Se recuperan como los
    agujeros interiores de la unión de todos los municipios, quitando los que
    tocan la costa (Mar Menor, rías, bahías), que son agua.
    """
    destino = CACHE_DIR / "sin_municipio.geojson"
    if destino.exists():
        return destino.read_bytes()

    import geopandas as gpd
    import shapely
    from shapely.geometry import Polygon

    g = gpd.read_parquet(datos.GOLD_DIR / "municipios_geo.parquet")
    union = shapely.union_all(
        shapely.set_precision(g.geometry.make_valid(), 0.0005).values
    )
    # Mismo cierre de rendijas que en las provincias (buffer en grados)
    union = union.buffer(0.003, quad_segs=2).buffer(-0.003, quad_segs=2)
    trozos = list(getattr(union, "geoms", [union]))
    # Costa = contorno de la península y de las islas grandes
    costa = shapely.union_all([p.exterior for p in trozos if p.area > 0.05])
    huecos = [
        h
        for p in trozos
        for h in (Polygon(r) for r in p.interiors)
        if h.area >= 0.0001 and h.exterior.distance(costa) > 0.1
    ]
    capa = gpd.GeoDataFrame(geometry=huecos, crs=g.crs)
    capa["geometry"] = shapely.set_precision(
        capa.geometry.simplify(0.001, preserve_topology=True), 0.0001
    )
    contenido = json.dumps(
        json.loads(capa.to_json(drop_id=True)), separators=(",", ":")
    ).encode()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    return contenido


def _sin_agujeros_pequenos(geom: Any, area_min: float = 0.002) -> Any:
    """Quita los huecos diminutos (restos de la unión); respeta enclaves reales."""
    from shapely.geometry import MultiPolygon, Polygon

    def limpia(pol: Polygon) -> Polygon:
        huecos = [r for r in pol.interiors if Polygon(r).area >= area_min]
        return Polygon(pol.exterior, huecos)

    if isinstance(geom, Polygon):
        return limpia(geom)
    if isinstance(geom, MultiPolygon):
        return MultiPolygon([limpia(g) for g in geom.geoms])
    return geom


def geojson_provincias() -> bytes:
    """Las 52 provincias, uniendo los polígonos de sus municipios (se cachea).

    Es la vista ligera del mapa a escala nacional: ~50 polígonos en lugar de
    8.131, así el navegador va fluido; los municipios se cargan al acercarse.
    """
    destino = CACHE_DIR / "provincias.geojson"
    if destino.exists():
        return destino.read_bytes()

    import geopandas as gpd
    import shapely

    g = gpd.read_parquet(datos.GOLD_DIR / "municipios_geo.parquet")
    g["prov_code"] = g["mun_code"].str[:2]
    nombres = (
        datos.municipios()[["prov_code", "prov_name"]]
        .drop_duplicates("prov_code")
        .set_index("prov_code")["prov_name"]
    )
    # Los bordes de municipios vecinos no coinciden al milímetro: al unirlos
    # quedarían rendijas. Se ajustan a una rejilla y se cierran con un buffer +/-.
    g["geometry"] = shapely.set_precision(g.geometry.make_valid(), 0.0005)
    p = g.dissolve(by="prov_code").reset_index()
    with warnings.catch_warnings():
        # Buffer en grados: aquí solo sirve para cerrar rendijas, no para medir
        warnings.simplefilter("ignore", UserWarning)
        cerrado = p.geometry.buffer(0.003, quad_segs=2)
        p["geometry"] = cerrado.buffer(-0.003, quad_segs=2)
    p["geometry"] = p.geometry.apply(_sin_agujeros_pequenos)
    p["prov_name"] = p["prov_code"].map(nombres)
    p["geometry"] = shapely.set_precision(
        p.geometry.simplify(0.008, preserve_topology=True), 0.001
    )
    texto = p[["prov_code", "prov_name", "geometry"]].to_json(drop_id=True)
    contenido = json.dumps(json.loads(texto), separators=(",", ":")).encode()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    return contenido


@lru_cache(maxsize=1)
def _centros_zonas() -> pd.DataFrame:
    """Coordenadas de cada zona de movilidad del Mitma (media de sus municipios)."""
    zonas = datos.tabla_plata("02_socioeconomico/movilidad_zonas")
    m = datos.municipios()[["mun_code", "lat", "lon", "mun_name"]].reset_index(
        drop=True
    )
    z = zonas.merge(m, on="mun_code")
    return z.groupby("municipio_mitma").agg(
        lat=("lat", "mean"),
        lon=("lon", "mean"),
        nombre=("mun_name", "first"),
        n_municipios=("mun_code", "count"),
    )


@lru_cache(maxsize=1)
def _origenes() -> pd.DataFrame:
    return datos.tabla_oro("movilidad_origenes")


def movilidad(mun_code: str, maximo: int = 40) -> dict[str, Any]:
    """Zonas de las que vienen los trabajadores del municipio (arcos)."""
    m = datos.municipios()
    if mun_code not in m.index:
        raise KeyError(mun_code)
    zona = str(m.loc[mun_code, "zona_movilidad"])
    centros = _centros_zonas()
    o = _origenes()
    o = o[(o["destino_mitma"] == zona) & (o["origen_mitma"] != zona)]
    o = o.sort_values("personas", ascending=False).head(maximo)
    o = o.join(centros, on="origen_mitma").dropna(subset=["lat", "lon"])
    fuente: Any = centros if zona in centros.index else m
    clave = zona if zona in centros.index else mun_code
    destino: dict[str, Any] = {
        "lat": float(fuente.at[clave, "lat"]),
        "lon": float(fuente.at[clave, "lon"]),
    }
    filas: list[Any] = o.to_dict("records")
    return {
        "zona": zona,
        "destino": destino,
        "origenes": [
            {
                "zona": str(r["origen_mitma"]),
                "nombre": str(r["nombre"]),
                "lat": float(r["lat"]),
                "lon": float(r["lon"]),
                "personas": round(float(r["personas"])),
                "pct": round(float(r["pct_del_destino"]), 1),
            }
            for r in filas
        ],
    }
