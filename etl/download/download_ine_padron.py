"""INE: población por municipio y sexo (padrón continuo), últimos N años.

Una tabla por provincia (ids en config.settings.INE_PADRON_TABLAS). Sirve para
población, evolución demográfica y, cruzado con la superficie, densidad.
"""

from config.enums import Fuente
from config.settings import (
    INE_DATOS_TABLA_URL,
    INE_PADRON_TABLAS,
    INE_PADRON_ULTIMOS_ANIOS,
)
from etl.download.http_utils import get_json, raw_dir, register, save_json


def main():
    out = raw_dir(Fuente.INE_PADRON)
    files = []
    for i, tabla in enumerate(INE_PADRON_TABLAS, 1):
        dest = out / f"padron_tabla_{tabla}.json"
        if dest.exists():
            files.append(dest)
            continue
        data = get_json(
            INE_DATOS_TABLA_URL.format(tabla=tabla),
            # tip=AM añade MetaData con el código INE del municipio (clave de unión)
            {"nult": INE_PADRON_ULTIMOS_ANIOS, "tip": "AM"},
        )
        provincia = data[0]["Nombre"].split(".")[0] if data else "?"
        print(
            f"[ine] {i:2}/{len(INE_PADRON_TABLAS)} tabla {tabla}: {provincia} ({len(data)} series)"
        )
        files.append(save_json(data, dest))
    register(
        Fuente.INE_PADRON,
        INE_DATOS_TABLA_URL,
        files,
        f"Padrón municipal, {len(files)} tablas provinciales, últimos {INE_PADRON_ULTIMOS_ANIOS} años",
    )


if __name__ == "__main__":
    main()
