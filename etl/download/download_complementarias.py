"""Fuentes complementarias para los filtros de la web (añadidas el 2026-12-01).

- alquiler:    MIVAU, SERPAVI. Precio del alquiler (€/m² y €/mes) por municipio, 2011-2024.
- suelo:       MIVAU, Estadística de precios de suelo urbano. €/m² por provincia y tramo de
               tamaño de municipio, y por municipio para los de más de 50.000 habitantes.
- banda_ancha: Ministerio para la Transformación Digital. % de cobertura por tecnología y
               velocidad (fibra, 5G...) por municipio, 2021-2025.
- movilidad:   Mitma, estudio de movilidad con big data. Viajes de "movilidad obligada"
               (residencia -> trabajo/estudio) entre distritos, por mes, y la relación oficial
               de sus zonas con los códigos INE.

No incluye las zonas inundables del SNCZI: su página de descarga tiene un control anti-bots
(ALTCHA) y hay que bajarlas a mano a data/raw/snczi/ (ver docs/fuentes_datos.md).
"""

import re
import urllib.request

from config.enums import Fuente
from config.settings import (
    BANDA_ANCHA_URLS,
    MOVILIDAD_BASE,
    MOVILIDAD_FICHEROS,
    SERPAVI_PAGINA,
    SERPAVI_PATRON,
    SUELO_TABLAS,
    SUELO_XLS_URL,
    USER_AGENT,
)
from etl.download.http_utils import download_file, raw_dir, register


def _html(url):
    # La web del MIVAU rechaza peticiones sin un User-Agent de navegador
    req = urllib.request.Request(
        url, headers={"User-Agent": f"Mozilla/5.0 ({USER_AGENT})"}
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def alquiler():
    enlaces = re.findall(SERPAVI_PATRON, _html(SERPAVI_PAGINA))
    if not enlaces:
        raise RuntimeError(
            "no se encontró el .xlsx de SERPAVI en la página (¿ha cambiado?)"
        )
    out = raw_dir(Fuente.ALQUILER)
    f = download_file(enlaces[0], out / "serpavi_2011_2024.xlsx")
    register(
        Fuente.ALQUILER,
        enlaces[0],
        [f],
        "SERPAVI: precio del alquiler por municipio, 2011-2024",
    )


def suelo():
    out = raw_dir(Fuente.SUELO)
    files = [
        download_file(SUELO_XLS_URL.format(tabla=t), out / f"{n}_{t}.xls")
        for n, t in SUELO_TABLAS.items()
    ]
    register(
        Fuente.SUELO,
        SUELO_XLS_URL,
        files,
        "Precio medio del m² de suelo urbano: CCAA/provincias, tramos de municipio y municipios >50.000 hab.",
    )


def banda_ancha():
    out = raw_dir(Fuente.BANDA_ANCHA)
    files = [download_file(u, out / f"{n}.xlsx") for n, u in BANDA_ANCHA_URLS.items()]
    register(
        Fuente.BANDA_ANCHA,
        list(BANDA_ANCHA_URLS.values())[0],
        files,
        "Cobertura de banda ancha por municipio (fibra, 5G...), 2021-2025",
    )


def movilidad():
    out = raw_dir(Fuente.MOVILIDAD)
    files = [
        download_file(MOVILIDAD_BASE + ruta, out / nombre)
        for nombre, ruta in MOVILIDAD_FICHEROS.items()
    ]
    register(
        Fuente.MOVILIDAD,
        MOVILIDAD_BASE,
        files,
        "Movilidad obligada (residencia -> trabajo/estudio) entre distritos Mitma + relación con códigos INE",
    )


def main():
    for paso in (alquiler, suelo, banda_ancha, movilidad):
        print(f"[{paso.__name__}]")
        paso()


if __name__ == "__main__":
    main()
