"""MITECO: Red Natura 2000 (LIC/ZEC y ZEPA), cartografía nacional en GML.

Restricción ambiental: construir dentro de un espacio Natura 2000 exige evaluación
ambiental adicional y suele descartar el suelo. En la limpieza (geopandas) se calcula
el % de superficie de cada municipio dentro de la Red. Se publica cada año con el año en
el nombre, así que se busca el enlace en la página de descargas.
"""

from config.enums import Fuente
from config.settings import MITECO_BASE, NATURA_PAGINA, NATURA_PATRON
from etl.download.http_utils import download_file, find_links, raw_dir, register


def main():
    enlaces = find_links(NATURA_PAGINA, NATURA_PATRON)
    if not enlaces:
        raise RuntimeError(f"No se encontró el ZIP de Natura 2000 en {NATURA_PAGINA}")
    href = enlaces[-1]  # el año más reciente
    url = href if href.startswith("http") else MITECO_BASE + href
    nombre = href.rsplit("/", 1)[-1]
    print(f"[natura2000] {nombre}")
    dest = download_file(url, raw_dir(Fuente.NATURA2000) / nombre)
    register(
        Fuente.NATURA2000, url, [dest], "Red Natura 2000 (LIC/ZEC + ZEPA), GML, MITECO"
    )


if __name__ == "__main__":
    main()
