"""PeeringDB: puntos neutros de Internet (IXP) y CPDs existentes en España.

- ix:    puntos neutros (CATNIX, ESpanix, DE-CIX Madrid...) -> distancia a nodos principales.
- fac:   data centers con coordenadas -> etiquetas "positivas" para el modelo de ML.
- ixfac: qué IXP está presente en qué CPD (para geolocalizar los IXP).
"""

from config.enums import Fuente
from config.settings import PEERINGDB_URL
from etl.download.http_utils import get_json, raw_dir, register, save_json


def main():
    out = raw_dir(Fuente.PEERINGDB)
    files = []
    for objeto, params in [
        ("ix", {"country": "ES"}),
        ("fac", {"country": "ES"}),
        ("ixfac", {"country": "ES"}),
    ]:
        data = get_json(PEERINGDB_URL.format(objeto=objeto), params)["data"]
        print(f"[peeringdb] {objeto}: {len(data)} registros")
        files.append(save_json(data, out / f"{objeto}_es.json"))
    register(
        Fuente.PEERINGDB,
        PEERINGDB_URL,
        files,
        "IXPs, CPDs y relación IXP-CPD en España",
    )


if __name__ == "__main__":
    main()
