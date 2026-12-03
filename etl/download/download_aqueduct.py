"""WRI Aqueduct 4.0: riesgo y estrés hídrico por subcuenca (actual y proyecciones 2030-2080).

Es un ZIP global de ~260 MB. En la fase de limpieza se recorta a España y se asigna
a cada municipio la subcuenca en la que cae su centroide.
"""

from config.enums import Fuente
from config.settings import AQUEDUCT_URL
from etl.download.http_utils import download_file, raw_dir, register


def main():
    print("[aqueduct] descargando ZIP global (~260 MB)...")
    dest = download_file(AQUEDUCT_URL, raw_dir(Fuente.AQUEDUCT) / "aqueduct40.zip")
    register(
        Fuente.AQUEDUCT,
        AQUEDUCT_URL,
        [dest],
        "Aqueduct 4.0, global, estrés hídrico actual y futuro",
    )


if __name__ == "__main__":
    main()
