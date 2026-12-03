"""Altitud del centroide de cada municipio (Open-Meteo Elevation, Copernicus DEM 90 m).

Hace falta para corregir el clima de ERA5 por celdas: la altitud del centro de la celda
puede diferir cientos de metros de la del municipio (ver docs/fuentes_datos.md, caso
Vielha). Corrección: T_mun = T_celda - 6,5 °C/km × (alt_mun - alt_celda).

Limitación: es la altitud del centroide del polígono, no del núcleo urbano.
~8.200 puntos en lotes de 100. Open-Meteo cuenta cada punto como una llamada (límite
5.000/hora), así que tarda ~2 h; es reanudable. Requiere download_municipios.
"""

import json
import time

from config.enums import Fuente
from config.settings import OPEN_METEO_ELEVATION_URL, RAW_DIR
from etl.download.http_utils import get_json, raw_dir, register, save_json

LOTE = 100


def centroides():
    geojson = RAW_DIR / Fuente.MUNICIPIOS.value / "municipios.geojson"
    puntos = {}
    for f in json.loads(geojson.read_text(encoding="utf-8"))["features"]:
        p = f["properties"]
        punto = p.get("geo_point_2d") or {}
        code = p["mun_code"][0] if isinstance(p["mun_code"], list) else p["mun_code"]
        if "lat" in punto and code not in puntos:
            puntos[code] = (round(punto["lat"], 5), round(punto["lon"], 5))
    return puntos


def main():
    out = raw_dir(Fuente.ELEVACION)
    dest = out / "elevacion_centroides.json"
    parcial = out / "elevacion_parcial.json"
    if dest.exists():
        print(f"  = ya existe {dest.name}, se omite")
    else:
        puntos = centroides()
        codes = sorted(puntos)
        # Reanudable: Open-Meteo cuenta cada punto como una llamada y el plan gratuito
        # permite 5.000/hora, así que 8.200 municipios no caben en una hora.
        res = (
            json.loads(parcial.read_text(encoding="utf-8")) if parcial.exists() else {}
        )
        pendientes = [c for c in codes if c not in res]
        for i in range(0, len(pendientes), LOTE):
            lote = pendientes[i : i + LOTE]
            # 429 = límite por minuto u hora: esperas largas (5, 10, 20, 40 min...)
            data = get_json(
                OPEN_METEO_ELEVATION_URL,
                {
                    "latitude": ",".join(str(puntos[c][0]) for c in lote),
                    "longitude": ",".join(str(puntos[c][1]) for c in lote),
                },
                retries=6,
                backoff=300,
            )
            for c, elev in zip(lote, data["elevation"], strict=False):
                res[c] = {"lat": puntos[c][0], "lon": puntos[c][1], "elevacion_m": elev}
            save_json(res, parcial)
            print(f"[elevacion] {len(res)}/{len(codes)}")
            time.sleep(3)
        save_json(res, dest)
        parcial.unlink(missing_ok=True)
    register(
        Fuente.ELEVACION,
        OPEN_METEO_ELEVATION_URL,
        [dest],
        "Altitud (m) del centroide de cada municipio, Copernicus DEM 90 m",
    )


if __name__ == "__main__":
    main()
