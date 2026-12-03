"""02_socioeconomico (ampliación): ocupados por municipio y viviendas vacías (INE).

- Ocupados por ocupación y por actividad económica (Censo anual, 2021-2024): una tabla del
  INE por provincia y variable en data/raw/ine_ocupados/. Sirve para el filtro de
  "trabajadores especializados" (directivos/técnicos; sector J = información y comunicaciones).
- Viviendas totales y vacías por municipio (Censo 2021): filtro de "viviendas disponibles".
  El INE solo publica los municipios con suficiente tamaño (~3.200).
"""

import glob
import re

import pandas as pd

from etl.clean.common import guardar, normalizar, numero_es, raw

CARPETA = "02_socioeconomico"
F_OCUP = "INE, Censo anual de población: ocupados por municipio (tablas 70016-70171)"


def _slug(texto):
    """'Directores/gerentes y profesionales...' -> 'directores_gerentes_y_profesionales...'"""
    return re.sub(r"_+", "_", normalizar(texto).lower().replace(" ", "_")).strip("_")[
        :60
    ]


def _ocupados(patron, col_categoria):
    """Lee las 52 tablas provinciales de un tipo -> filas de municipio, ambos sexos."""
    trozos = []
    for p in sorted(glob.glob(str(raw("ine_ocupados", patron)))):
        d = pd.read_csv(p, sep=";", encoding="utf-8-sig", dtype=str)
        d = d.rename(
            columns={"Period": "Periodo"}
        )  # 2 de las tablas del INE la llaman así
        d = d[d["Municipios"].notna() & d["Secciones"].isna() & (d["Sexo"] == "Total")]
        trozos.append(
            pd.DataFrame(
                {
                    "mun_code": d["Municipios"].str[:5],
                    "anio": pd.to_numeric(d["Periodo"]).astype("Int64"),
                    # Son recuentos enteros. Casi todas las tablas usan "2.216" pero las de 2 provincias
                    # (p. ej. Santa Cruz de Tenerife) vienen en formato inglés "2,216": se quita
                    # cualquier separador para no leer los miles como decimales.
                    "categoria": d[col_categoria],
                    "valor": pd.to_numeric(
                        d["Total"].str.replace(r"[.,]", "", regex=True), errors="coerce"
                    ),
                }
            )
        )
    if not trozos:
        return None
    df = pd.concat(trozos, ignore_index=True).drop_duplicates(
        ["mun_code", "anio", "categoria"]
    )
    return df


def ocupados():
    oc = _ocupados("ocupacion_*.csv", "Ocupación")
    ac = _ocupados("actividad_*.csv", "Actividad económica")
    if oc is None or ac is None:
        print(
            "  ! faltan las tablas de ocupados (python -m etl.download_all ine_extra): se omite"
        )
        return
    oc["categoria"] = "ocup_" + oc["categoria"].map(_slug)
    ac["categoria"] = "act_" + ac["categoria"].map(_slug)
    largo = pd.concat([oc, ac])
    df = largo.pivot_table(
        index=["mun_code", "anio"], columns="categoria", values="valor", aggfunc="first"
    ).reset_index()
    df.columns.name = None
    df = df.rename(columns={"ocup_total": "ocupados_total"}).drop(
        columns="act_total_cnae", errors="ignore"
    )

    # Indicadores para la web: % de ocupados cualificados y % en el sector TIC (CNAE J)
    cualif = [c for c in df if c.startswith("ocup_directores")]
    tic = [c for c in df if c.startswith("act_j_")]
    if cualif:
        df["pct_ocupados_cualificados"] = (
            100 * df[cualif[0]] / df["ocupados_total"]
        ).round(2)
    if tic:
        df["pct_ocupados_tic"] = (100 * df[tic[0]] / df["ocupados_total"]).round(2)
    desc = {
        "mun_code": "Código INE del municipio",
        "anio": "Año (a 1 de enero)",
        "ocupados_total": "Población ocupada residente en el municipio",
        "pct_ocupados_cualificados": "% de ocupados directivos, profesionales o técnicos de nivel medio/alto",
        "pct_ocupados_tic": "% de ocupados en información y comunicaciones (CNAE J)",
    }
    desc.update(
        {
            c: "Ocupados por ocupación (CNO, grandes grupos)"
            for c in df
            if c.startswith("ocup_")
        }
    )
    desc.update(
        {
            c: "Ocupados por actividad económica (CNAE, sección)"
            for c in df
            if c.startswith("act_")
        }
    )
    guardar(
        df,
        CARPETA,
        "ocupados_municipio",
        "Población ocupada residente por municipio, según ocupación y actividad económica "
        "(Censo anual 2021-2024). Base del filtro de trabajadores especializados.",
        F_OCUP,
        desc,
    )


CONSUMO = {
    "Viviendas totales": "viviendas_totales",
    "Viviendas vacías": "viviendas_vacias",
    "Viviendas de uso esporádico": "viviendas_uso_esporadico",
    "Mediana consumo anual": "mediana_consumo_kwh",
}


def viviendas():
    paths = glob.glob(str(raw("ine_censo", "viviendas_vacias_mun_*.csv")))
    if not paths:
        print("  ! falta la tabla de viviendas vacías (INE 59531): se omite")
        return
    d = pd.read_csv(paths[0], sep=";", encoding="utf-8-sig", dtype=str)
    # Los códigos xx999 ("Resto de <provincia>") agregan los municipios pequeños: no son municipios
    d = d[
        d["Municipios"].str.match(r"^\d{5} ", na=False)
        & ~d["Municipios"].str[2:5].eq("999")
        & d["Consumo eléctrico"].isin(CONSUMO)
    ]
    d = pd.DataFrame(
        {
            "mun_code": d["Municipios"].str[:5],
            "indicador": d["Consumo eléctrico"].map(CONSUMO),
            "valor": numero_es(d["Total"]),
        }
    )
    df = d.pivot_table(
        index="mun_code", columns="indicador", values="valor", aggfunc="first"
    ).reset_index()
    df.columns.name = None
    df["pct_viviendas_vacias"] = (
        100 * df["viviendas_vacias"] / df["viviendas_totales"]
    ).round(2)
    df.insert(1, "anio", 2021)
    guardar(
        df,
        CARPETA,
        "viviendas_municipio",
        "Viviendas totales, vacías y de uso esporádico por municipio según el consumo eléctrico "
        "(Censo 2021). Solo los ~3.200 municipios que publica el INE.",
        "INE, Censos de Población y Viviendas 2021 (tabla 59531)",
        {
            "mun_code": "Código INE del municipio",
            "anio": "Año del censo",
            "viviendas_totales": "Viviendas totales",
            "viviendas_vacias": "Viviendas sin consumo eléctrico en un año",
            "viviendas_uso_esporadico": "Viviendas con consumo muy bajo (uso esporádico)",
            "mediana_consumo_kwh": "Mediana del consumo eléctrico anual por vivienda (kWh)",
            "pct_viviendas_vacias": "% de viviendas vacías (oferta potencial para trabajadores)",
        },
    )


def main():
    ocupados()
    viviendas()


if __name__ == "__main__":
    main()
