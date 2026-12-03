"""Municipios de España: código INE, nombre, provincia, CCAA, centroide y polígono.

Es la tabla maestra (dim_municipio): todas las demás fuentes se unen por `mun_code`.
Fuente: Opendatasoft "georef-spain-municipio" (basada en límites oficiales del IGN).
"""

from config.enums import Fuente
from config.settings import MUNICIPIOS_URL
from etl.download.http_utils import download_file, raw_dir, register


def main():
    print("[municipios] descargando GeoJSON de municipios...")
    dest = download_file(
        MUNICIPIOS_URL, raw_dir(Fuente.MUNICIPIOS) / "municipios.geojson"
    )
    register(
        Fuente.MUNICIPIOS,
        MUNICIPIOS_URL,
        [dest],
        "Límites municipales 2022 + centroides",
    )


if __name__ == "__main__":
    main()
