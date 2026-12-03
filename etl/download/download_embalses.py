"""MITECO, Boletín Hidrológico: histórico semanal de agua embalsada por embalse (1988-hoy).

Cubre "embalses cercanos" y "disponibilidad hídrica / sequías históricas" del enunciado:
% de llenado por embalse y semana, base para series temporales de reservas.
El ZIP contiene una base de datos Access (.mdb): en la limpieza se lee con
`pandas` + `pyodbc` (Windows) o `mdbtools` (Linux/Mac).

La base no trae coordenadas. Para localizar los embalses se usa la capa OSM
`embalses` (download_osm) y se cruza por nombre; la capa geográfica oficial del
Inventario de Presas y Embalses está tras un CAPTCHA (descarga manual opcional).
"""

from config.enums import Fuente
from config.settings import EMBALSES_PAGINA, EMBALSES_PATRON, MITECO_BASE
from etl.download.http_utils import download_file, find_links, raw_dir, register


def main():
    enlaces = find_links(EMBALSES_PAGINA, EMBALSES_PATRON)
    if not enlaces:
        raise RuntimeError(f"No se encontró BD-Embalses.zip en {EMBALSES_PAGINA}")
    url = MITECO_BASE + enlaces[0]
    dest = raw_dir(Fuente.EMBALSES) / "BD-Embalses.zip"
    # Se actualiza cada semana: borrar el fichero para refrescarlo
    download_file(url, dest)
    register(
        Fuente.EMBALSES,
        url,
        [dest],
        "Reservas semanales por embalse desde 1988 (Access .mdb)",
    )


if __name__ == "__main__":
    main()
