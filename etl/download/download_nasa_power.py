"""NASA POWER (reanálisis MERRA-2): clima diario 1990-2025 por celda de 0,5°.

Open-Meteo solo permite ~1 año/día en el plan gratuito; NASA POWER da 35 años de un
punto en una sola llamada. Con esta serie larga se calculan:
  - temperatura máxima histórica y nº de días de calor extremo (T máx > 35 °C) por año,
  - horas/días aptos para free-cooling (refrigeración con aire exterior),
  - sequías históricas (anomalías de precipitación, p. ej. índice SPI),
  - series temporales para la previsión climática a 10 años.

Usa las mismas celdas que Open-Meteo (data/raw/open_meteo/celdas.json), así que hay que
ejecutar antes download_openmeteo (o al menos su construcción de celdas). Reanudable.
Resolución nativa 0,5° × 0,625°: la misma corrección por altitud que con ERA5.
"""

import json
import time

from config.enums import Fuente
from config.settings import (
    NASA_POWER_FIN,
    NASA_POWER_INICIO,
    NASA_POWER_PARAMS,
    NASA_POWER_URL,
    RAW_DIR,
)
from etl.download.http_utils import get_json, raw_dir, register, save_json


def main():
    celdas_path = RAW_DIR / Fuente.OPEN_METEO.value / "celdas.json"
    if not celdas_path.exists():
        from etl.download.download_openmeteo import construir_celdas

        celdas = construir_celdas()
    else:
        celdas = json.loads(celdas_path.read_text(encoding="utf-8"))

    out = raw_dir(Fuente.NASA_POWER)
    files = []
    for n, (key, c) in enumerate(sorted(celdas.items()), 1):
        dest = out / f"celda_{key}.json"
        if not dest.exists():
            data = get_json(
                NASA_POWER_URL,
                {
                    "parameters": ",".join(NASA_POWER_PARAMS),
                    "community": "RE",
                    "latitude": c["lat"],
                    "longitude": c["lon"],
                    "start": NASA_POWER_INICIO,
                    "end": NASA_POWER_FIN,
                    "format": "JSON",
                },
                backoff=30,
                timeout=300,
            )
            # Solo se guardan coordenadas (con la altitud del modelo) y las series
            save_json(
                {
                    "celda": key,
                    "geometry": data["geometry"],
                    "parameter": data["properties"]["parameter"],
                },
                dest,
            )
            print(f"[nasa_power] {n}/{len(celdas)} {key}")
            time.sleep(1)
        files.append(dest)
    register(
        Fuente.NASA_POWER,
        NASA_POWER_URL,
        files,
        f"Clima diario {NASA_POWER_INICIO}-{NASA_POWER_FIN}, {NASA_POWER_PARAMS}, celdas 0,5°",
    )


if __name__ == "__main__":
    main()
