"""INE: renta, envejecimiento y nivel educativo por municipio (descarga masiva en CSV).

- Atlas de Distribución de Renta de los Hogares (ADRH):
    * renta neta/bruta media por persona y por hogar -> proxy del "PIB municipal",
      que no existe como estadística oficial.
    * indicadores demográficos: edad media, % de población >= 65 años (tasa de
      envejecimiento), % < 18, tamaño medio del hogar.
- Censo 2021 (serie anual): población de 15+ años por nivel de estudios completados
  -> "nivel educativo" (p. ej. % con educación superior = talento disponible).

Los CSV vienen separados por ';', en ISO-8859-15, con '.' como separador de miles en
algunos valores. Las filas con Distritos/Secciones informados son de sección censal: en
la limpieza se filtran las de municipio (Distritos y Secciones vacíos).
"""

from config.enums import Fuente
from config.settings import (
    INE_ADRH_TABLAS,
    INE_AGUA_PX_TABLAS,
    INE_CENSO_PX_TABLAS,
    INE_CENSO_TABLAS,
    INE_CSV_URL,
    INE_OCUPADOS_TABLAS,
    INE_PX_CSV_URL,
)
from etl.download.http_utils import download_file, raw_dir, register


def csv_completo(path):
    """El INE envía estos CSV sin Content-Length, así que un corte de conexión no se detecta
    al descargar. Se comprueba que la última fila tiene tantas columnas como la cabecera."""
    with open(path, "rb") as f:
        cabecera = f.readline()
        f.seek(max(0, path.stat().st_size - 4096))
        ultima = f.read().rstrip(b"\r\n").split(b"\n")[-1]
    return ultima.count(b";") == cabecera.count(b";")


def _descargar(fuente, tablas, url=INE_CSV_URL, intentos=3):
    """Descarga cada tabla a data/raw/<fuente>/<nombre>_<tabla>.csv y devuelve las rutas."""
    out = raw_dir(fuente)
    files = []
    for nombre, tabla in tablas.items():
        print(f"[{fuente.value}] {nombre} (tabla {tabla})")
        dest = out / f"{nombre}_{tabla}.csv"
        for intento in range(1, intentos + 1):
            download_file(url.format(tabla=tabla), dest)
            if csv_completo(dest):
                break
            print(
                f"  ! {dest.name} truncado -> se borra y se reintenta ({intento}/{intentos})"
            )
            dest.unlink()
        else:
            raise ConnectionError(f"{dest.name}: no se pudo descargar completo")
        files.append(dest)
    return files


def main():
    register(
        Fuente.INE_ADRH,
        INE_CSV_URL,
        _descargar(Fuente.INE_ADRH, INE_ADRH_TABLAS),
        "ADRH: renta media/mediana e indicadores demográficos (envejecimiento), toda España",
    )
    censo = _descargar(Fuente.INE_CENSO, INE_CENSO_TABLAS) + _descargar(
        Fuente.INE_CENSO, INE_CENSO_PX_TABLAS, INE_PX_CSV_URL
    )
    register(
        Fuente.INE_CENSO,
        INE_CSV_URL,
        censo,
        "Censo: nivel de estudios por municipio (>=50 hab.) y viviendas totales/vacías 2021 (tabla px 59531)",
    )
    register(
        Fuente.INE_OCUPADOS,
        INE_CSV_URL,
        _descargar(Fuente.INE_OCUPADOS, INE_OCUPADOS_TABLAS),
        "Censo anual: ocupados por municipio según ocupación (CNO) y actividad (CNAE), 52 provincias",
    )
    register(
        Fuente.INE_AGUA,
        INE_PX_CSV_URL,
        _descargar(Fuente.INE_AGUA, INE_AGUA_PX_TABLAS, INE_PX_CSV_URL),
        "Coste unitario del agua (€/m³) por CCAA, 2000-2024 (suministro + saneamiento)",
    )


if __name__ == "__main__":
    main()
