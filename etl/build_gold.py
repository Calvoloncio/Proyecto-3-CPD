"""Capa Oro: tablas finales que leen la web y el modelo (data/silver -> data/gold).

    python -m etl.build_gold
    python -m etl.validate_gold

Tablas:
- municipios.parquet           una fila por municipio con todas las variables de los filtros
- municipios_geo.parquet       polígonos simplificados para el mapa (GeoParquet)
- movilidad_origenes.parquet   de qué zonas vienen los trabajadores habituales de cada zona
- precio_electricidad.parquet  €/kWh para empresas por banda de consumo (modelo de costes)
- diccionario.parquet          descripción de cada columna de municipios.parquet

Todas las variables de municipios.parquet usan el último dato disponible de cada fuente.
Cuando un dato no existe a nivel municipio se rellena con el de un nivel superior y una
columna `*_nivel` dice de dónde sale (municipio / provincia / ccaa / nacional).
"""

import json
import shutil
from datetime import date

import numpy as np
import pandas as pd

from config.settings import GOLD_DIR, SILVER_DIR
from etl.clean.build_features import calcular, ultimo
from etl.clean.common import RADIO_TIERRA_KM, leer_silver, tipar

HABITUAL = [
    "8-10",
    "11-13",
    "14",
]  # recurrencia de la movilidad obligada que cuenta como habitual
RADIOS_TALENTO_KM = (30, 60)


def _leer(rel):
    df = leer_silver(rel)
    if df is None:
        print(f"  ! falta data/silver/{rel}.parquet: se omiten sus variables")
    return df


def _suma_en_radio(pts, valores, radio_km):
    """Para cada municipio, suma de `valores` (Serie indexada por mun_code) de los municipios cuyo
    punto interior está a menos de `radio_km`. Sirve para la bolsa de trabajadores de la zona."""
    from sklearn.neighbors import BallTree

    v = valores.reindex(pts.index).fillna(0).to_numpy()
    arbol = BallTree(np.radians(pts[["lat", "lon"]].to_numpy()), metric="haversine")
    vecinos = arbol.query_radius(
        np.radians(pts[["lat", "lon"]].to_numpy()), r=radio_km / RADIO_TIERRA_KM
    )
    return pd.Series([v[i].sum() for i in vecinos], index=pts.index)


def _max_en_radio(pts, puntos, valor, radio_km):
    """Máximo de `valor` entre los `puntos` (lat, lon) a menos de `radio_km` de cada municipio."""
    from sklearn.neighbors import BallTree

    puntos = puntos.dropna(subset=["lat", "lon", valor]).reset_index(drop=True)
    arbol = BallTree(np.radians(puntos[["lat", "lon"]].to_numpy()), metric="haversine")
    vecinos = arbol.query_radius(
        np.radians(pts[["lat", "lon"]].to_numpy()), r=radio_km / RADIO_TIERRA_KM
    )
    vals = puntos[valor].to_numpy()
    return pd.Series(
        [vals[i].max() if len(i) else 0.0 for i in vecinos], index=pts.index
    )


def tramo_poblacion(p):
    if pd.isna(p):
        return None
    for limite, nombre in (
        (1000, "menos_1000"),
        (5000, "1000_5000"),
        (10000, "5000_10000"),
        (50000, "10000_50000"),
    ):
        if p < limite:
            return nombre
    return "mas_50000"


# --------------------------------------------------------------------------- bloques
def energia_capacidad(f, desc, pts):
    cap = _leer("03_energia/capacidad_acceso_nudos")
    if cap is None:
        return
    for r in (25, 50):
        f[f"capacidad_max_nudo_{r}km_mw"] = _max_en_radio(
            pts, cap, "disponible_demanda_rdt_mw", r
        ).round(1)
        desc[f"capacidad_max_nudo_{r}km_mw"] = (
            f"Mayor capacidad disponible para nueva demanda (MW) entre los nudos "
            f"de REE a menos de {r} km. Base del filtro de tamaño del CPD"
        )
    desc["capacidad_disponible_nudo_mw"] = (
        "MW disponibles para nueva demanda en el nudo REE más cercano"
    )


def empleo(f, desc, pts):
    oc = _leer("02_socioeconomico/ocupados_municipio")
    if oc is not None:
        u = ultimo(oc)
        f["ocupados"] = u["ocupados_total"]
        f["pct_ocupados_cualificados"] = u.get("pct_ocupados_cualificados")
        cual = [c for c in u if c.startswith("ocup_directores")]
        if cual:
            f["ocupados_cualificados"] = u[cual[0]]
            for r in RADIOS_TALENTO_KM:
                f[f"ocupados_cualificados_{r}km"] = _suma_en_radio(
                    pts, f["ocupados_cualificados"], r
                ).round(0)
                desc[f"ocupados_cualificados_{r}km"] = (
                    f"Directivos, profesionales y técnicos que viven a menos de {r} km "
                    "(bolsa de trabajadores especializados)"
                )
        for sector in ("industria", "servicios"):
            col = f"act_{sector}"
            if col in u:
                f[f"pct_ocupados_{sector}"] = (
                    100 * u[col] / u["ocupados_total"]
                ).round(2)
        desc.update(
            ocupados="Población ocupada residente (Censo anual, último año)",
            pct_ocupados_cualificados="% de ocupados directivos, profesionales o técnicos",
        )
    paro = _leer("02_socioeconomico/paro_registrado_mensual")
    if paro is not None and "paro_medio_12m" in f:
        for r in RADIOS_TALENTO_KM:
            f[f"parados_{r}km"] = _suma_en_radio(pts, f["paro_medio_12m"], r).round(0)
            desc[f"parados_{r}km"] = (
                f"Parados registrados (media 12 meses) que viven a menos de {r} km"
            )


def movilidad(f, desc):
    zonas = _leer("02_socioeconomico/movilidad_zonas")
    mov = _leer("02_socioeconomico/movilidad_obligada")
    if zonas is None or mov is None:
        return None
    hab = mov[mov["recurrencia"].isin(HABITUAL)]
    hab = hab[hab["fecha"] == hab["fecha"].max()]
    hacia = hab.groupby("destino_mitma")["personas"].sum()
    de_fuera = (
        hab[hab["origen_mitma"] != hab["destino_mitma"]]
        .groupby("destino_mitma")["personas"]
        .sum()
    )
    n_origenes = (
        hab[(hab["origen_mitma"] != hab["destino_mitma"]) & (hab["personas"] >= 1)]
        .groupby("destino_mitma")["origen_mitma"]
        .nunique()
    )
    z = zonas.set_index("mun_code")["municipio_mitma"]
    f["zona_movilidad"] = z
    total = f["zona_movilidad"].map(hacia)
    f["trabajadores_habituales_zona"] = total.fillna(0).round(0)
    f["pct_trabajadores_de_fuera_zona"] = (
        (100 * f["zona_movilidad"].map(de_fuera).fillna(0) / total)
        .clip(0, 100)
        .round(1)
    )
    f["n_zonas_origen_trabajadores"] = (
        f["zona_movilidad"].map(n_origenes).fillna(0).astype(int)
    )
    desc.update(
        zona_movilidad="Zona municipio del Mitma (los municipios pequeños comparten zona)",
        trabajadores_habituales_zona="Personas que van a trabajar/estudiar a la zona al menos 8 días del periodo (oct. 2024)",
        pct_trabajadores_de_fuera_zona="% de esas personas que viven en otra zona (atracción de trabajadores)",
        n_zonas_origen_trabajadores="Nº de zonas de las que llegan trabajadores habituales (≥1 persona)",
    )
    # Tabla de orígenes para la ficha del municipio en la web
    o = hab.groupby(["destino_mitma", "origen_mitma"], as_index=False)["personas"].sum()
    o = o[o["personas"] >= 1]
    o["pct_del_destino"] = (100 * o["personas"] / o["destino_mitma"].map(hacia)).round(
        2
    )
    o["rango"] = (
        o.groupby("destino_mitma")["personas"]
        .rank(ascending=False, method="first")
        .astype(int)
    )
    return o.sort_values(["destino_mitma", "rango"])


def vivienda(f, desc):
    viv = _leer("02_socioeconomico/viviendas_municipio")
    if viv is not None:
        v = viv.set_index("mun_code")
        f["viviendas_vacias"] = v["viviendas_vacias"]
        f["pct_viviendas_vacias"] = v["pct_viviendas_vacias"]
        desc.update(
            viviendas_vacias="Viviendas sin consumo eléctrico en un año (Censo 2021; vacío si el INE no lo publica)",
            pct_viviendas_vacias="% de viviendas vacías",
        )
    alq = _leer("02_socioeconomico/alquiler_municipio")
    if alq is not None:
        col = "alquiler_eur_mes_mediana_colectiva"
        alt = "alquiler_eur_mes_mediana_unifamiliar"
        a = alq.assign(alquiler=alq[col].fillna(alq[alt])).dropna(subset=["alquiler"])
        u = a.sort_values("anio").groupby("mun_code").last()
        f["alquiler_mensual_eur"] = u["alquiler"].round(0)
        f["anio_alquiler"] = u["anio"]
        f["alquiler_nivel"] = np.where(
            f["alquiler_mensual_eur"].notna(), "municipio", None
        )
        # Sin dato municipal: mediana de los municipios de la provincia en el último año
        ult = a[a["anio"] == a["anio"].max()]
        prov = (
            ult.assign(prov=ult["mun_code"].str[:2])
            .groupby("prov")["alquiler"]
            .median()
        )
        falta = f["alquiler_mensual_eur"].isna()
        f.loc[falta, "alquiler_mensual_eur"] = (
            f.loc[falta, "prov_code"].map(prov).round(0)
        )
        f.loc[falta & f["alquiler_mensual_eur"].notna(), "alquiler_nivel"] = "provincia"
        desc.update(
            alquiler_mensual_eur="Alquiler mensual mediano de una vivienda (€/mes, SERPAVI, último año con dato)",
            alquiler_nivel="municipio = dato propio; provincia = mediana provincial por falta de dato",
        )


def costes(f, desc):
    suelo = _leer("02_socioeconomico/suelo_precio")
    if suelo is not None:
        # Media de los últimos 4 trimestres con dato de cada región y tramo
        s = suelo.assign(t=suelo["anio"] * 10 + suelo["trimestre"]).sort_values("t")
        s = s.groupby(["nivel", "codigo", "tramo_municipio"]).tail(4)
        precio = s.groupby(["nivel", "codigo", "tramo_municipio"])[
            "precio_eur_m2"
        ].mean()
        tramo = (
            f["poblacion"].map(tramo_poblacion)
            if "poblacion" in f
            else pd.Series(None, index=f.index)
        )
        f["tramo_poblacion"] = tramo
        valores, niveles = [], []
        for _mun, fila in f.iterrows():
            t = fila["tramo_poblacion"]
            for nivel, cod, tr in (
                ("provincia", fila["prov_code"], t),
                ("provincia", fila["prov_code"], "todos"),
                ("ccaa", fila["ccaa_code"], t),
                ("nacional", "00", t),
            ):
                v = precio.get((nivel, cod, tr))
                if v is not None and not pd.isna(v):
                    valores.append(round(v, 2))
                    niveles.append(f"{nivel}_{'tramo' if tr != 'todos' else 'todos'}")
                    break
            else:
                valores.append(None)
                niveles.append(None)
        f["precio_suelo_eur_m2"], f["precio_suelo_nivel"] = valores, niveles
        desc.update(
            tramo_poblacion="Tramo de tamaño del municipio (para el precio del suelo)",
            precio_suelo_eur_m2="Precio medio del suelo urbano (€/m², últimos 4 trimestres) de su provincia y tramo",
            precio_suelo_nivel="Nivel del que sale el precio (provincia_tramo es el más preciso)",
        )
    agua = _leer("04_agua/coste_agua_ccaa")
    if agua is not None:
        u = agua[agua["anio"] == agua["anio"].max()].set_index("ccaa_code")[
            "coste_total_eur_m3"
        ]
        f["coste_agua_eur_m3"] = f["ccaa_code"].map(u)
        desc["coste_agua_eur_m3"] = (
            f"Coste unitario del agua en su CCAA (€/m³, suministro + saneamiento, {agua['anio'].max()})"
        )
    ba = _leer("06_telecomunicaciones/banda_ancha_municipio")
    if ba is not None:
        u = ba[ba["anio"] == ba["anio"].max()].set_index("mun_code")
        for c in ("pct_ftth", "pct_cobertura_1gbps", "pct_5g"):
            if c in u:
                f[c] = u[c]
        desc.update(
            pct_ftth="% de viviendas con fibra hasta el hogar (junio, último año)",
            pct_cobertura_1gbps="% de viviendas con 1 Gbps en hora punta",
            pct_5g="% de viviendas con cobertura 5G",
        )


def precio_electricidad():
    e = _leer("03_energia/precio_electricidad_no_domestica_europa")
    if e is None:
        return None
    t = e[
        e["tabla"].str.contains("205")
        & (e["pais"] == "ES")
        & e["nrg_prc"].isna()
        & (e["currency"] == "EUR")
        & (e["tax"] == "X_VAT")
        & e["nrg_cons"].str.match(r"^MWH(_|\d+-)")
    ]
    ult = t[t["periodo"] == t["periodo"].max()].set_index("nrg_cons")["precio_eur_kwh"]
    ultimos4 = sorted(t["periodo"].unique())[-4:]
    media = t[t["periodo"].isin(ultimos4)].groupby("nrg_cons")["precio_eur_kwh"].mean()
    bandas = {
        "MWH_LT20": (0, 20),
        "MWH20-499": (20, 500),
        "MWH500-1999": (500, 2000),
        "MWH2000-19999": (2000, 20000),
        "MWH20000-69999": (20000, 70000),
        "MWH70000-149999": (70000, 150000),
        "MWH_GE150000": (150000, None),
    }
    df = pd.DataFrame(
        [
            {
                "banda": k,
                "consumo_min_mwh": a,
                "consumo_max_mwh": b,
                "precio_eur_kwh": ult.get(k),
                "precio_medio_2_anios_eur_kwh": round(media.get(k, np.nan), 4),
                "periodo": t["periodo"].max(),
            }
            for k, (a, b) in bandas.items()
        ]
    )
    return df


# --------------------------------------------------------------------------- escritura
def _guardar(df, nombre, descripcion, columnas=None):
    dest = GOLD_DIR / f"{nombre}.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df = tipar(df)
    df.to_parquet(dest, index=False, compression="zstd")
    print(f"  -> gold/{nombre}.parquet  ({len(df):,} filas x {df.shape[1]} col)")
    return {
        "archivo": dest.name,
        "descripcion": descripcion,
        "filas": len(df),
        "columnas": {c: (columnas or {}).get(c, "") for c in df.columns},
    }


def rellenar_con_vecino(f, columnas):
    """Municipios cuyo punto cae fuera de los polígonos de una fuente (p. ej. costa en Aqueduct):
    toman el valor del municipio más cercano que sí lo tiene."""
    from sklearn.neighbors import BallTree

    for c in columnas:
        if c not in f or not f[c].isna().any():
            continue
        con = f[f[c].notna()]
        arbol = BallTree(np.radians(con[["lat", "lon"]].to_numpy()), metric="haversine")
        falta = f[c].isna()
        _, idx = arbol.query(np.radians(f.loc[falta, ["lat", "lon"]].to_numpy()), k=1)
        f.loc[falta, c] = con[c].to_numpy()[idx[:, 0]]
        print(f"  {c}: {falta.sum()} municipios rellenados con el vecino más cercano")


def main():
    f, desc = calcular()
    rellenar_con_vecino(
        f,
        [
            "estres_hidrico_score",
            "riesgo_sequia_score",
            "riesgo_inundacion_fluvial_score",
            "riesgo_hidrico_global_score",
            "estres_hidrico_tendencial_2030_score",
            "estres_hidrico_tendencial_2050_score",
        ],
    )
    pts = f[["lat", "lon"]]
    energia_capacidad(f, desc, pts)
    empleo(f, desc, pts)
    origenes = movilidad(f, desc)
    vivienda(f, desc)
    costes(f, desc)
    f = f.reset_index()

    catalogo = {}
    catalogo["municipios"] = _guardar(
        f,
        "municipios",
        "Una fila por municipio con todas las variables de los filtros de la web y del modelo.",
        desc,
    )
    if origenes is not None:
        catalogo["movilidad_origenes"] = _guardar(
            origenes,
            "movilidad_origenes",
            "Para cada zona de destino, zonas de las que llegan sus trabajadores habituales (oct. 2024).",
            {
                "personas": "Personas que hacen el viaje al menos 8 días",
                "pct_del_destino": "% sobre el total de la zona destino",
                "rango": "1 = zona de origen que más aporta",
            },
        )
    pe = precio_electricidad()
    if pe is not None:
        catalogo["precio_electricidad"] = _guardar(
            pe,
            "precio_electricidad",
            "Precio de la electricidad para empresas en España por banda de consumo anual (sin IVA, Eurostat). "
            "Un CPD de 1 MW consume ~8.760 MWh/año (banda 2.000-19.999 MWh).",
        )
    geo = SILVER_DIR / "00_maestro" / "municipios_geo.parquet"
    if geo.exists():
        shutil.copy(geo, GOLD_DIR / "municipios_geo.parquet")
        catalogo["municipios_geo"] = {
            "archivo": "municipios_geo.parquet",
            "descripcion": "Polígonos municipales simplificados (GeoParquet, EPSG:4326)",
        }
    filas = [
        {"tabla": t, "columna": c, "descripcion": d}
        for t, v in catalogo.items()
        for c, d in v.get("columnas", {}).items()
    ]
    pd.DataFrame(filas).to_parquet(GOLD_DIR / "diccionario.parquet", index=False)
    (GOLD_DIR / "_catalogo.json").write_text(
        json.dumps(
            {"generado": date.today().isoformat(), **catalogo},
            ensure_ascii=False,
            indent=1,
            default=str,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
