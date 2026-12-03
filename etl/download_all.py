"""Ejecuta todas las descargas a data/raw/. Uso (desde la raíz del repo):

    python -m etl.download_all               # todas las fuentes
    python -m etl.download_all ine ree       # solo algunas

Open-Meteo va al final porque necesita los municipios y es la más lenta (~1 h por año,
por el límite horario del plan gratuito).
"""

import sys
import traceback

from etl.download import (
    download_aqueduct,
    download_cables,
    download_complementarias,
    download_elevacion,
    download_embalses,
    download_eurostat,
    download_ine_extra,
    download_ine_padron,
    download_municipios,
    download_nasa_power,
    download_natura2000,
    download_openmeteo,
    download_osm,
    download_peeringdb,
    download_ree,
    download_ree_capacidad,
    download_sepe,
    download_sismicidad,
)

PASOS = {
    "municipios": download_municipios,
    "ine": download_ine_padron,
    "ree": download_ree,
    "ree_capacidad": download_ree_capacidad,
    "peeringdb": download_peeringdb,
    "osm": download_osm,
    "aqueduct": download_aqueduct,
    "elevacion": download_elevacion,
    "sismicidad": download_sismicidad,
    "cables": download_cables,
    "sepe": download_sepe,
    "eurostat": download_eurostat,
    "natura2000": download_natura2000,
    "ine_extra": download_ine_extra,
    "embalses": download_embalses,
    "complementarias": download_complementarias,
    "openmeteo": download_openmeteo,
    "nasa_power": download_nasa_power,
}


def main(nombres):
    fallos = []
    for nombre in nombres or PASOS:
        print(f"\n===== {nombre} =====")
        try:
            PASOS[nombre].main()
        except Exception:
            traceback.print_exc()
            fallos.append(nombre)
    print("\nFallos:", fallos or "ninguno")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
