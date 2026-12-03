"""SEPE: paro registrado mensual por municipio (total, por sexo, edad y sector).

Un CSV por año (~10 MB). El del año en curso se publica a medida que avanza: si aún no
existe (404) se omite sin error. Unión por código de municipio (INE, 5 dígitos).
"""

import urllib.error

from config.enums import Fuente
from config.settings import SEPE_ANIOS, SEPE_PARO_URL
from etl.download.http_utils import download_file, raw_dir, register


def main():
    out = raw_dir(Fuente.SEPE_PARO)
    files = []
    for anio in SEPE_ANIOS:
        try:
            files.append(
                download_file(
                    SEPE_PARO_URL.format(anio=anio), out / f"paro_municipios_{anio}.csv"
                )
            )
            print(f"[sepe] {anio} OK")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            print(f"[sepe] {anio}: aún no publicado (404), se omite")
    register(
        Fuente.SEPE_PARO,
        SEPE_PARO_URL,
        files,
        f"Paro registrado mensual por municipio, {SEPE_ANIOS}",
    )


if __name__ == "__main__":
    main()
