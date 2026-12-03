"""Acceso a la capa Oro (data/gold) y a las tablas de Plata que usa la web.

Todo se lee una sola vez y se guarda en memoria (lru_cache): son ~8.000 filas.
La carpeta de datos se puede cambiar con la variable de entorno CPD_DATA_DIR
(útil en Docker o en el despliegue).
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("CPD_DATA_DIR", RAIZ / "data"))
GOLD_DIR = DATA_DIR / "gold"
SILVER_DIR = DATA_DIR / "silver"

# Columnas de texto: el resto de columnas numéricas se pasan a float64 normal,
# para no arrastrar los tipos "nullable" de pandas a los cálculos.
COLUMNAS_TEXTO = {
    "mun_code",
    "mun_name",
    "prov_code",
    "prov_name",
    "ccaa_code",
    "ccaa_name",
    "celda_clima",
    "nudo_ree_cercano",
    "zona_movilidad",
    "alquiler_nivel",
    "tramo_poblacion",
    "precio_suelo_nivel",
}


class DatosNoEncontrados(FileNotFoundError):
    """No existe data/gold: hay que ejecutar la ETL (python -m etl.build_gold)."""


def _leer(ruta: Path) -> pd.DataFrame:
    if not ruta.exists():
        raise DatosNoEncontrados(
            f"No se encuentra {ruta}. Genera la capa Oro con: python -m etl.build_gold"
        )
    return pd.read_parquet(ruta)


@lru_cache(maxsize=1)
def municipios() -> pd.DataFrame:
    """Tabla principal: una fila por municipio, indexada por mun_code."""
    df = _leer(GOLD_DIR / "municipios.parquet")
    for col in df.columns:
        if col in COLUMNAS_TEXTO:
            df[col] = df[col].astype("string").astype(object)
        elif pd.api.types.is_numeric_dtype(df[col]):
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")
    return df.set_index("mun_code", drop=False).sort_index()


@lru_cache(maxsize=1)
def precio_electricidad() -> pd.DataFrame:
    """Precio de la electricidad para empresas por banda de consumo anual (Eurostat)."""
    df = _leer(GOLD_DIR / "precio_electricidad.parquet")
    return df.sort_values("consumo_min_mwh").reset_index(drop=True)


@lru_cache(maxsize=1)
def factor_emision_tco2_mwh() -> float:
    """Factor de emisión de la red española (t CO2/MWh), media de 12 meses."""
    df = _leer(SILVER_DIR / "03_energia" / "emisiones_co2_nacional_mensual.parquet")
    return float(df.sort_values("fecha")["factor_emision_tco2_mwh"].tail(12).mean())


@lru_cache(maxsize=1)
def diccionario() -> dict[str, str]:
    df = _leer(GOLD_DIR / "diccionario.parquet")
    return {
        str(c): str(d) for c, d in zip(df["columna"], df["descripcion"], strict=True)
    }


def tabla_oro(nombre: str) -> pd.DataFrame:
    """Lee una tabla secundaria de Oro, p. ej. 'movilidad_origenes'."""
    return _leer(GOLD_DIR / f"{nombre}.parquet")


def tabla_plata(ruta_relativa: str) -> pd.DataFrame:
    """Lee una tabla de Plata, p. ej. '03_energia/precio_spot_mensual'."""
    return _leer(SILVER_DIR / f"{ruta_relativa}.parquet")
