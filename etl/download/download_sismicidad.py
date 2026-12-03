"""Catálogo de terremotos (EMSC, servicio FDSN estándar; integra los datos del IGN).

Se pide por año y por zona (península+Baleares y Canarias) para no superar el límite
de eventos por consulta. En la limpieza se calcula, por municipio, el nº de terremotos
y la magnitud máxima en un radio (p. ej. 50 km) como indicador de riesgo sísmico.

Nota: es sismicidad observada, no peligrosidad normativa. El mapa oficial de
peligrosidad (aceleración básica, NCSE-02 / IGN 2015) va como fuente manual.
"""

from config.enums import Fuente
from config.settings import (
    EMSC_FDSN_URL,
    SISMICIDAD_ANIOS,
    SISMICIDAD_MAG_MIN,
    SISMICIDAD_ZONAS,
)
from etl.download.http_utils import get_json, raw_dir, register, save_json


def main():
    out = raw_dir(Fuente.SISMICIDAD)
    files = []
    for zona, minlat, maxlat, minlon, maxlon in SISMICIDAD_ZONAS:
        for anio in SISMICIDAD_ANIOS:
            dest = out / zona / f"eventos_{anio}.json"
            if not dest.exists():
                params = {
                    "format": "json",
                    "minmag": SISMICIDAD_MAG_MIN,
                    "limit": 20000,
                    "starttime": f"{anio}-01-01",
                    "endtime": f"{anio + 1}-01-01",
                    "minlat": minlat,
                    "maxlat": maxlat,
                    "minlon": minlon,
                    "maxlon": maxlon,
                }
                try:
                    data = get_json(EMSC_FDSN_URL, params, backoff=20)
                except Exception as e:
                    # FDSN responde 204 (sin contenido) si no hay eventos
                    if "Expecting value" in str(e):
                        data = {"features": []}
                    else:
                        raise
                eventos = [
                    {"id": f["id"], **f["properties"]} for f in data.get("features", [])
                ]
                save_json(eventos, dest)
                print(
                    f"[sismicidad] {zona} {anio}: {len(eventos)} eventos M>={SISMICIDAD_MAG_MIN}"
                )
            files.append(dest)
    register(
        Fuente.SISMICIDAD,
        EMSC_FDSN_URL,
        files,
        f"Terremotos M>={SISMICIDAD_MAG_MIN}, {SISMICIDAD_ANIOS[0]}-{SISMICIDAD_ANIOS[-1]}, EMSC/IGN",
    )


if __name__ == "__main__":
    main()
