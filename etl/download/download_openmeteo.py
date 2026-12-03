"""Open-Meteo (reanálisis ERA5): clima diario por celdas de una rejilla sobre España.

ERA5 tiene una resolución nativa de ~0,25° (~25 km), así que pedir los ~8.100
municipios uno a uno sería repetir casi los mismos datos y superaría el límite
gratuito (10.000 llamadas/día; 1 año de 1 punto cuenta como ~26 llamadas). Por eso:
  1. Cada municipio se asigna a la celda de OPEN_METEO_GRID_DEG en la que cae su centroide.
  2. Se descarga el clima del centro de cada celda ocupada.
La asignación municipio -> celda se guarda en celdas.json para la fase de limpieza.
La descarga es reanudable: los lotes ya guardados se omiten.

Requiere haber ejecutado antes download_municipios.
"""

import json
import math
import time

from config.enums import Fuente
from config.settings import (
    OPEN_METEO_ANIOS,
    OPEN_METEO_BATCH,
    OPEN_METEO_DAILY_VARS,
    OPEN_METEO_GRID_DEG,
    OPEN_METEO_URL,
    RAW_DIR,
)
from etl.download.http_utils import get_json, raw_dir, register, save_json

LLAMADAS_POR_HORA = 4500  # margen bajo el límite de 5.000/h del plan gratuito


def _celda(lat, lon, paso=OPEN_METEO_GRID_DEG):
    """Centro de la celda de la rejilla que contiene (lat, lon)."""
    return (
        round(math.floor(lat / paso) * paso + paso / 2, 4),
        round(math.floor(lon / paso) * paso + paso / 2, 4),
    )


def construir_celdas():
    geojson = RAW_DIR / Fuente.MUNICIPIOS.value / "municipios.geojson"
    features = json.loads(geojson.read_text(encoding="utf-8"))["features"]
    celdas = {}
    for f in features:
        p = f["properties"]
        punto = p.get("geo_point_2d") or {}
        if "lat" not in punto:
            continue
        lat, lon = _celda(punto["lat"], punto["lon"])
        key = f"{lat}_{lon}"
        celdas.setdefault(key, {"lat": lat, "lon": lon, "municipios": []})
        mun_code = (
            p["mun_code"][0] if isinstance(p["mun_code"], list) else p["mun_code"]
        )
        celdas[key]["municipios"].append(mun_code)
    return celdas


def main():
    out = raw_dir(Fuente.OPEN_METEO)
    celdas = construir_celdas()
    save_json(celdas, out / "celdas.json")
    keys = sorted(celdas)
    print(
        f"[open-meteo] {len(keys)} celdas de {OPEN_METEO_GRID_DEG}° cubren los municipios"
    )

    files = [out / "celdas.json"]
    for anio in OPEN_METEO_ANIOS:
        dias = 366 if anio % 4 == 0 else 365
        for i in range(0, len(keys), OPEN_METEO_BATCH):
            lote = keys[i : i + OPEN_METEO_BATCH]
            dest = out / str(anio) / f"lote_{i // OPEN_METEO_BATCH:03d}.json"
            if not dest.exists():
                params = {
                    "latitude": ",".join(str(celdas[k]["lat"]) for k in lote),
                    "longitude": ",".join(str(celdas[k]["lon"]) for k in lote),
                    "start_date": f"{anio}-01-01",
                    "end_date": f"{anio}-12-31",
                    "daily": ",".join(OPEN_METEO_DAILY_VARS),
                    "timezone": "Europe/Madrid",
                }
                data = get_json(OPEN_METEO_URL, params, backoff=60, timeout=300)
                data = data if isinstance(data, list) else [data]
                save_json(
                    [{"celda": k, **d} for k, d in zip(lote, data, strict=False)], dest
                )
                peso = len(lote) * dias / 14
                print(
                    f"[open-meteo] {anio} lote {i // OPEN_METEO_BATCH + 1}/"
                    f"{math.ceil(len(keys) / OPEN_METEO_BATCH)} OK (~{peso:.0f} llamadas)"
                )
                if i + OPEN_METEO_BATCH < len(keys):
                    time.sleep(peso / LLAMADAS_POR_HORA * 3600)
            files.append(dest)

    register(
        Fuente.OPEN_METEO,
        OPEN_METEO_URL,
        files,
        f"ERA5 diario, celdas de {OPEN_METEO_GRID_DEG}°, años {OPEN_METEO_ANIOS}",
    )


if __name__ == "__main__":
    main()
