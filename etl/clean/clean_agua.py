"""04_agua: estrés hídrico (WRI Aqueduct) por municipio, reservas de embalses y embalses OSM."""

import shutil
import tempfile
import zipfile

import numpy as np
import pandas as pd

from etl.clean.common import guardar, municipios, normalizar, puntos_osm, raw

CARPETA = "04_agua"
GDB = "/vsizip/{zip}/Aqueduct40_waterrisk_download_Y2023M07D05/GDB/Aq40_Y2023D07M05.gdb"

INDICADORES = {
    "bws": "estres_hidrico",
    "bwd": "agotamiento_hidrico",
    "iav": "variabilidad_interanual",
    "sev": "variabilidad_estacional",
    "gtd": "descenso_freatico",
    "rfr": "riesgo_inundacion_fluvial",
    "cfr": "riesgo_inundacion_costera",
    "drr": "riesgo_sequia",
    "w_awr_def_tot": "riesgo_hidrico_global",
}


def aqueduct():
    import geopandas as gpd

    zp = raw("aqueduct", "aqueduct40.zip")
    if not zp.exists():
        print("  ! falta Aqueduct: se omite")
        return
    m = municipios()
    puntos = gpd.GeoDataFrame(
        m[["mun_code"]], geometry=gpd.points_from_xy(m["lon"], m["lat"]), crs=4326
    )
    bbox = (-18.5, 27.4, 4.6, 44.0)

    base = gpd.read_file(
        GDB.format(zip=zp.as_posix()), layer="baseline_annual", bbox=bbox
    )
    base = base[base["gid_0"] == "ESP"]
    cols = {}
    for k, nombre in INDICADORES.items():
        for suf, sal in (("_score", "_score"), ("_label", "_categoria")):
            c = f"{k}{suf}"
            if c in base:
                cols[c] = nombre + sal
        if f"{k}_raw" in base and k in ("bws", "bwd"):
            cols[f"{k}_raw"] = nombre + "_ratio"
    j = gpd.sjoin(
        puntos, base[["pfaf_id", "geometry", *cols]], how="left", predicate="within"
    )
    j = j.drop_duplicates("mun_code").rename(columns=cols)
    for c in j.columns:
        if c.endswith(("_score", "_ratio")):
            j[c] = j[c].where(j[c] > -9999)  # -9999 = sin dato

    fut = gpd.read_file(GDB.format(zip=zp.as_posix()), layer="future_annual", bbox=bbox)
    fcols = {
        f"{esc}{a}_ws_x_s": f"estres_hidrico_{nom}_{2000 + int(a)}_score"
        for esc, nom in (
            ("bau", "tendencial"),
            ("opt", "optimista"),
            ("pes", "pesimista"),
        )
        for a in ("30", "50", "80")
    }
    fcols = {k: v for k, v in fcols.items() if k in fut}
    jf = gpd.sjoin(
        puntos, fut[["geometry", *fcols]], how="left", predicate="within"
    ).drop_duplicates("mun_code")
    jf = jf.rename(columns=fcols)
    for c in fcols.values():
        jf[c] = jf[c].where(jf[c] > -9999)

    out = pd.DataFrame(
        j.drop(columns=["geometry", "index_right"], errors="ignore")
    ).merge(pd.DataFrame(jf[["mun_code", *fcols.values()]]), on="mun_code", how="left")
    desc = {
        "mun_code": "Código INE del municipio",
        "pfaf_id": "Subcuenca HydroBASINS (Pfafstetter)",
    }
    for c in out.columns:
        if c.endswith("_score"):
            desc[c] = "Puntuación 0 (bajo) - 5 (extremadamente alto)"
        elif c.endswith("_categoria"):
            desc[c] = "Categoría textual de Aqueduct"
        elif c.endswith("_ratio"):
            desc[c] = "Valor bruto (demanda / disponibilidad)"
    guardar(
        out,
        CARPETA,
        "estres_hidrico_municipio",
        "Indicadores de riesgo hídrico de la subcuenca donde está cada municipio: actuales y "
        "proyecciones de estrés hídrico 2030/2050/2080 en tres escenarios. -9999 convertido a vacío.",
        "WRI Aqueduct 4.0 (CC BY 4.0)",
        desc,
    )


def embalses():
    zp = raw("embalses", "BD-Embalses.zip")
    if not zp.exists():
        print("  ! falta BD-Embalses: se omite")
        return
    from access_parser import AccessParser

    tmp = tempfile.mkdtemp(prefix="embalses_")
    try:
        with zipfile.ZipFile(zp) as z:
            mdb = z.extract("BD-Embalses.mdb", tmp)
        db = AccessParser(mdb)
        tabla = next(t for t in db.catalog if t.startswith("T_Datos"))
        d = pd.DataFrame(db.parse_table(tabla))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    def num(s):
        return pd.to_numeric(
            s.astype(str).str.replace(",", ".", regex=False), errors="coerce"
        )

    df = pd.DataFrame(
        {
            "fecha": pd.to_datetime(d["FECHA"]).dt.strftime("%Y-%m-%d"),
            "cuenca": d["AMBITO_NOMBRE"],
            "embalse": d["EMBALSE_NOMBRE"],
            "capacidad_hm3": num(d["AGUA_TOTAL"]),
            "reserva_hm3": num(d["AGUA_ACTUAL"]),
            "uso_electrico": num(d["ELECTRICO_FLAG"])
            .eq(1)
            .map({True: "si", False: "no"}),
        }
    )
    # Capacidad 0 = sin dato en el boletín (no un embalse vacío): se deja vacía para no dividir por 0.
    df.loc[df["capacidad_hm3"] <= 0, "capacidad_hm3"] = np.nan
    pct = 100 * df["reserva_hm3"] / df["capacidad_hm3"]
    # Hasta un 110 % se acepta como resguardo superado puntualmente y se recorta a 100;
    # por encima es un dato incoherente (capacidad mal registrada) y se deja vacío.
    df["pct_llenado"] = pct.where(pct <= 110).clip(upper=100).round(2)

    osm = puntos_osm("embalses")
    if osm is not None:
        osm["clave"] = osm["name"].map(
            lambda s: (
                normalizar(str(s)).replace("EMBALSE DE ", "").replace("EMBALSE ", "")
            )
        )
        coords = osm.groupby("clave")[["lat", "lon"]].mean()
        clave = df["embalse"].map(normalizar)
        df["lat"] = clave.map(coords["lat"])
        df["lon"] = clave.map(coords["lon"])
        print(
            f"  embalses con coordenadas (cruce con OSM): {df.drop_duplicates('embalse')['lat'].notna().mean():.0%}"
        )
    guardar(
        df.sort_values(["embalse", "fecha"]),
        CARPETA,
        "embalses_reservas_semanales",
        "Reserva semanal de cada embalse desde 1988 (sequías históricas y disponibilidad). "
        "Coordenadas aproximadas por cruce de nombre con OSM.",
        "MITECO, Boletín Hidrológico (BD-Embalses) + OpenStreetMap",
        {
            "fecha": "Fecha del boletín",
            "cuenca": "Demarcación hidrográfica",
            "embalse": "Embalse",
            "capacidad_hm3": "Capacidad total (hm³)",
            "reserva_hm3": "Agua embalsada (hm³)",
            "uso_electrico": "si = embalse con aprovechamiento hidroeléctrico",
            "pct_llenado": "% de llenado",
            "lat": "Latitud aproximada",
            "lon": "Longitud aproximada",
        },
    )

    if osm is not None:
        guardar(
            pd.DataFrame(
                {
                    "osm_id": osm["osm_id"],
                    "nombre": osm.get("name"),
                    "lat": osm["lat"],
                    "lon": osm["lon"],
                }
            ),
            CARPETA,
            "embalses_osm",
            "Embalses con nombre mapeados en OpenStreetMap.",
            "OpenStreetMap (ODbL)",
        )


INDICADORES_AGUA = {
    "1. Coste unitario del agua": "coste_total_eur_m3",
    "1.1 Suministro de agua": "coste_suministro_eur_m3",
    "1.2 Alcantarillado y Depuración": "coste_saneamiento_eur_m3",
}


# Nombre de la CCAA en las tablas del INE -> código INE (como 00_maestro.ccaa_code)
CCAA_CODIGO = {
    "España": "00",
    "Andalucía": "01",
    "Aragón": "02",
    "Asturias, Principado de": "03",
    "Balears, Illes": "04",
    "Canarias": "05",
    "Cantabria": "06",
    "Castilla y León": "07",
    "Castilla-La Mancha": "08",
    "Cataluña": "09",
    "Comunitat Valenciana": "10",
    "Extremadura": "11",
    "Galicia": "12",
    "Madrid, Comunidad de": "13",
    "Murcia, Región de": "14",
    "Navarra, Comunidad Foral de": "15",
    "País Vasco": "16",
    "Rioja, La": "17",
    "Ceuta": "18",
    "Melilla": "19",
}


def coste_agua():
    """Coste unitario del agua por CCAA (INE, tabla px 53456): para el gasto mensual del CPD."""
    paths = (
        sorted(raw("ine_agua").glob("coste_unitario_agua_ccaa_*.csv"))
        if raw("ine_agua").exists()
        else []
    )
    if not paths:
        print("  ! falta el coste del agua (INE 53456): se omite")
        return
    d = pd.read_csv(paths[0], sep=";", encoding="utf-8-sig", dtype=str)
    d.columns = ["region", "indicador", "anio", "valor"]
    d = d[d["indicador"].isin(INDICADORES_AGUA)]
    # La tabla trae las CCAA por nombre y junta Ceuta y Melilla: se duplica esa fila para
    # que cada ciudad autónoma tenga su código y la unión con el maestro sea directa.
    ceuta_melilla = d[d["region"] == "Ceuta y Melilla"]
    d = pd.concat(
        [
            d[d["region"] != "Ceuta y Melilla"],
            ceuta_melilla.assign(region="Ceuta"),
            ceuta_melilla.assign(region="Melilla"),
        ]
    )
    cod = d["region"].map(CCAA_CODIGO)
    sin_codigo = sorted(set(d.loc[cod.isna(), "region"]))
    if sin_codigo:
        raise ValueError(f"CCAA sin código en la tabla del agua: {sin_codigo}")
    d = pd.DataFrame(
        {
            "ccaa_code": cod,
            "ccaa": d["region"],
            "anio": pd.to_numeric(d["anio"]),
            "indicador": d["indicador"].map(INDICADORES_AGUA),
            "valor": pd.to_numeric(
                d["valor"].str.replace(",", ".", regex=False), errors="coerce"
            ),
        }
    )
    df = d.pivot_table(
        index=["ccaa_code", "ccaa", "anio"],
        columns="indicador",
        values="valor",
        aggfunc="first",
    ).reset_index()
    df.columns.name = None
    guardar(
        df,
        CARPETA,
        "coste_agua_ccaa",
        "Coste unitario del agua (€/m³) por comunidad autónoma, 2000-2024. ccaa_code '00' = España.",
        "INE, Estadística sobre el suministro y saneamiento del agua (tabla 53456)",
        {
            "ccaa_code": "Código INE de la CCAA (une con 00_maestro.ccaa_code); 00 = total nacional",
            "anio": "Año (bienal desde 2014)",
            "coste_total_eur_m3": "Coste unitario total: suministro + saneamiento (€/m³)",
            "coste_suministro_eur_m3": "Componente de suministro (€/m³)",
            "coste_saneamiento_eur_m3": "Componente de alcantarillado y depuración (€/m³)",
        },
    )


def main():
    aqueduct()
    embalses()
    coste_agua()


if __name__ == "__main__":
    main()
