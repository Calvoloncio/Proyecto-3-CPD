"""01_demografia: padrón, indicadores demográficos (ADRH) y nivel de estudios (Censo)."""

import glob

import pandas as pd

from etl.clean.common import guardar, leer_json, numero_es, raw

CARPETA = "01_demografia"
FUENTE_PADRON = "INE, Padrón continuo (API Tempus, tablas 2854-2909)"


def padron():
    filas = []
    for path in sorted(glob.glob(str(raw("ine_padron", "*.json")))):
        for serie in leer_json(path):
            meta = {m["T3_Variable"]: m for m in serie["MetaData"]}
            if "Municipios" not in meta:
                continue  # totales provinciales
            sexo = meta["Sexo"]["Nombre"].lower()
            for d in serie["Data"]:
                if d.get("Valor") is not None:
                    filas.append(
                        (meta["Municipios"]["Codigo"], d["Anyo"], sexo, d["Valor"])
                    )
    df = pd.DataFrame(filas, columns=["mun_code", "anio", "sexo", "valor"])
    df = (
        df.pivot_table(
            index=["mun_code", "anio"], columns="sexo", values="valor", aggfunc="first"
        )
        .rename(
            columns={"total": "poblacion", "hombres": "hombres", "mujeres": "mujeres"}
        )
        .reset_index()
    )
    df.columns.name = None
    df = df[["mun_code", "anio", "poblacion", "hombres", "mujeres"]].astype(
        {"poblacion": "Int64", "hombres": "Int64", "mujeres": "Int64"}
    )
    guardar(
        df.sort_values(["mun_code", "anio"]),
        CARPETA,
        "poblacion_padron",
        "Población empadronada a 1 de enero por municipio y año (serie larga para el forecasting).",
        FUENTE_PADRON,
        {
            "mun_code": "Código INE del municipio",
            "anio": "Año (población a 1 de enero)",
            "poblacion": "Población total",
            "hombres": "Hombres",
            "mujeres": "Mujeres",
        },
    )


def leer_ine_municipal(path, col_indicador):
    """CSV masivo del INE -> filas de nivel municipio (sin distritos ni secciones)."""
    trozos = []
    for ch in pd.read_csv(
        path, sep=";", encoding="utf-8-sig", dtype=str, chunksize=500_000
    ):
        primera = ch.columns[0]
        if "Distritos" in ch.columns:
            ch = ch[ch["Distritos"].isna() & ch["Secciones"].isna()]
        ch = ch[ch[primera].str.match(r"^\d{5} ", na=False)]
        trozos.append(
            pd.DataFrame(
                {
                    "mun_code": ch[primera].str[:5],
                    "indicador": ch[col_indicador],
                    "anio": pd.to_numeric(ch["Periodo"], errors="coerce").astype(
                        "Int64"
                    ),
                    "valor": numero_es(ch["Total"]),
                    **{
                        c: ch[c]
                        for c in ch.columns
                        if c in ("Sexo", "Edad", "Nivel de estudios")
                    },
                }
            )
        )
    return pd.concat(trozos, ignore_index=True)


INDICADORES_DEMO = {
    "Edad media de la población": "edad_media",
    "Porcentaje de población menor de 18 años": "pct_menores_18",
    "Porcentaje de población de 65 y más años": "pct_65_o_mas",
    "Tamaño medio del hogar": "tamano_medio_hogar",
    "Porcentaje de hogares unipersonales": "pct_hogares_unipersonales",
    "Porcentaje de población española": "pct_poblacion_espanola",
    "Población": "poblacion_adrh",
}


def indicadores_demograficos():
    paths = glob.glob(str(raw("ine_adrh", "indicadores_demograficos_*.csv")))
    if not paths:
        print("  ! falta indicadores_demograficos (ADRH): se omite")
        return
    df = leer_ine_municipal(paths[0], "Indicadores demográficos")
    df["indicador"] = df["indicador"].map(INDICADORES_DEMO)
    df = df.dropna(subset=["indicador"])
    df = df.pivot_table(
        index=["mun_code", "anio"], columns="indicador", values="valor", aggfunc="first"
    ).reset_index()
    df.columns.name = None
    guardar(
        df,
        CARPETA,
        "indicadores_demograficos",
        "Indicadores demográficos anuales por municipio (envejecimiento, hogares, nacionalidad).",
        "INE, Atlas de Distribución de Renta de los Hogares (tabla 30832)",
        {
            "mun_code": "Código INE del municipio",
            "anio": "Año",
            "edad_media": "Edad media de la población (años)",
            "pct_menores_18": "% de población menor de 18 años",
            "pct_65_o_mas": "% de población de 65 y más años (tasa de envejecimiento)",
            "tamano_medio_hogar": "Personas por hogar",
            "pct_hogares_unipersonales": "% de hogares de una persona",
            "pct_poblacion_espanola": "% de población con nacionalidad española",
            "poblacion_adrh": "Población según el ADRH",
        },
    )


NIVELES = {
    "Educación primaria e inferior": "primaria_o_inferior",
    "Primera etapa de Educación Secundaria y similar": "secundaria_1a_etapa",
    "Segunda etapa de Educación Secundaria y Educación Postsecundaria no Superior": "secundaria_2a_etapa",
    "Educación superior": "superior",
    "Total": "total",
}


def nivel_estudios():
    paths = sorted(glob.glob(str(raw("ine_censo", "estudios_*.csv"))))
    if not paths:
        print("  ! faltan las tablas de estudios del Censo: se omite")
        return
    partes = []
    for p in paths:
        d = leer_ine_municipal(p, "Nivel de estudios")
        # La tabla de municipios pequeños no desglosa por sexo/edad: filtrar solo si existe
        if "Sexo" in d:
            d = d[d["Sexo"] == "Total"]
        if "Edad" in d:
            d = d[d["Edad"].str.startswith("15 y m", na=False)]
        partes.append(d)
    df = pd.concat(partes).drop_duplicates(["mun_code", "anio", "indicador"])
    df["indicador"] = df["indicador"].map(NIVELES)
    df = df.pivot_table(
        index=["mun_code", "anio"], columns="indicador", values="valor", aggfunc="first"
    ).reset_index()
    df.columns.name = None
    for c in [
        "primaria_o_inferior",
        "secundaria_1a_etapa",
        "secundaria_2a_etapa",
        "superior",
    ]:
        if c in df:
            df[f"pct_{c}"] = (100 * df[c] / df["total"]).round(2)
    df = df.rename(columns={"total": "poblacion_15_o_mas"})
    guardar(
        df,
        CARPETA,
        "nivel_estudios",
        "Población de 15 y más años por nivel de estudios terminados (municipios ≥50 hab.).",
        "INE, Censo anual de población (tablas 66620 y 66623)",
        {
            "mun_code": "Código INE del municipio",
            "anio": "Año",
            "poblacion_15_o_mas": "Población de 15 y más años",
            "primaria_o_inferior": "Personas con primaria o inferior",
            "secundaria_1a_etapa": "Personas con 1.ª etapa de secundaria (ESO)",
            "secundaria_2a_etapa": "Personas con bachillerato / FP media",
            "superior": "Personas con estudios superiores",
            "pct_primaria_o_inferior": "% primaria o inferior",
            "pct_secundaria_1a_etapa": "% 1.ª etapa de secundaria",
            "pct_secundaria_2a_etapa": "% 2.ª etapa de secundaria",
            "pct_superior": "% con estudios superiores (talento disponible)",
        },
    )


def main():
    padron()
    indicadores_demograficos()
    nivel_estudios()


if __name__ == "__main__":
    main()
