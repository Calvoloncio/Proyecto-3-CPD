"""Datos geográficos del mapa: polígonos, capas de puntos y movilidad."""

from __future__ import annotations

import json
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
