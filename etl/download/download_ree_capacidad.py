"""REE: capacidad de acceso para DEMANDA en los nudos de la red de transporte (RdT).

Es el dato más determinante para un CPD: cuántos MW de consumo se pueden conectar
todavía en cada nudo, tanto directamente a la RdT como a la red de distribución (RdD)
que cuelga de él. REE lo publica cada mes (Circular CNMC 1/2024) con la fecha en el
nombre del fichero, así que se busca el enlace en la página y se guarda con su fecha:
al relanzar cada mes se va acumulando un histórico.

- CSV:  una fila por nudo (~950), separador ';', cabecera en dos filas.
- XLSX: lo mismo + diccionario de zonas con capacidad compartida.

Los nudos no traen coordenadas: en la limpieza se geolocalizan cruzando el nombre y la
tensión con las subestaciones de OSM (download_osm).
"""

from config.enums import Fuente
from config.settings import REE_BASE, REE_CAPACIDAD_PAGINA, REE_CAPACIDAD_PATRON
from etl.download.http_utils import download_file, find_links, raw_dir, register


def main():
    out = raw_dir(Fuente.REE_CAPACIDAD)
    enlaces = find_links(REE_CAPACIDAD_PAGINA, REE_CAPACIDAD_PATRON)
    if not enlaces:
        raise RuntimeError(
            f"No se encontró el CSV/XLSX de capacidad en {REE_CAPACIDAD_PAGINA}"
        )
    files = []
    for href in enlaces:
        nombre = href.rsplit("/", 1)[-1]
        print(f"[ree_capacidad] {nombre}")
        files.append(download_file(REE_BASE + href, out / nombre))
    register(
        Fuente.REE_CAPACIDAD,
        REE_CAPACIDAD_PAGINA,
        list(out.glob("*GRT_demanda.*")),
        "Capacidad de acceso de demanda por nudo de la RdT (MW), publicación mensual",
    )


if __name__ == "__main__":
    main()
