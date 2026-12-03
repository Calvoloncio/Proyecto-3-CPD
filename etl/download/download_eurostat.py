"""Eurostat: precio semestral de la electricidad para consumidores no domésticos.

- nrg_pc_205:   precio por banda de consumo (los CPD grandes están en IF/IG, >70 GWh/año).
- nrg_pc_205_c: desglose en energía, redes, impuestos.
España frente a los mercados de CPD con los que compite (PT, FR, DE, IE, NL, IT) y la UE.
Formato JSON-stat 2.0. Es dato nacional: sirve para el modelo de costes, no para
diferenciar municipios (para eso, REE por CCAA y el precio spot).
"""

from config.enums import Fuente
from config.settings import EUROSTAT_PAISES, EUROSTAT_TABLAS, EUROSTAT_URL
from etl.download.http_utils import get_json, raw_dir, register, save_json


def main():
    out = raw_dir(Fuente.EUROSTAT_PRECIOS)
    files = []
    for tabla in EUROSTAT_TABLAS:
        data = get_json(
            EUROSTAT_URL.format(tabla=tabla),
            {"format": "JSON", "lang": "EN", "geo": EUROSTAT_PAISES},
        )
        print(f"[eurostat] {tabla}: {len(data.get('value', {}))} valores")
        files.append(save_json(data, out / f"{tabla}.json"))
    register(
        Fuente.EUROSTAT_PRECIOS,
        EUROSTAT_URL,
        files,
        f"Precio electricidad no doméstica (JSON-stat), {EUROSTAT_PAISES}",
    )


if __name__ == "__main__":
    main()
