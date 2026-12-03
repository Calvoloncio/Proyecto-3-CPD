"""02_socioeconomico: renta de los hogares (ADRH) y paro registrado (SEPE)."""

import glob

import pandas as pd

from etl.clean.clean_demografia import leer_ine_municipal
from etl.clean.common import guardar, raw

CARPETA = "02_socioeconomico"

INDICADORES_RENTA = {
    "Renta neta media por persona": "renta_neta_media_persona",
    "Renta neta media por hogar": "renta_neta_media_hogar",
    "Renta bruta media por persona": "renta_bruta_media_persona",
    "Renta bruta media por hogar": "renta_bruta_media_hogar",
    "Media de la renta por unidad de consumo": "renta_media_unidad_consumo",
    "Mediana de la renta por unidad de consumo": "renta_mediana_unidad_consumo",
}


def renta():
    paths = glob.glob(str(raw("ine_adrh", "renta_media_mediana_*.csv")))
    if not paths:
        print("  ! falta la renta (ADRH): se omite")
        return
    df = leer_ine_municipal(paths[0], "Indicadores de renta media")
    df["indicador"] = df["indicador"].map(INDICADORES_RENTA)
    df = df.dropna(subset=["indicador"])
    df = df.pivot_table(
        index=["mun_code", "anio"], columns="indicador", values="valor", aggfunc="first"
    ).reset_index()
    df.columns.name = None
    guardar(
        df,
        CARPETA,
        "renta_hogares",
        "Renta media y mediana de los hogares por municipio y año (proxy del PIB municipal).",
        "INE, Atlas de Distribución de Renta de los Hogares (tabla 30824)",
        {
            "mun_code": "Código INE del municipio",
            "anio": "Año de los ingresos",
            **{v: f"{k} (€)" for k, v in INDICADORES_RENTA.items()},
        },
    )


COLUMNAS_PARO = {
    "total Paro Registrado": "paro_total",
    "Paro hombre edad < 25": "paro_hombres_menos_25",
    "Paro hombre edad 25 -45": "paro_hombres_25_44",
    "Paro hombre edad >=45": "paro_hombres_45_o_mas",
    "Paro mujer edad < 25": "paro_mujeres_menos_25",
    "Paro mujer edad 25 -45": "paro_mujeres_25_44",
    "Paro mujer edad >=45": "paro_mujeres_45_o_mas",
    "Paro Agricultura": "paro_agricultura",
    "Paro Industria": "paro_industria",
    "Paro Construcción": "paro_construccion",
    "Paro Servicios": "paro_servicios",
    "Paro Sin empleo Anterior": "paro_sin_empleo_anterior",
}


def paro():
    partes = []
    for p in sorted(glob.glob(str(raw("sepe_paro", "*.csv")))):
        d = pd.read_csv(p, sep=";", encoding="latin-1", skiprows=1, dtype=str)
        d.columns = [c.strip() for c in d.columns]
        d = d[d["Codigo Municipio"].str.match(r"^\d{4,5}$", na=False)]
        out = pd.DataFrame(
            {
                "mun_code": d["Codigo Municipio"].str.zfill(5),
                "fecha": pd.to_datetime(d["Código mes"], format="%Y%m").dt.strftime(
                    "%Y-%m-01"
                ),
            }
        )
        for orig, nuevo in COLUMNAS_PARO.items():
            # El SEPE oculta los valores 1-4 como "<5" (secreto estadístico): se imputan como 2
            v = d[orig].str.strip().replace("<5", "2")
            out[nuevo] = pd.to_numeric(v, errors="coerce").astype("Int64")
        partes.append(out)
    if not partes:
        print("  ! no hay CSV del SEPE: se omite")
        return
    df = pd.concat(partes, ignore_index=True).drop_duplicates(["mun_code", "fecha"])
    guardar(
        df.sort_values(["mun_code", "fecha"]),
        CARPETA,
        "paro_registrado_mensual",
        "Paro registrado mensual por municipio, sexo, edad y sector. Los valores '<5' "
        "del SEPE se han imputado como 2.",
        "SEPE, Paro registrado por municipios (datos abiertos)",
        {
            "mun_code": "Código INE del municipio",
            "fecha": "Mes (primer día del mes)",
            **{
                v: f"Parados registrados: {k.replace('Paro ', '').strip()}"
                for k, v in COLUMNAS_PARO.items()
            },
        },
    )


def main():
    renta()
    paro()


if __name__ == "__main__":
    main()
