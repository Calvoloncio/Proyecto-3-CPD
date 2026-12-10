"""B1 · Sequía y embalses: ¿puede el agua bloquear un CPD grande aunque sea barata?

Un CPD con refrigeración evaporativa gasta miles de m³ de agua por MW y año (B3). En
sequía, las confederaciones restringen usos y una concesión nueva puede no llegar.

Tres piezas:

1. Reservas de la cuenca (serie temporal). % de llenado mensual de las 16
   demarcaciones del boletín hidrológico de MITECO desde 1990 (suma de reservas /
   suma de capacidades).
   Modelos sobre el % de llenado:
   - ``ingenuo``: repetir los últimos 12 meses (línea base).
   - ``sarima``: SARIMA(1,0,1)(0,1,1)12.
   - ``ets``: Holt-Winters con tendencia amortiguada y estacionalidad anual.
   Reparto 60/20/20 por meses (``entrega.split_temporal_60_20_20``). En validación y en
   test se hacen previsiones a 12 meses desde orígenes móviles (uno cada 12 meses). Para
   cada cuenca se elige el mejor de ``sarima`` y ``ets`` en validación; test se mira una
   sola vez con el elegido. Con el modelo ajustado a toda la serie se simulan 1.000
   trayectorias de los próximos 12 meses.
2. Sequía meteorológica: SPI-12 por celda de 0,5° (NASA POWER 1990-2025), con una gamma
   por mes del año ajustada a 1991-2020. SPI ≤ −1,5 = sequía severa.
3. Estrés hídrico estructural: puntuación de WRI Aqueduct (0-5) de la capa Oro.

Contrato: ``prob_sequia`` = probabilidad de que la cuenca del municipio baje del 40 %
algún mes de los próximos 12. En las islas, Ceuta y Melilla (fuera del boletín) es la
probabilidad climatológica de sufrir sequía severa (SPI-12 ≤ −1,5) en una ventana de 12
meses. ``prob_sequia_fuente`` dice cuál de las dos es.

Columnas extra: índice de riesgo hídrico (0-100) = 40 % reservas (mitad probabilidad a
12 meses, mitad % de meses bajo el 40 % desde 1990) + 30 % frecuencia de sequía severa
+ 30 % Aqueduct; su nivel y una recomendación de refrigeración.

    python -m proyecto_3_cpd.modelos.b1_sequia

Escribe data/gold/modelos/B1/ con ``entrega.guardar_entrega()``, ``backtest.parquet`` y
``prevision_cuencas.parquet`` (real desde 2015 y previsión p10-p50-p90).
"""

from __future__ import annotations

import time
import warnings
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats  # type: ignore[import-untyped]

from proyecto_3_cpd.core import datos
from proyecto_3_cpd.modelos import entrega

ID = "B1"
UMBRAL = 40.0  # % de llenado por debajo del cual hay escasez
HORIZONTE = 12
SIMULACIONES = 1000
SPI_SEVERA = -1.5
MODELOS = ("ingenuo", "sarima", "ets")
CANDIDATOS = ("sarima", "ets")  # los que se pueden simular; el ingenuo es la línea base
NOMBRES = {
    "ingenuo": "Repetir los últimos 12 meses (ingenuo estacional)",
    "sarima": "SARIMA(1,0,1)(0,1,1)12",
    "ets": "Holt-Winters (tendencia amortiguada, estacionalidad aditiva)",
}
PESOS = {"reservas": 0.4, "sequia": 0.3, "aqueduct": 0.3}
# Donde los embalses no se pudieron geolocalizar (nombres en catalán o gallego)
CUENCA_PROVINCIA = {
    "08": "Cuencas Internas de Cataluña",
    "17": "Cuencas Internas de Cataluña",
    "15": "Galicia Costa",
    "36": "Galicia Costa",
}


# --- Reservas por cuenca -----------------------------------------------------


def serie_cuencas() -> dict[str, pd.Series]:
    """% de llenado mensual de cada demarcación desde 1990."""
    e = datos.tabla_plata("04_agua/embalses_reservas_semanales")
    e = e.dropna(subset=["capacidad_hm3", "reserva_hm3"])
    e = e[e["capacidad_hm3"] > 0].assign(fecha=lambda d: pd.to_datetime(d["fecha"]))
    sem = e.groupby(["cuenca", "fecha"])[["reserva_hm3", "capacidad_hm3"]].sum()
    pct = (100 * sem["reserva_hm3"] / sem["capacidad_hm3"]).clip(0, 100)
    series: dict[str, pd.Series] = {}
    for cuenca, s in pct.groupby(level="cuenca"):
        m = s.droplevel("cuenca").resample("MS").mean()
        m = m[m.index >= "1990-01-01"].asfreq("MS").interpolate(limit=2).dropna()
        series[str(cuenca)] = m
    return series


def ajustar(serie: pd.Series, modelo: str) -> Any:
    """Modelo de statsmodels ajustado (con .forecast y .simulate)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if modelo == "sarima":
            from statsmodels.tsa.statespace.sarimax import SARIMAX

            return SARIMAX(
                serie,
                order=(1, 0, 1),
                seasonal_order=(0, 1, 1, 12),
                enforce_stationarity=False,
                enforce_invertibility=False,
            ).fit(disp=False)
        if modelo == "ets":
            from statsmodels.tsa.holtwinters import ExponentialSmoothing

            return ExponentialSmoothing(
                serie,
                trend="add",
                damped_trend=True,
                seasonal="add",
                seasonal_periods=12,
            ).fit()
    raise ValueError(f"modelo sin ajuste: {modelo}")


def prever(serie: pd.Series, modelo: str, pasos: int = HORIZONTE) -> np.ndarray:
    """Previsión puntual a `pasos` meses, recortada a 0-100 %."""
    if modelo == "ingenuo":
        ultimo = serie.to_numpy(float)[-12:]
        return np.resize(ultimo, pasos)
    res = ajustar(serie, modelo)
    return np.clip(np.asarray(res.forecast(pasos), dtype=float), 0, 100)


def origen_movil(
    serie: pd.Series, desde: pd.Timestamp, hasta: pd.Timestamp, modelo: str
) -> pd.DataFrame:
    """Previsiones a 12 meses con orígenes cada 12 meses dentro de [desde, hasta)."""
    filas = []
    origen = desde
    while origen + pd.DateOffset(months=HORIZONTE) <= hasta:
        entreno = serie[serie.index < origen]
        real = serie[
            (serie.index >= origen)
            & (serie.index < origen + pd.DateOffset(months=HORIZONTE))
        ]
        if len(entreno) >= 60 and len(real) == HORIZONTE:
            filas.append(
                pd.DataFrame(
                    {
                        "origen": origen,
                        "fecha": real.index,
                        "real": real.to_numpy(float),
                        "pred": prever(entreno, modelo),
                    }
                )
            )
        origen = origen + pd.DateOffset(months=HORIZONTE)
    return pd.concat(filas, ignore_index=True) if filas else pd.DataFrame()


def validar(
    series: dict[str, pd.Series],
) -> tuple[dict[str, str], pd.DataFrame, dict[str, Any]]:
    """60/20/20 por meses: elige el modelo de cada cuenca en val, mide en test."""
    fechas = pd.DataFrame(
        {"fecha": sorted({f for s in series.values() for f in s.index})}
    )
    train, val, test = entrega.split_temporal_60_20_20(fechas, col_fecha="fecha")
    f1, f2 = val["fecha"].min(), test["fecha"].min()
    fin = test["fecha"].max() + pd.offsets.MonthBegin(1)
    partes: list[pd.DataFrame] = []
    elegidos: dict[str, str] = {}
    for cuenca, s in series.items():
        en_val = {m: origen_movil(s, f1, f2, m) for m in MODELOS}
        mae = {
            m: float(np.mean(np.abs(d["real"] - d["pred"])))
            for m, d in en_val.items()
            if len(d)
        }
        elegidos[cuenca] = min(CANDIDATOS, key=lambda k: mae.get(k, np.inf))
        for m, d in en_val.items():
            partes.append(d.assign(cuenca=cuenca, modelo=m, tramo="val"))
        for m in dict.fromkeys([elegidos[cuenca], "ingenuo"]):
            d = origen_movil(s, f2, fin, m)
            partes.append(d.assign(cuenca=cuenca, modelo=m, tramo="test"))
    bt = pd.concat(partes, ignore_index=True)
    bt["elegido"] = bt["modelo"] == bt["cuenca"].map(elegidos)
    t = bt[bt["tramo"] == "test"]
    t_mod, t_base = t[t["elegido"]], t[t["modelo"] == "ingenuo"]
    v = bt[bt["tramo"] == "val"]
    por_cuenca: list[dict[str, Any]] = []
    for cuenca in series:
        a = t_mod[t_mod["cuenca"] == cuenca]
        b = t_base[t_base["cuenca"] == cuenca]
        por_cuenca.append(
            {
                "cuenca": cuenca,
                "modelo": elegidos[cuenca],
                "mae_test": round(float(np.mean(np.abs(a["real"] - a["pred"]))), 2),
                "mae_test_ingenuo": round(
                    float(np.mean(np.abs(b["real"] - b["pred"]))), 2
                ),
            }
        )
    mes = pd.offsets.MonthBegin(1)
    v_mod = v[v["elegido"]]
    v_base = v[v["modelo"] == "ingenuo"]
    # Mismo formato que el resto de entregas: la web lee modelo/linea_base .test
    metricas = {
        "tipo_validacion": (
            "60/20/20 temporal por meses (split_temporal_60_20_20), "
            "previsiones a 12 meses con origen móvil"
        ),
        "periodos": {
            "train": f"{train['fecha'].min():%Y-%m} a {f1 - mes:%Y-%m}",
            "val": f"{f1:%Y-%m} a {f2 - mes:%Y-%m}",
            "test": f"{f2:%Y-%m} a {test['fecha'].max():%Y-%m}",
        },
        "modelo": {
            "nombre": "SARIMA u Holt-Winters, elegido por cuenca en validación",
            "val": entrega.metricas_regresion(v_mod["real"], v_mod["pred"]),
            "test": entrega.metricas_regresion(t_mod["real"], t_mod["pred"]),
            "cuencas_que_ganan_a_la_linea_base": int(
                sum(c["mae_test"] < c["mae_test_ingenuo"] for c in por_cuenca)
            ),
        },
        "linea_base": {
            "nombre": NOMBRES["ingenuo"],
            "val": entrega.metricas_regresion(v_base["real"], v_base["pred"]),
            "test": entrega.metricas_regresion(t_base["real"], t_base["pred"]),
        },
        "comparacion_validacion_mae": {
            m: round(float(np.mean(np.abs(g["real"] - g["pred"]))), 3)
            for m, g in v.groupby("modelo")
        },
        "por_cuenca": por_cuenca,
        "unidad_metricas": "puntos de % de llenado de los embalses",
    }
    return elegidos, bt, metricas


def simular(
    series: dict[str, pd.Series], elegidos: dict[str, str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Probabilidad de bajar del umbral en 12 meses y previsión p10-p50-p90."""
    resumen, prevision = [], []
    for cuenca, s in series.items():
        res = ajustar(s, elegidos[cuenca])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            sim = np.asarray(
                res.simulate(
                    nsimulations=HORIZONTE,
                    repetitions=SIMULACIONES,
                    anchor="end",
                    random_state=entrega.SEMILLA,
                )
                if elegidos[cuenca] == "ets"
                else res.simulate(
                    nsimulations=HORIZONTE,
                    repetitions=SIMULACIONES,
                    anchor="end",
                    rng=np.random.default_rng(entrega.SEMILLA),
                ),
                dtype=float,
            ).reshape(HORIZONTE, -1)
        sim = np.clip(sim, 0, 100)
        fechas = pd.date_range(
            s.index[-1] + pd.offsets.MonthBegin(1), periods=HORIZONTE, freq="MS"
        )
        q = np.percentile(sim, [10, 50, 90], axis=1)
        prevision.append(
            pd.DataFrame(
                {
                    "cuenca": cuenca,
                    "fecha": fechas,
                    "tipo": "prevision",
                    "p10": q[0],
                    "p50": q[1],
                    "p90": q[2],
                }
            )
        )
        hist = s[s.index >= "2015-01-01"]
        prevision.append(
            pd.DataFrame(
                {
                    "cuenca": cuenca,
                    "fecha": hist.index,
                    "tipo": "real",
                    "p50": hist.to_numpy(float),
                }
            )
        )
        resumen.append(
            {
                "cuenca": cuenca,
                "modelo_cuenca": elegidos[cuenca],
                "pct_llenado_ultimo": round(float(s.iloc[-1]), 2),
                "prob_reservas_bajo_40": round(
                    float((sim.min(axis=0) < UMBRAL).mean()), 3
                ),
                "pct_meses_bajo_40_desde_1990": round(
                    100 * float((s < UMBRAL).mean()), 1
                ),
            }
        )
    prev = pd.concat(prevision, ignore_index=True).round({"p10": 2, "p50": 2, "p90": 2})
    return pd.DataFrame(resumen), prev


def cuenca_por_municipio(m: pd.DataFrame, k: int = 5, max_km: float = 150) -> pd.Series:
    """Cuenca por votación de los k embalses geolocalizados más cercanos (≤ max_km);
    respaldo por provincia; las islas, Ceuta y Melilla se quedan sin cuenca."""
    from sklearn.neighbors import BallTree

    e = datos.tabla_plata("04_agua/embalses_reservas_semanales")
    e = e.dropna(subset=["lat", "lon"]).drop_duplicates("embalse")
    arbol = BallTree(np.radians(e[["lat", "lon"]].to_numpy(float)), metric="haversine")
    dist, idx = arbol.query(np.radians(m[["lat", "lon"]].to_numpy(float)), k=k)
    cuencas = e["cuenca"].astype(str).to_numpy()
    out: list[str | None] = []
    for d, i in zip(dist * 6371.0, idx, strict=True):
        cerca = pd.Series(cuencas[i[d <= max_km]])
        out.append(str(cerca.mode().iloc[0]) if len(cerca) else None)
    s = pd.Series(out, index=m.index, dtype=object)
    falta = s.isna()
    s[falta] = m.loc[falta, "mun_code"].astype(str).str[:2].map(CUENCA_PROVINCIA)
    return s


# --- SPI-12 por celda ---------------------------------------------------------


def spi(precip_12m: pd.Series, ref: tuple[int, int] = (1991, 2020)) -> pd.Series:
    """SPI de una serie mensual de lluvia acumulada (gamma por mes del año)."""
    out = pd.Series(np.nan, index=precip_12m.index)
    idx = pd.DatetimeIndex(precip_12m.index)
    for mes in range(1, 13):
        x = precip_12m[idx.month == mes]
        xi = pd.DatetimeIndex(x.index)
        r = x[(xi.year >= ref[0]) & (xi.year <= ref[1])]
        q0 = float((r <= 0).mean())
        a, loc, esc = stats.gamma.fit(r[r > 0], floc=0)
        p = q0 + (1 - q0) * stats.gamma.cdf(x, a, loc=loc, scale=esc)
        out[x.index] = stats.norm.ppf(np.clip(p, 1e-6, 1 - 1e-6))
    return out


def spi_celdas() -> pd.DataFrame:
    c = datos.tabla_plata("05_clima/clima_diario_nasa_power")
    c = c[["celda", "fecha", "precipitacion_mm"]].assign(
        fecha=lambda d: pd.to_datetime(d["fecha"])
    )
    filas = []
    for celda, g in c.groupby("celda"):
        mensual = g.set_index("fecha")["precipitacion_mm"].resample("MS").sum()
        s = spi(mensual.rolling(12).sum().dropna())
        severa = (s <= SPI_SEVERA).astype(float)
        # ventana de 12 meses con algún mes en sequía severa
        en_12 = severa.rolling(12).max().dropna()
        filas.append(
            {
                "celda": str(celda),
                "spi12_actual": round(float(s.iloc[-1]), 2),
                "pct_meses_sequia_severa": round(100 * float(severa.mean()), 1),
                "prob_sequia_meteo_12m": round(float(en_12.mean()), 3),
            }
        )
    return pd.DataFrame(filas)


# --- Índice combinado ---------------------------------------------------------


def indice_riesgo(d: pd.DataFrame) -> pd.Series:
    """Índice 0-100. Sin cuenca, las otras dos piezas se reparten su peso."""
    comp = pd.DataFrame(
        {
            "reservas": 0.5 * d["prob_reservas_bajo_40"]
            + 0.5 * d["pct_meses_bajo_40_desde_1990"] / 100,
            "sequia": (d["pct_meses_sequia_severa"] / 15).clip(0, 1),
            "aqueduct": (d["estres_hidrico_score"] / 5).clip(0, 1),
        },
        index=d.index,
    )
    pesos = pd.DataFrame(
        {k: np.where(comp[k].notna(), v, 0.0) for k, v in PESOS.items()},
        index=d.index,
    )
    total = (comp.fillna(0) * pesos).sum(axis=1) / pesos.sum(axis=1)
    return (100 * total).round(1)


def entrenar() -> tuple[pd.DataFrame, dict[str, Any], pd.DataFrame, pd.DataFrame]:
    t0 = time.time()
    series = serie_cuencas()
    elegidos, backtest, metricas = validar(series)
    print(
        f"  test: {metricas['modelo']['test']} · base {metricas['linea_base']['test']}"
    )
    resumen, prevision = simular(series, elegidos)
    meteo = spi_celdas()

    m = datos.municipios().reset_index(drop=True)
    d = m[["mun_code", "lat", "lon", "celda_clima", "estres_hidrico_score"]].copy()
    d["cuenca"] = cuenca_por_municipio(d)
    d = d.merge(resumen, on="cuenca", how="left").merge(
        meteo, left_on="celda_clima", right_on="celda", how="left"
    )
    con_cuenca = d["prob_reservas_bajo_40"].notna()
    pred = pd.DataFrame({"mun_code": d["mun_code"].astype(str)})
    pred["prob_sequia"] = np.where(
        con_cuenca, d["prob_reservas_bajo_40"], d["prob_sequia_meteo_12m"]
    ).round(3)
    pred["prob_sequia_fuente"] = np.where(
        con_cuenca, "reservas_cuenca", "spi_climatologico"
    )
    pred["cuenca"] = d["cuenca"]
    pred["pct_llenado_ultimo"] = d["pct_llenado_ultimo"]
    pred["pct_meses_bajo_40_desde_1990"] = d["pct_meses_bajo_40_desde_1990"]
    pred["spi12_actual"] = d["spi12_actual"]
    pred["pct_meses_sequia_severa"] = d["pct_meses_sequia_severa"]
    pred["riesgo_hidrico"] = indice_riesgo(d)
    pred["nivel_riesgo_hidrico"] = pd.cut(
        pred["riesgo_hidrico"], [-1, 33, 60, 101], labels=["bajo", "medio", "alto"]
    ).astype(str)
    pred["recomendacion_refrigeracion"] = pred["nivel_riesgo_hidrico"].map(
        {
            "bajo": "evaporativa viable",
            "medio": "evaporativa con reserva o reutilización",
            "alto": "evitar evaporativa (aire o circuito cerrado)",
        }
    )
    metricas.update(
        {
            "nombre": "Sequía y embalses: reservas por cuenca + SPI-12 + Aqueduct",
            "filtro_web": ["riesgo"],
            "modelos_comparados": NOMBRES,
            "modelo_por_cuenca": elegidos,
            "umbral_reservas_pct": UMBRAL,
            "simulaciones": SIMULACIONES,
            "pesos_indice": PESOS,
            "municipios_por_fuente": pred["prob_sequia_fuente"]
            .value_counts()
            .to_dict(),
            "municipios_por_nivel": pred["nivel_riesgo_hidrico"]
            .value_counts()
            .to_dict(),
            "cuencas_hoy": resumen.sort_values(
                "prob_reservas_bajo_40", ascending=False
            ).to_dict(orient="records"),
            "notas": [
                "Las métricas son del % de llenado de los embalses, en puntos de %.",
                "El umbral del 40 % es una referencia; cada plan de sequía usa sus "
                "propios índices.",
                "La cuenca se asigna por los embalses más cercanos y puede fallar "
                "cerca de una divisoria.",
                "Los pesos del índice son una decisión del equipo, no están "
                "calibrados con restricciones reales.",
            ],
            "segundos": round(time.time() - t0, 1),
        }
    )
    return pred, metricas, backtest, prevision


def main() -> None:
    pred, metricas, backtest, prevision = entrenar()
    destino = entrega.guardar_entrega(ID, pred, metricas)
    backtest.to_parquet(destino / "backtest.parquet", compression="zstd", index=False)
    prevision.to_parquet(
        destino / "prevision_cuencas.parquet", compression="zstd", index=False
    )
    print(f"Entrega {ID} en {destino}")
    print(pred["nivel_riesgo_hidrico"].value_counts().to_string())


if __name__ == "__main__":
    main()
