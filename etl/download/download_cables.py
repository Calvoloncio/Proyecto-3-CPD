"""TeleGeography Submarine Cable Map (CC BY-SA 4.0): cables submarinos y puntos de amarre.

Global (~1 MB). En la limpieza se filtran los puntos de amarre de España (Bilbao,
Barcelona, Valencia, Canarias...) y se calcula la distancia de cada municipio al más
cercano, ponderable por nº de cables que llegan a cada punto.
"""

from config.enums import Fuente
from config.settings import CABLES_URLS
from etl.download.http_utils import get_json, raw_dir, register, save_json


def main():
    out = raw_dir(Fuente.CABLES_SUBMARINOS)
    files = []
    for nombre, url in CABLES_URLS.items():
        data = get_json(url)
        print(f"[cables] {nombre}: {len(data.get('features', []))} elementos (global)")
        files.append(save_json(data, out / f"{nombre}.geojson"))
    register(
        Fuente.CABLES_SUBMARINOS,
        CABLES_URLS["landing_points"],
        files,
        "Cables submarinos y puntos de amarre, global (TeleGeography, CC BY-SA 4.0)",
    )


if __name__ == "__main__":
    main()
