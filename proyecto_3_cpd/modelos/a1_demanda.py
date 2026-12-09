"""A1 · Demanda eléctrica mensual por comunidad autónoma, hasta 2035.

Se comparan cinco modelos sobre el logaritmo de la demanda:

- ``ingenuo``: el mismo mes del año anterior (la línea base).
- ``ets``: Holt-Winters con tendencia amortiguada y estacionalidad anual.
- ``sarima``: SARIMA(1,0,1)(0,1,1)12.
- ``sarimax``: el mismo SARIMA con variables de clima y calendario: grados-día de
  calefacción y de refrigeración (temperatura ponderada por población), días
  laborables y el confinamiento de 2020.
- ``gbm``: gradient boosting (scikit-learn) que predice la variación interanual
  a partir de las mismas variables. Es un único modelo para todas las comunidades,
  porque cada una tiene solo 132 meses.

Validación: backtest con origen móvil. Se entrena hasta diciembre de 2021 y se
predicen los 12 meses de 2022; luego hasta 2022 y se predice 2023, etc.

- **Selección** (2022-2024): para cada comunidad gana el modelo con menor MAPE
  medio en esos tres años.
- **Test** (2025): el error que se reporta es el del ganador en 2025, un año que
  no se ha usado para elegir. Así la cifra no sale optimista por haber elegido
  el modelo mirando el mismo año con el que se evalúa.

Con el ganador se hace la previsión hasta 2035 con intervalos del 80 % y del 95 %.

Reconciliación: España se modela como una serie más, así que su previsión no
coincide con la suma de las comunidades. Se prueban tres formas de hacerlas
cuadrar (ascendente, proporcional y mínimos cuadrados ponderados); se elige con
2023-2024 y se mide en 2025, igual que los modelos. ``prevision_mwh`` guarda la
previsión reconciliada y ``prevision_base_mwh`` la del modelo sin ajustar.
"""

from __future__ import annotations

import json
import warnings
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd

from proyecto_3_cpd.core import datos

ID = "A1"
ESPANA = "España"
# 'Peninsular' ya es la suma de las comunidades peninsulares
AGREGADOS_REE = {"Peninsular"}
ANIOS_TEST = (2022, 2023, 2024, 2025)
ANIO_FINAL_TEST = 2025  # año reservado: no se usa para elegir el modelo
ANIO_FINAL = 2035
MODELOS = ("ingenuo", "ets", "sarima", "sarimax", "gbm")
NOMBRES = {
    "ingenuo": "Ingenuo estacional (mismo mes del año anterior)",
    "ets": "ETS(A,Ad,A) sobre log(demanda)",
    "sarima": "SARIMA(1,0,1)(0,1,1)12 sobre log(demanda)",
    "sarimax": "SARIMAX(1,0,1)(0,1,1)12 + grados-día, laborables y COVID",
    "gbm": "Gradient boosting sobre la variación interanual",
}
# Grados-día: base 18 °C para calefacción y 21 °C para refrigeración
BASE_HDD, BASE_CDD = 18.0, 21.0
EXOG = ["hdd", "cdd", "laborables", "covid"]
SEMILLA = 42


def carpeta() -> Path:
    return datos.GOLD_DIR / "modelos" / ID


def _num(x: object) -> float:
    """Escalar de pandas/numpy a float (para que mypy no se pierda con los tipos)."""
    return float(cast(Any, x))


# --- Datos -----------------------------------------------------------------


@lru_cache(maxsize=1)
def demanda() -> pd.DataFrame:
    """Demanda mensual (MWh) en formato largo: fecha, ccaa, demanda_mwh.

    Incluye la serie ``España`` (suma de todas las comunidades).
    """
    d = datos.tabla_plata("03_energia/demanda_electrica_ccaa_mensual")
    d = d[~d["ccaa"].isin(AGREGADOS_REE)].copy()
    d["fecha"] = pd.to_datetime(d["fecha"])
    total = pd.DataFrame(d.groupby("fecha", as_index=False)["demanda_mwh"].sum())
    total["ccaa"] = ESPANA
    total["ree_geo_id"] = -1
    partes: list[pd.DataFrame] = [d, total]
    out = pd.concat(partes, ignore_index=True)
    return out[["fecha", "ccaa", "ree_geo_id", "demanda_mwh"]]


@lru_cache(maxsize=1)
def clima_mensual() -> pd.DataFrame:
    """Grados-día mensuales por comunidad, ponderando cada celda por población.

    Columnas: fecha, ree_geo_id (``-1`` = España), hdd, cdd, temp_media_c.
    """
    m = datos.municipios()[["ree_geo_id", "celda_clima", "poblacion"]].dropna()
    m["ree_geo_id"] = m["ree_geo_id"].astype(int)
    pesos = m.groupby(["ree_geo_id", "celda_clima"], as_index=False)["poblacion"].sum()
    nacional = m.groupby("celda_clima", as_index=False)["poblacion"].sum()
    nacional["ree_geo_id"] = -1
    pesos = pd.concat([pesos, nacional], ignore_index=True)

    c = pd.read_parquet(
        datos.SILVER_DIR / "05_clima" / "clima_diario_nasa_power.parquet",
        columns=["celda", "fecha", "temp_media_c"],
    )
    c = c[pd.to_datetime(c["fecha"]) >= pd.Timestamp("2014-01-01")].copy()
    c["fecha"] = pd.to_datetime(c["fecha"]).dt.to_period("M").dt.to_timestamp()
    c["celda"] = c["celda"].astype(str)
    c["hdd"] = (BASE_HDD - c["temp_media_c"]).clip(lower=0)
    c["cdd"] = (c["temp_media_c"] - BASE_CDD).clip(lower=0)
    mensual = c.groupby(["celda", "fecha"], as_index=False).agg(
        hdd=("hdd", "sum"), cdd=("cdd", "sum"), temp_media_c=("temp_media_c", "mean")
    )
    pesos["celda_clima"] = pesos["celda_clima"].astype(str)
    j = mensual.merge(pesos, left_on="celda", right_on="celda_clima")
    cols = ["hdd", "cdd", "temp_media_c"]
    for col in cols:
        j[col] = j[col] * j["poblacion"]
    g = j.groupby(["ree_geo_id", "fecha"])
    out = g[cols].sum().div(g["poblacion"].sum(), axis=0).reset_index()
    return out


def calendario(fechas: pd.DatetimeIndex) -> pd.DataFrame:
    """Días laborables (lunes a viernes) del mes y marca del confinamiento."""
    inicio = fechas.values.astype("datetime64[D]")
    fin = (fechas + pd.offsets.MonthBegin(1)).values.astype("datetime64[D]")
    lab = np.busday_count(inicio, fin)
    covid = (
        (fechas >= pd.Timestamp("2020-03-01")) & (fechas <= pd.Timestamp("2020-06-01"))
    ).astype(float)
    return pd.DataFrame({"laborables": lab, "covid": covid}, index=fechas)


def exogenas(ree_geo_id: int, fechas: pd.DatetimeIndex) -> pd.DataFrame:
    """Variables exógenas para unas fechas, históricas o futuras.

    En el futuro, los grados-día son la media de cada mes en 2016-2025
    (climatología reciente): no se predice el tiempo, solo su valor típico.
    """
    cl = clima_mensual()
    cl = cl[cl["ree_geo_id"] == ree_geo_id].set_index("fecha")
    tipico = (
        cl[
            (pd.DatetimeIndex(cl.index).year >= 2016)
            & (pd.DatetimeIndex(cl.index).year <= 2025)
        ]
        .groupby(lambda f: f.month)[["hdd", "cdd"]]
        .mean()
    )
    x = calendario(fechas)
    hist = cl.reindex(fechas)[["hdd", "cdd"]]
    for col in ("hdd", "cdd"):
        meses = pd.Series(fechas.month, index=fechas)
        x[col] = hist[col].fillna(meses.map(tipico[col]))
    return x[EXOG].astype(float)


def _siguientes(s: pd.Series, h: int) -> pd.DatetimeIndex:
    """Los ``h`` meses que siguen al final de ``s``."""
    return pd.date_range(s.index[-1] + pd.offsets.MonthBegin(1), periods=h, freq="MS")


def serie(ccaa: str) -> tuple[pd.Series, int]:
    d = demanda()
    d = d[d["ccaa"] == ccaa]
    s = d.set_index("fecha")["demanda_mwh"].sort_index().asfreq("MS")
    return s, int(d["ree_geo_id"].iloc[0])


def comunidades() -> list[str]:
    return [ESPANA, *sorted(set(demanda()["ccaa"]) - {ESPANA})]


# --- Modelos ---------------------------------------------------------------


@dataclass
class Prediccion:
    media: np.ndarray
    # Intervalos (pueden faltar: se completan con los errores del backtest)
    inf80: np.ndarray | None = None
    sup80: np.ndarray | None = None
    inf95: np.ndarray | None = None
    sup95: np.ndarray | None = None


def _silencio() -> Any:
    w = warnings.catch_warnings()
    w.__enter__()
    warnings.simplefilter("ignore")
    return w


def _ingenuo(s: pd.Series, h: int) -> Prediccion:
    ultimo = s.iloc[-12:].to_numpy()
    return Prediccion(np.tile(ultimo, h // 12 + 1)[:h])


def _ets(s: pd.Series, h: int) -> Prediccion:
    from statsmodels.tsa.exponential_smoothing.ets import ETSModel

    w = _silencio()
    try:
        m = ETSModel(
            np.log(s),
            error="add",
            trend="add",
            damped_trend=True,
            seasonal="add",
            seasonal_periods=12,
        ).fit(disp=False)
        f80 = m.get_prediction(start=len(s), end=len(s) + h - 1).summary_frame(
            alpha=0.2
        )
        f95 = m.get_prediction(start=len(s), end=len(s) + h - 1).summary_frame(
            alpha=0.05
        )
    finally:
        w.__exit__(None, None, None)
    return Prediccion(
        np.exp(f80["mean"].to_numpy()),
        np.exp(f80["pi_lower"].to_numpy()),
        np.exp(f80["pi_upper"].to_numpy()),
        np.exp(f95["pi_lower"].to_numpy()),
        np.exp(f95["pi_upper"].to_numpy()),
    )


def _sarimax(
    s: pd.Series, h: int, x: pd.DataFrame | None = None, xf: pd.DataFrame | None = None
) -> Prediccion:
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    w = _silencio()
    try:
        m = SARIMAX(
            np.log(s),
            exog=x,
            order=(1, 0, 1),
            seasonal_order=(0, 1, 1, 12),
        ).fit(disp=False)
        f = m.get_forecast(h, exog=xf)
        ci80 = np.exp(f.conf_int(alpha=0.2).to_numpy())
        ci95 = np.exp(f.conf_int(alpha=0.05).to_numpy())
    finally:
        w.__exit__(None, None, None)
    return Prediccion(
        np.exp(np.asarray(f.predicted_mean)),
        ci80[:, 0],
        ci80[:, 1],
        ci95[:, 0],
        ci95[:, 1],
    )


def _tabla_gbm(ccaas: list[str]) -> pd.DataFrame:
    """Filas (comunidad, mes) con el objetivo y las variables del GBM.

    Objetivo: log(demanda) − log(demanda hace 12 meses). Las variables son las
    exógenas del mes y su diferencia con las del mismo mes del año anterior.
    """
    filas = []
    for c in ccaas:
        s, rid = serie(c)
        x = exogenas(rid, pd.DatetimeIndex(s.index))
        t = x.copy()
        t["ccaa"] = c
        t["y"] = np.log(s)
        filas.append(t)
    return pd.concat(filas)


def _gbm_variables(t: pd.DataFrame) -> pd.DataFrame:
    v = pd.DataFrame(index=t.index)
    v["mes"] = pd.DatetimeIndex(t.index).month
    for col in EXOG:
        v[col] = t[col]
        v[f"d_{col}"] = t[col] - t[f"{col}_12"]
    return v


class GBM:
    """Un único modelo para todas las comunidades (predice variación interanual)."""

    def __init__(self, hasta: pd.Timestamp) -> None:
        from sklearn.ensemble import HistGradientBoostingRegressor

        t = _tabla_gbm([c for c in comunidades() if c != ESPANA])
        t = t[t.index <= hasta]
        partes = []
        for _, g in t.groupby("ccaa"):
            g = g.sort_index()
            for col in [*EXOG, "y"]:
                g[f"{col}_12"] = g[col].shift(12)
            partes.append(g.dropna())
        tr = pd.concat(partes)
        self.modelo = HistGradientBoostingRegressor(
            max_iter=300, learning_rate=0.05, max_depth=3, random_state=SEMILLA
        ).fit(_gbm_variables(tr), tr["y"] - tr["y_12"])

    def predecir(self, s: pd.Series, rid: int, h: int) -> Prediccion:
        """Predicción recursiva: cada año usa la predicción del anterior."""
        fechas = _siguientes(s, h)
        todas = pd.DatetimeIndex(pd.DatetimeIndex(s.index).append(fechas))
        x = exogenas(rid, todas)
        y = np.log(s.reindex(todas)).to_numpy().copy()
        n = len(s)
        for i in range(n, n + h):
            fila = x.iloc[[i]].copy()
            for col in EXOG:
                fila[f"{col}_12"] = x[col].iloc[i - 12]
            y[i] = y[i - 12] + float(self.modelo.predict(_gbm_variables(fila))[0])
        return Prediccion(np.exp(y[n:]))


def predecir(
    modelo: str, s: pd.Series, rid: int, h: int, gbm: GBM | None = None
) -> Prediccion:
    if modelo == "ingenuo":
        return _ingenuo(s, h)
    if modelo == "ets":
        return _ets(s, h)
    if modelo == "sarima":
        return _sarimax(s, h)
    if modelo == "sarimax":
        fechas = _siguientes(s, h)
        return _sarimax(
            s, h, exogenas(rid, pd.DatetimeIndex(s.index)), exogenas(rid, fechas)
        )
    if modelo == "gbm":
        assert gbm is not None
        return gbm.predecir(s, rid, h)
    raise ValueError(modelo)


# --- Entrenamiento ---------------------------------------------------------


def _mape(real: np.ndarray, pred: np.ndarray) -> float:
    return float(np.mean(np.abs(real - pred) / real) * 100)


def backtest() -> pd.DataFrame:
    """Predicciones de cada modelo en cada año de test (origen móvil)."""
    filas = []
    for anio in ANIOS_TEST:
        hasta = pd.Timestamp(f"{anio - 1}-12-01")
        gbm = GBM(hasta)
        for c in comunidades():
            s, rid = serie(c)
            entreno = s[s.index <= hasta]
            real = s[pd.DatetimeIndex(s.index).year == anio]
            for m in MODELOS:
                p = predecir(m, entreno, rid, 12, gbm)
                filas.append(
                    pd.DataFrame(
                        {
                            "ccaa": c,
                            "modelo": m,
                            "anio_test": anio,
                            "fecha": real.index,
                            "real": real.to_numpy(),
                            "prediccion": p.media,
                        }
                    )
                )
    return pd.concat(filas, ignore_index=True)


def resumen_backtest(bt: pd.DataFrame) -> pd.DataFrame:
    """MAPE y MAE por comunidad y modelo (media de los años que haya en ``bt``)."""
    bt = bt.assign(
        ape=(bt["real"] - bt["prediccion"]).abs() / bt["real"] * 100,
        ae=(bt["real"] - bt["prediccion"]).abs(),
    )
    por_anio = bt.groupby(["ccaa", "modelo", "anio_test"], as_index=False).agg(
        mape=("ape", "mean"), mae=("ae", "mean")
    )
    return por_anio.groupby(["ccaa", "modelo"], as_index=False).agg(
        mape=("mape", "mean"), mae=("mae", "mean"), mape_peor_anio=("mape", "max")
    )


def _intervalos_empiricos(
    bt: pd.DataFrame, ccaa: str, modelo: str, media: np.ndarray
) -> dict[str, np.ndarray]:
    """Intervalos a partir de los errores relativos del backtest.

    Para modelos sin intervalo propio (ingenuo, gbm). El error del backtest es a
    un año vista; a k años se ensancha con √k (como un paseo aleatorio).
    """
    b = bt[(bt["ccaa"] == ccaa) & (bt["modelo"] == modelo)]
    err = np.log((b["real"] / b["prediccion"]).to_numpy())
    k = np.sqrt(np.arange(len(media)) // 12 + 1)
    out = {}
    for nombre, q in (("80", (0.10, 0.90)), ("95", (0.025, 0.975))):
        lo, hi = np.quantile(err, q)
        out[f"inf{nombre}"] = media * np.exp(lo * k)
        out[f"sup{nombre}"] = media * np.exp(hi * k)
    return out


# --- Reconciliación ---------------------------------------------------------
#
# La serie España se modela aparte, así que su previsión no coincide con la suma
# de las comunidades. Reconciliar = ajustar las 20 previsiones para que sí sumen.

METODOS_RECONCILIACION = ("sin_reconciliar", "ascendente", "proporcional", "wls")
NOMBRES_RECONCILIACION = {
    "sin_reconciliar": "Sin reconciliar",
    "ascendente": "Ascendente (España = suma de comunidades)",
    "proporcional": "Proporcional (comunidades escaladas a España)",
    "wls": "Mínimos cuadrados ponderados (MinT-WLS)",
}


def reconciliar(
    base: pd.DataFrame, metodo: str, varianzas: pd.Series | None = None
) -> pd.DataFrame:
    """Reconcilia previsiones de una fila por mes y una columna por serie.

    ``base`` tiene la columna ``España`` y una por comunidad. Devuelve el mismo
    formato, con España igual a la suma de las comunidades (salvo
    ``sin_reconciliar``).

    - ascendente: se descarta la previsión de España y se suman las comunidades.
    - proporcional: cada mes, las comunidades se multiplican por el mismo
      factor para que sumen la previsión de España.
    - wls: mínimos cuadrados ponderados (Wickramasuriya, Athanasopoulos y
      Hyndman, 2019) con matriz diagonal de varianzas de error: cada serie se
      mueve más cuanto peor la predice su modelo.
    """
    regiones = [c for c in base.columns if c != ESPANA]
    out = base.copy()
    if metodo == "sin_reconciliar":
        return out
    if metodo == "ascendente":
        out[ESPANA] = base[regiones].sum(axis=1)
        return out
    if metodo == "proporcional":
        factor = base[ESPANA] / base[regiones].sum(axis=1)
        out[regiones] = base[regiones].mul(factor, axis=0)
        out[ESPANA] = out[regiones].sum(axis=1)
        return out
    if metodo == "wls":
        if varianzas is None:
            raise ValueError("wls necesita las varianzas de error de cada serie")
        orden = [ESPANA, *regiones]
        n = len(regiones)
        s = np.vstack([np.ones((1, n)), np.eye(n)])  # matriz de suma (n+1 x n)
        w_inv = np.diag(1 / varianzas.loc[orden].to_numpy(dtype=float))
        g = np.linalg.solve(s.T @ w_inv @ s, s.T @ w_inv)  # n x (n+1)
        y = base[orden].to_numpy(dtype=float)
        rec = y @ g.T @ s.T
        out = pd.DataFrame(rec, index=base.index, columns=orden)[base.columns]
        out.columns = base.columns  # conserva el nombre del eje (``ccaa``)
        return out
    raise ValueError(metodo)


def _varianzas(
    bt: pd.DataFrame, ganadores: pd.DataFrame, anios: list[int]
) -> pd.Series:
    """Error cuadrático medio (MWh²) del modelo elegido de cada serie."""
    b = bt[bt["anio_test"].isin(anios)]
    b = b[b["modelo"] == b["ccaa"].map(ganadores["modelo"])]
    return ((b["real"] - b["prediccion"]) ** 2).groupby(b["ccaa"]).mean()


def evaluar_reconciliacion(bt: pd.DataFrame, ganadores: pd.DataFrame) -> pd.DataFrame:
    """Predicciones del backtest reconciliadas con cada método.

    Columnas: anio_test, metodo, ccaa, fecha, real, prediccion. Las varianzas
    del WLS de un año salen solo de los años anteriores del backtest, así que
    el primer año (2022) no se evalúa.
    """
    ganador = bt["ccaa"].map(ganadores["modelo"])
    b = bt[bt["modelo"] == ganador]
    filas = []
    for anio in ANIOS_TEST[1:]:
        ba = b[b["anio_test"] == anio]
        base = ba.pivot(index="fecha", columns="ccaa", values="prediccion")
        real = ba.pivot(index="fecha", columns="ccaa", values="real")
        var = _varianzas(bt, ganadores, [a for a in ANIOS_TEST if a < anio])
        for m in METODOS_RECONCILIACION:
            rec = reconciliar(base, m, var)
            largo = pd.DataFrame(
                {
                    "prediccion": rec.stack(),
                    "real": real.stack(),
                }
            ).reset_index()
            filas.append(largo.assign(anio_test=anio, metodo=m))
    return pd.concat(filas, ignore_index=True)


def _mape_reconciliacion(ev: pd.DataFrame) -> pd.DataFrame:
    """MAPE por año, método y serie."""
    ape = (ev["real"] - ev["prediccion"]).abs() / ev["real"] * 100
    out = ev.assign(mape=ape).groupby(["anio_test", "metodo", "ccaa"], as_index=False)
    return pd.DataFrame(out["mape"].mean())


def _resumen_reconciliacion(ev: pd.DataFrame, anios: list[int]) -> dict[str, Any]:
    e = _mape_reconciliacion(ev[ev["anio_test"].isin(anios)])
    out: dict[str, Any] = {}
    for m in METODOS_RECONCILIACION:
        em = e[e["metodo"] == m]
        reg = em[em["ccaa"] != ESPANA]
        out[m] = {
            "mape_espana": round(_num(em[em["ccaa"] == ESPANA]["mape"].mean()), 2),
            "mape_medio_comunidades": round(_num(reg["mape"].mean()), 2),
            "mape_medio_todas": round(_num(em["mape"].mean()), 2),
        }
    return out


def entrenar(verbose: bool = True) -> dict[str, Any]:
    """Backtest, elección del modelo por comunidad y previsión hasta 2035."""
    bt = backtest()
    sel = resumen_backtest(bt[bt["anio_test"] < ANIO_FINAL_TEST])
    test = resumen_backtest(bt[bt["anio_test"] == ANIO_FINAL_TEST]).set_index(
        ["ccaa", "modelo"]
    )
    ganadores = sel.loc[sel.groupby("ccaa")["mape"].idxmin()].set_index("ccaa")

    gbm = GBM(pd.Timestamp("2025-12-01"))
    filas = []
    for c in comunidades():
        s, rid = serie(c)
        h = (ANIO_FINAL - s.index[-1].year) * 12
        m = str(ganadores.loc[c, "modelo"])
        p = predecir(m, s, rid, h, gbm)
        iv = (
            {"inf80": p.inf80, "sup80": p.sup80, "inf95": p.inf95, "sup95": p.sup95}
            if p.inf80 is not None
            else _intervalos_empiricos(bt, c, m, p.media)
        )
        fechas = _siguientes(s, h)
        filas.append(
            pd.DataFrame(
                {
                    "fecha": fechas,
                    "ccaa": c,
                    "modelo": m,
                    "prevision_mwh": p.media,
                    "inf_80": iv["inf80"],
                    "sup_80": iv["sup80"],
                    "inf_95": iv["inf95"],
                    "sup_95": iv["sup95"],
                }
            )
        )
        if verbose:
            print(f"  {c}: {m} (MAPE test {_num(test.loc[(c, m), 'mape']):.2f} %)")
    pred = pd.concat(filas, ignore_index=True)

    # Reconciliación: método elegido con los años de selección, medido en el de test
    ev = evaluar_reconciliacion(bt, ganadores)
    anios_sel_rec = [a for a in ANIOS_TEST[1:] if a < ANIO_FINAL_TEST]
    sel_rec = _resumen_reconciliacion(ev, anios_sel_rec)
    metodo_rec = min(sel_rec, key=lambda m: sel_rec[m]["mape_medio_todas"])
    test_rec = _resumen_reconciliacion(ev, [ANIO_FINAL_TEST])
    mape_rec = _mape_reconciliacion(
        ev[(ev["anio_test"] == ANIO_FINAL_TEST) & (ev["metodo"] == metodo_rec)]
    ).set_index("ccaa")["mape"]
    bt_rec = ev[ev["metodo"] == metodo_rec].drop(columns="metodo")

    base = pred.pivot(index="fecha", columns="ccaa", values="prevision_mwh")
    rec = reconciliar(base, metodo_rec, _varianzas(bt, ganadores, list(ANIOS_TEST)))
    factor = pd.Series((rec / base).stack(), name="factor").reset_index()
    pred = pred.merge(factor, on=["fecha", "ccaa"])
    pred["prevision_base_mwh"] = pred["prevision_mwh"]
    for col in ("prevision_mwh", "inf_80", "sup_80", "inf_95", "sup_95"):
        pred[col] = pred[col] * pred["factor"]
    pred = pred.drop(columns="factor")
    anual = pred[pd.DatetimeIndex(pred["fecha"]).year == ANIO_FINAL]
    anual_base = anual.groupby("ccaa")["prevision_base_mwh"].sum()
    regiones_ = [c for c in comunidades() if c != ESPANA]
    if verbose:
        print(f"  Reconciliación: {metodo_rec}")

    def _ccaa(c: str) -> dict[str, Any]:
        m = str(ganadores.loc[c, "modelo"])
        t, ti = test.loc[(c, m), "mape"], test.loc[(c, "ingenuo"), "mape"]
        return {
            "modelo": m,
            "mape_seleccion": round(_num(ganadores.loc[c, "mape"]), 2),
            "mape_test": round(_num(t), 2),
            "mape_test_reconciliado": round(_num(mape_rec.loc[c]), 2),
            "mape_test_ingenuo": round(_num(ti), 2),
            "mejora_vs_ingenuo_pct": round((1 - _num(t) / _num(ti)) * 100, 1),
            "mape_seleccion_por_modelo": {
                str(r.modelo): round(_num(r.mape), 2)
                for r in sel[sel["ccaa"] == c].itertuples()
            },
        }

    por_ccaa = {c: _ccaa(c) for c in comunidades()}
    regiones = [c for c in comunidades() if c != ESPANA]
    global_ = sel[sel["ccaa"] != ESPANA].groupby("modelo")["mape"].mean()
    test_ganador = np.mean([por_ccaa[c]["mape_test"] for c in regiones])
    test_ingenuo = np.mean([por_ccaa[c]["mape_test_ingenuo"] for c in regiones])
    metricas = {
        "id": ID,
        "nombre": "Demanda eléctrica mensual por comunidad autónoma",
        "objetivo": "demanda_mwh mensual (REE), hasta diciembre de 2035",
        "modelos": NOMBRES,
        "validacion": (
            "Backtest con origen móvil: se entrena hasta diciembre del año anterior "
            "y se predicen sus 12 meses. El modelo de cada comunidad se elige con "
            f"{ANIOS_TEST[0]}-{ANIO_FINAL_TEST - 1} y se evalúa en "
            f"{ANIO_FINAL_TEST}, que no se usa para elegir. Métrica: MAPE."
        ),
        "test": {
            "anio": ANIO_FINAL_TEST,
            "mape_medio_ganadores": round(float(test_ganador), 2),
            "mape_medio_ingenuo": round(float(test_ingenuo), 2),
            "mejora_vs_ingenuo_pct": round(
                float((1 - test_ganador / test_ingenuo) * 100), 1
            ),
        },
        # Campos del contrato de entregas (docs/modelos_contrato.md)
        "filtro_web": ["capacidad de red"],
        "tipo_validacion": (
            f"Origen móvil: elegir en {ANIOS_TEST[0]}-{ANIO_FINAL_TEST - 1}, "
            f"test {ANIO_FINAL_TEST}"
        ),
        "modelo": {
            "nombre": "El mejor de 5 por comunidad "
            "(SARIMAX, ETS, GBM, SARIMA, ingenuo)",
            "test": {"mape_pct": round(float(test_ganador), 2)},
        },
        "linea_base": {
            "nombre": "ingenuo estacional (mismo mes del año anterior)",
            "test": {"mape_pct": round(float(test_ingenuo), 2)},
        },
        "variables": {
            "hdd": f"grados-día de calefacción del mes (base {BASE_HDD:g} °C)",
            "cdd": f"grados-día de refrigeración del mes (base {BASE_CDD:g} °C)",
            "laborables": "días de lunes a viernes del mes",
            "covid": "confinamiento (marzo a junio de 2020)",
            "nota": (
                "Temperatura diaria NASA POWER ponderada por la población de cada "
                "celda. En el futuro se usa la media de cada mes en 2016-2025."
            ),
        },
        "mape_seleccion_medio_por_modelo": {
            str(k): round(float(v), 2) for k, v in global_.sort_values().items()
        },
        "veces_ganador": {
            str(k): int(v) for k, v in ganadores["modelo"].value_counts().items()
        },
        "por_ccaa": por_ccaa,
        "reconciliacion": {
            "metodo": metodo_rec,
            "nombre": NOMBRES_RECONCILIACION[metodo_rec],
            "metodos": NOMBRES_RECONCILIACION,
            "regla": (
                "Se elige el método con menor MAPE medio de las 20 series (España y "
                f"comunidades) en {anios_sel_rec[0]}-{anios_sel_rec[-1]} y se mide "
                f"en {ANIO_FINAL_TEST}. {ANIOS_TEST[0]} no se usa porque el método "
                "WLS necesita errores de años anteriores."
            ),
            "anios_seleccion": [anios_sel_rec[0], anios_sel_rec[-1]],
            "seleccion": sel_rec,
            "test": test_rec,
            "anio_final": ANIO_FINAL,
            "espana_anio_final_gwh": {
                "modelo_directo": round(_num(anual_base.loc[ESPANA]) / 1000, 1),
                "suma_comunidades": round(
                    _num(anual_base.loc[regiones_].sum()) / 1000, 1
                ),
                "reconciliada": round(
                    _num(anual[anual["ccaa"] == ESPANA]["prevision_mwh"].sum()) / 1000,
                    1,
                ),
            },
        },
        "semilla": SEMILLA,
        "fecha_entrenamiento": date.today().isoformat(),
    }

    destino = carpeta()
    destino.mkdir(parents=True, exist_ok=True)
    pred.to_parquet(destino / "predicciones.parquet", index=False)
    bt.to_parquet(destino / "backtest.parquet", index=False)
    bt_rec.to_parquet(destino / "backtest_reconciliado.parquet", index=False)
    (destino / "metricas.json").write_text(
        json.dumps(metricas, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return metricas
