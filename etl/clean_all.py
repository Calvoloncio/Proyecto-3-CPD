"""Capa Plata: convierte data/raw (Bronce) en Parquet limpio y tipado en data/silver.

python -m etl.clean_all              # todas las fuentes (sin la tabla del modelo)
python -m etl.clean_all energia      # solo algunas
python -m etl.clean_all features     # tabla del modelo (paso de Oro, lee de Plata)
python -m etl.clean_all --csv        # además, copia en CSV en data/clean (Excel)
python -m etl.clean_all --csv --zip  # + entregables/dataset_cpd_espana_<fecha>.zip
"""

import json
import sys
import time
import traceback
import zipfile
from datetime import date

import pandas as pd

from config.settings import CLEAN_DIR, ROOT_DIR, SILVER_DIR
from etl.clean import (
    build_features,
    clean_agua,
    clean_clima,
    clean_complementarias,
    clean_demografia,
    clean_empleo_vivienda,
    clean_energia,
    clean_infraestructuras,
    clean_maestro,
    clean_socioeconomico,
    common,
)
from etl.clean.common import CATALOGO_PATH

PASOS = {
    "maestro": clean_maestro,
    "demografia": clean_demografia,
    "socioeconomico": clean_socioeconomico,
    "empleo_vivienda": clean_empleo_vivienda,
    "complementarias": clean_complementarias,
    "energia": clean_energia,
    "agua": clean_agua,
    "clima": clean_clima,
    "infraestructuras": clean_infraestructuras,
    "features": build_features,
}
# La tabla del modelo ya es capa Oro: solo se ejecuta si se pide por nombre.
PASOS_PLATA = [p for p in PASOS if p != "features"]

CARPETAS = {
    "00_maestro": "Tabla maestra de municipios (clave `mun_code`) y polígonos para mapas",
    "01_demografia": "Población, envejecimiento, hogares y nivel de estudios",
    "02_socioeconomico": "Renta, paro, ocupados por ocupación/actividad y viviendas vacías",
    "03_energia": "Demanda, generación, renovables, CO2, precios, capacidad de red, subestaciones",
    "04_agua": "Estrés hídrico, embalses y coste del agua por CCAA",
    "05_clima": "Series diarias, resúmenes anuales y climatología por municipio",
    "06_telecomunicaciones": "CPDs existentes, puntos neutros (IXP) y cables submarinos",
    "07_logistica": "Autopistas, aeropuertos, puertos y ferrocarril de mercancías",
    "08_riesgos": "Terremotos",
    "09_ambiental": "Red Natura 2000",
    "10_tabla_modelo": "Tabla final: una fila por municipio con todas las variables",
}


def diccionario_y_leeme():
    cat = json.loads(CATALOGO_PATH.read_text(encoding="utf-8"))
    filas = [
        {
            "carpeta": v["carpeta"],
            "archivo": v["archivo"],
            "columna": c,
            "descripcion": d,
            "fuente": v["fuente"],
        }
        for v in cat.values()
        for c, d in v["columnas"].items()
    ]
    pd.DataFrame(filas).to_parquet(
        SILVER_DIR / "diccionario_datos.parquet", index=False
    )
    if common.EXPORTAR_CSV:
        pd.DataFrame(filas).to_csv(
            CLEAN_DIR / "diccionario_datos.csv", index=False, encoding="utf-8-sig"
        )

    lin = [
        "# Capa Plata: viabilidad de un CPD por municipio (España)",
        "",
        f"Generado el {date.today():%d/%m/%Y} con `python -m etl.clean_all` a partir de `data/raw` (Bronce).",
        "",
        "## Cómo usarlo",
        "",
        "- Cada tabla es un **Parquet** (zstd) con tipos ya fijados: `pd.read_parquet(f)` o, en DuckDB, "
        "`SELECT * FROM 'data/silver/01_demografia/poblacion_padron.parquet'`.",
        "- La clave común es **`mun_code`** (código INE de 5 dígitos, texto).",
        "- Fechas: `fecha` es tipo fecha; `fecha_hora_utc` es timestamp en UTC.",
        "- Validación: `python -m etl.validate_silver`.",
        "- Las tablas por CCAA se unen con `ree_geo_id`; las de clima, con `celda_clima` (ambas en `00_maestro/municipios.csv`).",
        "- `diccionario_datos.parquet` describe cada columna de cada tabla.",
        "",
        "## Carpetas",
        "",
    ]
    for carpeta, d in CARPETAS.items():
        lin.append(f"### {carpeta}\n{d}\n")
        lin.append("| Archivo | Filas | Contenido | Fuente |\n|---|---:|---|---|")
        for v in sorted(
            (v for v in cat.values() if v["carpeta"] == carpeta),
            key=lambda v: v["archivo"],
        ):
            filas_txt = (
                f"{v['filas']:,}".replace(",", ".") if v["filas"] is not None else ""
            )
            lin.append(
                f"| `{v['archivo']}` | {filas_txt} | {v['descripcion']} | {v['fuente']} |"
            )
        lin.append("")
    lin += [
        "## Limitaciones principales",
        "",
        "- Energía (demanda, generación) solo existe por CCAA; no hay consumo eléctrico municipal abierto.",
        "- Las coordenadas de los nudos de REE y de los embalses se obtienen casando nombres con OSM: "
        "revisa las filas sin coordenadas.",
        "- Paro: el SEPE oculta valores 1-4 (`<5`); se han imputado como 2.",
        "- Indicadores demográficos del ADRH (edad media, % ≥65, tamaño del hogar): el CSV de Bronce "
        "está truncado (solo provincias 01-19). Relanzar `python -m etl.download_all ine_extra` y "
        "volver a ejecutar `python -m etl.clean_all demografia`.",
        "- Nivel de estudios: solo municipios de 50 habitantes o más.",
        "- Distancias en línea recta desde un punto interior del municipio.",
        "- Pendiente de añadir a mano: zonas inundables (SNCZI), cobertura de fibra/5G, precio del suelo, IBI/IAE.",
        "",
        "Detalle de cada fuente: `docs/fuentes_datos.md` del repositorio.",
    ]
    (SILVER_DIR / "LEEME.md").write_text("\n".join(lin), encoding="utf-8")


def comprimir():
    dest = ROOT_DIR / "entregables" / f"dataset_cpd_espana_{date.today():%Y%m%d}.zip"
    dest.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(CLEAN_DIR.rglob("*")):
            if p.is_file() and not p.name.startswith("_"):
                z.write(p, "dataset_cpd_espana/" + p.relative_to(CLEAN_DIR).as_posix())
    print(f"ZIP: {dest} ({dest.stat().st_size / 1e6:.0f} MB)")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    common.EXPORTAR_CSV = "--csv" in sys.argv
    fallos = []
    for nombre in args or PASOS_PLATA:
        print(f"\n===== {nombre} =====")
        t = time.time()
        try:
            PASOS[nombre].main()
        except Exception:
            traceback.print_exc()
            fallos.append(nombre)
        print(f"  ({time.time() - t:.0f} s)")
    diccionario_y_leeme()
    print("\nFallos:", ", ".join(fallos) or "ninguno")
    if "--zip" in sys.argv:
        comprimir()


if __name__ == "__main__":
    main()
