"""05_clima: series diarias por celda de 0,5° (NASA POWER 1990-2025 y Open-Meteo/ERA5),
resumen anual por celda y climatología por municipio corregida por altitud."""

import glob

import numpy as np
import pandas as pd

from etl.clean.common import guardar, leer_json, municipios, raw

CARPETA = "05_clima"
GRADIENTE = -6.5 / 1000  # °C por metro (gradiente térmico estándar)
F_NASA = "NASA POWER (MERRA-2), API diaria por punto"


def nasa():
    partes, celdas = [], []
    for p in sorted(glob.glob(str(raw("nasa_power", "celda_*.json")))):
        d = leer_json(p)
        par = d["parameter"]
        df = pd.DataFrame(par)
        df.index.name = "fecha"
        df = df.reset_index()
        df.insert(0, "celda", d["celda"])
        partes.append(df)
        lon, lat, ele = d["geometry"]["coordinates"]
        celdas.append(
            {"celda": d["celda"], "lat": lat, "lon": lon, "elevacion_modelo_m": ele}
        )
    if not partes:
        return None, None
    df = pd.concat(partes, ignore_index=True)
    df["fecha"] = pd.to_datetime(df["fecha"], format="%Y%m%d").dt.strftime("%Y-%m-%d")
    df = df.rename(
        columns={
            "T2M": "temp_media_c",
            "T2M_MAX": "temp_max_c",
            "T2M_MIN": "temp_min_c",
            "RH2M": "humedad_relativa_pct",
            "WS10M": "viento_10m_ms",
            "PRECTOTCORR": "precipitacion_mm",
        }
    )
    df = df.replace(-999.0, np.nan)
    guardar(
        df,
        CARPETA,
        "clima_diario_nasa_power",
        "Clima diario 1990-2025 por celda de 0,5° (une con 00_maestro.celda_clima).",
        F_NASA,
        {
            "celda": "Celda lat_lon (centro)",
            "fecha": "Día",
            "temp_media_c": "Temperatura media a 2 m (°C)",
            "temp_max_c": "Temperatura máxima (°C)",
            "temp_min_c": "Temperatura mínima (°C)",
            "humedad_relativa_pct": "Humedad relativa media (%)",
            "viento_10m_ms": "Viento medio a 10 m (m/s)",
            "precipitacion_mm": "Precipitación corregida (mm/día)",
        },
    )
    return df, pd.DataFrame(celdas)


def resumen_anual(df):
    df = df.assign(anio=df["fecha"].str[:4].astype(int))
    g = df.groupby(["celda", "anio"])
    out = g.agg(
        temp_media_c=("temp_media_c", "mean"),
        temp_max_abs_c=("temp_max_c", "max"),
        temp_min_abs_c=("temp_min_c", "min"),
        humedad_media_pct=("humedad_relativa_pct", "mean"),
        viento_medio_ms=("viento_10m_ms", "mean"),
        precipitacion_mm=("precipitacion_mm", "sum"),
    )
    out["dias_max_30c"] = g["temp_max_c"].apply(lambda s: (s >= 30).sum())
    out["dias_max_35c"] = g["temp_max_c"].apply(lambda s: (s >= 35).sum())
    out["dias_media_bajo_18c"] = g["temp_media_c"].apply(lambda s: (s < 18).sum())
    out["dias_sin_lluvia"] = g["precipitacion_mm"].apply(lambda s: (s < 1).sum())
    out = out.round(2).reset_index()
    guardar(
        out,
        CARPETA,
        "clima_anual_celda",
        "Resumen climático anual por celda: medias, extremos, días de calor y días aptos para "
        "free-cooling.",
        F_NASA,
        {
            "temp_max_abs_c": "Máxima absoluta del año (°C)",
            "temp_min_abs_c": "Mínima absoluta del año (°C)",
            "dias_max_30c": "Días con máxima ≥30 °C",
            "dias_max_35c": "Días con máxima ≥35 °C (calor extremo)",
            "dias_media_bajo_18c": "Días con media <18 °C (aprox. free-cooling por aire)",
            "dias_sin_lluvia": "Días con <1 mm",
            "precipitacion_mm": "Precipitación anual (mm)",
        },
    )
    return out


def climatologia_municipio(anual, celdas):
    """Normales 1991-2020 (o lo disponible) por municipio, corrigiendo la temperatura por la
    diferencia entre la altitud del municipio y la del modelo."""
    norm = (
        anual[(anual["anio"] >= 1991) & (anual["anio"] <= 2020)]
        .groupby("celda")
        .mean(numeric_only=True)
    )
    norm = norm.drop(columns="anio").add_suffix("_normal").reset_index()
    ult = (
        anual[anual["anio"] >= anual["anio"].max() - 4]
        .groupby("celda")[["temp_media_c", "dias_max_35c"]]
        .mean()
        .add_suffix("_ultimos5")
        .reset_index()
    )
    m = municipios()[["mun_code", "celda_clima", "elevacion_m"]].rename(
        columns={"celda_clima": "celda"}
    )
    m = m.merge(celdas[["celda", "elevacion_modelo_m"]], on="celda", how="left")
    m = m.merge(norm, on="celda", how="left").merge(ult, on="celda", how="left")
    ajuste = (m["elevacion_m"] - m["elevacion_modelo_m"]) * GRADIENTE
    m["ajuste_altitud_c"] = ajuste.round(2)
    for c in [
        "temp_media_c_normal",
        "temp_max_abs_c_normal",
        "temp_min_abs_c_normal",
        "temp_media_c_ultimos5",
    ]:
        m[c.replace("_c_", "_corr_c_")] = (m[c] + ajuste.fillna(0)).round(2)
    guardar(
        m.round(2),
        CARPETA,
        "climatologia_municipio",
        "Clima típico de cada municipio: normales 1991-2020 de su celda y media de los últimos "
        "5 años, con la temperatura corregida por altitud (−6,5 °C/km).",
        F_NASA + " + Copernicus DEM",
        {
            "celda": "Celda climática",
            "elevacion_m": "Altitud del municipio (m)",
            "elevacion_modelo_m": "Altitud de la celda en el modelo (m)",
            "ajuste_altitud_c": "Corrección aplicada a las temperaturas (°C)",
            "temp_media_corr_c_normal": "Temperatura media anual 1991-2020 corregida por altitud (°C)",
        },
    )


def open_meteo():
    filas = []
    for p in sorted(glob.glob(str(raw("open_meteo", "*", "lote_*.json")))):
        for loc in leer_json(p):
            d = loc.get("daily") or {}
            n = len(d.get("time", []))
            for i in range(n):
                filas.append(
                    {
                        "celda": loc["celda"],
                        "fecha": d["time"][i],
                        **{k: v[i] for k, v in d.items() if k != "time"},
                    }
                )
    if not filas:
        return
    df = pd.DataFrame(filas).rename(
        columns={
            "temperature_2m_mean": "temp_media_c",
            "temperature_2m_max": "temp_max_c",
            "temperature_2m_min": "temp_min_c",
            "relative_humidity_2m_mean": "humedad_relativa_pct",
            "wind_speed_10m_mean": "viento_10m_kmh",
            "precipitation_sum": "precipitacion_mm",
        }
    )
    guardar(
        df.drop_duplicates(["celda", "fecha"]),
        CARPETA,
        "clima_diario_open_meteo",
        "Clima diario (reanálisis ERA5) por celda de 0,5°, para contrastar con NASA POWER.",
        "Open-Meteo Historical Weather API (ERA5, CC BY 4.0)",
        {"viento_10m_kmh": "Viento medio a 10 m (km/h)"},
    )


def main():
    df, celdas = nasa()
    if df is not None:
        guardar(
            celdas,
            CARPETA,
            "celdas_clima",
            "Celdas climáticas de 0,5° (centro y altitud del modelo).",
            F_NASA,
            {
                "celda": "Id lat_lon",
                "elevacion_modelo_m": "Altitud media de la celda en MERRA-2 (m)",
            },
        )
        anual = resumen_anual(df)
        climatologia_municipio(anual, celdas)
    open_meteo()


if __name__ == "__main__":
    main()
