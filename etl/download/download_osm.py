"""OpenStreetMap (Overpass API): infraestructuras con coordenadas en España.

Sirve para calcular distancias desde cada municipio a:
subestaciones de alta tensión, centrales eléctricas, salidas de autopista,
aeropuertos, puertos y CPDs ya mapeados en OSM.
"""

from config.enums import Fuente
from config.settings import OVERPASS_URLS
from etl.download.http_utils import get_json, raw_dir, register, save_json

AREA = 'area["ISO3166-1"="ES"][admin_level=2]->.es;'

# nombre -> filtro Overpass (se pide el centro y las etiquetas de cada elemento)
CAPAS = {
    "subestaciones": 'nwr["power"="substation"]["voltage"~"^(45|66|110|132|220|400)000"](area.es);',
    "centrales": 'nwr["power"="plant"](area.es);',
    "autopista_salidas": 'node["highway"="motorway_junction"](area.es);',
    "aeropuertos": 'nwr["aeroway"="aerodrome"]["iata"](area.es);',
    # En España los puertos comerciales se etiquetan así (landuse=port da 0 resultados)
    "puertos": 'nwr["landuse"="industrial"]["industrial"="port"](area.es);',
    "data_centers": 'nwr["telecom"="data_center"](area.es);',
    # Embalses con nombre: localiza los del Boletín Hidrológico (download_embalses)
    "embalses": 'nwr["water"="reservoir"]["name"](area.es);',
    # Playas de vías / terminales ferroviarias de mercancías -> "accesibilidad logística"
    "ferrocarril_mercancias": 'nwr["railway"="yard"](area.es);',
}


def overpass(filtro):
    query = f"[out:json][timeout:300];{AREA}({filtro});out center tags;"
    ultimo_error = None
    for url in OVERPASS_URLS:
        try:
            # Overpass devuelve 502/504 cuando está saturado: reintentos largos
            return get_json(
                url, data={"data": query}, retries=5, backoff=60, timeout=400
            ), url
        except Exception as e:
            ultimo_error = e
            print(f"  ! {url} falló ({e}), probando el siguiente servidor")
    raise ultimo_error


def main():
    out = raw_dir(Fuente.OSM)
    files, url = [], OVERPASS_URLS[0]
    for nombre, filtro in CAPAS.items():
        dest = out / f"{nombre}.json"
        if not dest.exists():
            data, url = overpass(filtro)
            save_json(data["elements"], dest)
            print(f"[osm] {nombre}: {len(data['elements'])} elementos")
        files.append(dest)
    register(Fuente.OSM, url, files, "Infraestructuras OSM (ODbL): " + ", ".join(CAPAS))


if __name__ == "__main__":
    main()
