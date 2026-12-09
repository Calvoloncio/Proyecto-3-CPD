"""Modelos de series temporales: demanda eléctrica (10 años) y precio de la luz.

- Demanda: suavizado exponencial ETS (Holt-Winters) con tendencia amortiguada y
  estacionalidad anual, por comunidad autónoma o para toda España.
- Precio: SARIMA(1,0,0)(1,0,0)12 con constante sobre el logaritmo del precio
  mayorista mensual. Es estacionario (el precio vuelve a su media): los modelos
  con diferenciación extrapolaban la subida de la crisis del gas de 2022.

Cada modelo se valida con un backtest: se entrena sin los últimos meses y se
compara el error (MAPE) con un modelo ingenuo (repetir el mismo mes del año
anterior). Si el modelo no gana al ingenuo, no aporta nada.

Si ya se han entrenado los modelos del plan (``python -m
proyecto_3_cpd.modelos.entrenar``), la demanda sale de A1 (cinco modelos
comparados por comunidad) y los escenarios de precio a 20 años de A3.
"""

from __future__ import annotations

import json
import warnings
from functools import lru_cache
from typing import Any, cast

import numpy as np
import pandas as pd

from proyecto_3_cpd.core import datos

ESPANA = "España"
# 'Peninsular' ya es la suma de las comunidades peninsulares: no se suma otra vez
AGREGADOS_REE = {"Peninsular"}


def _num(x: object) -> float:
    """Escalar de pandas/numpy a float (para que mypy no se pierda con los tipos)."""
    return float(cast(Any, x))


def _mape(real: np.ndarray, pred: np.ndarray) -> float:
    return float(np.mean(np.abs((real - pred) / real)) * 100)


def _mae(real: np.ndarray, pred: np.ndarray) -> float:
    return float(np.mean(np.abs(real - pred)))


def serie_demanda(ccaa: str | None = None) -> pd.Series:
    """Demanda mensual (MWh) de una comunidad o de España, con índice mensual."""
    d = datos.tabla_plata("03_energia/demanda_electrica_ccaa_mensual")
    d = d[~d["ccaa"].isin(AGREGADOS_REE)]
    if ccaa and ccaa != ESPANA:
        d = d[d["ccaa"] == ccaa]
        if d.empty:
            raise KeyError(ccaa)
    s = d.groupby(pd.to_datetime(d["fecha"]))["demanda_mwh"].sum().sort_index()
    return s.asfreq("MS")


def comunidades() -> list[str]:
    d = datos.tabla_plata("03_energia/demanda_electrica_ccaa_mensual")
    return [ESPANA, *sorted(set(d["ccaa"].dropna()) - AGREGADOS_REE)]


def serie_precio() -> pd.Series:
    d = datos.tabla_plata("03_energia/precio_spot_mensual")
    s = d.set_index(pd.to_datetime(d["fecha"]))["precio_medio_eur_mwh"].sort_index()
    return s.asfreq("MS")


def _ets(s: pd.Series) -> Any:
    from statsmodels.tsa.exponential_smoothing.ets import ETSModel

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return ETSModel(
            s,
            error="add",
            trend="add",
            damped_trend=True,
            seasonal="add",
            seasonal_periods=12,
        ).fit(disp=False)


def _sarima(s: pd.Series) -> Any:
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return SARIMAX(
            np.log(s), order=(1, 0, 0), seasonal_order=(1, 0, 0, 12), trend="c"
        ).fit(disp=False)


def _fechas(idx: pd.Index) -> list[str]:
    return [f.strftime("%Y-%m") for f in pd.DatetimeIndex(idx)]


def _demanda_a1(ccaa: str) -> dict[str, Any] | None:
    """Previsión de la demanda desde los resultados guardados de A1 (si existen)."""
    from proyecto_3_cpd.modelos import a1_demanda as a1

    carpeta = a1.carpeta()
    if not (carpeta / "metricas.json").exists():
        return None
    metricas = json.loads((carpeta / "metricas.json").read_text(encoding="utf-8"))
    if ccaa not in metricas["por_ccaa"]:
        return None
    info = metricas["por_ccaa"][ccaa]
    p = pd.read_parquet(carpeta / "predicciones.parquet")
    p = p[p["ccaa"] == ccaa].set_index("fecha").sort_index()
    bt = pd.read_parquet(carpeta / "backtest.parquet")
    bt = bt[(bt["ccaa"] == ccaa) & (bt["anio_test"] == a1.ANIO_FINAL_TEST)]
    gan = bt[bt["modelo"] == info["modelo"]].sort_values("fecha")
    ing = bt[bt["modelo"] == "ingenuo"].sort_values("fecha")
    # La previsión guardada está reconciliada: su error es el del backtest reconciliado
    rec = metricas.get("reconciliacion")
    ruta_rec = carpeta / "backtest_reconciliado.parquet"
    mape_modelo = info["mape_test"]
    if rec is not None and ruta_rec.exists():
        br = pd.read_parquet(ruta_rec)
        br = br[(br["ccaa"] == ccaa) & (br["anio_test"] == a1.ANIO_FINAL_TEST)]
        gan = br.sort_values("fecha")
        mape_modelo = info.get("mape_test_reconciliado", mape_modelo)
    real = gan["real"].to_numpy()

    s = serie_demanda(ccaa)
    anual = s.groupby(pd.DatetimeIndex(s.index).year).sum()
    anual_pred = p["prevision_mwh"].groupby(pd.DatetimeIndex(p.index).year).sum()
    ultimo_anio = int(anual.index[-1])
    anios = int(anual_pred.index[-1]) - ultimo_anio
    crec = (anual_pred.iloc[-1] / anual.loc[ultimo_anio]) ** (1 / anios) - 1
    nombre_modelo = a1.NOMBRES[info["modelo"]]
    metodo_rec = None if rec is None else rec["metodo"]
    if ccaa == a1.ESPANA and metodo_rec == "ascendente":
        nombre_modelo = "Suma de las previsiones de las comunidades"
    elif metodo_rec in ("proporcional", "wls"):
        # Con el método ascendente las comunidades no cambian
        nombre_modelo += f" · reconciliado ({metodo_rec})"
    return {
        "ccaa": ccaa,
        "modelo": nombre_modelo,
        "fuente": "A1",
        "historico": {"fecha": _fechas(s.index), "valor": s.round(0).tolist()},
        "prevision": {
            "fecha": _fechas(p.index),
            "valor": p["prevision_mwh"].round(0).tolist(),
            "inferior": p["inf_95"].round(0).tolist(),
            "superior": p["sup_95"].round(0).tolist(),
        },
        "backtest": {
            "meses": len(gan),
            "fecha": _fechas(pd.DatetimeIndex(gan["fecha"])),
            "real": real.round(0).tolist(),
            "prediccion": gan["prediccion"].round(0).tolist(),
            "mape_modelo": mape_modelo,
            "mape_ingenuo": info["mape_test_ingenuo"],
            "mae_modelo": round(_mae(real, gan["prediccion"].to_numpy()), 0),
            "mae_ingenuo": round(_mae(real, ing["prediccion"].to_numpy()), 0),
        },
        "comparativa": {
            "anios_seleccion": [a1.ANIOS_TEST[0], a1.ANIO_FINAL_TEST - 1],
            "anio_test": a1.ANIO_FINAL_TEST,
            "ganador": info["modelo"],
            "mape_por_modelo": info["mape_seleccion_por_modelo"],
            "nombres": a1.NOMBRES,
            "mape_test_sin_reconciliar": info["mape_test"],
            "reconciliacion": None if rec is None else rec["nombre"],
        },
        "resumen": {
            "ultimo_anio": ultimo_anio,
            "demanda_ultimo_anio_gwh": round(float(anual.loc[ultimo_anio]) / 1000, 1),
            "demanda_final_gwh": round(float(anual_pred.iloc[-1]) / 1000, 1),
            "anio_final": int(anual_pred.index[-1]),
            "crecimiento_anual_pct": round(float(crec) * 100, 2),
            "aic": None,
        },
    }


def escenarios_precio() -> dict[str, Any] | None:
    """Escenarios de precio a 20 años de A3 (None si no se ha entrenado)."""
    from proyecto_3_cpd.modelos import a3_precio as a3

    carpeta = a3.carpeta()
    if not (carpeta / "metricas.json").exists():
        return None
    metricas = json.loads((carpeta / "metricas.json").read_text(encoding="utf-8"))
    esc = pd.read_parquet(carpeta / "predicciones.parquet")
    bt = pd.read_parquet(carpeta / "backtest.parquet")
    bt = bt[bt["horizonte_anios"] == 1]
    return {
        "modelo": metricas["modelo"],
        "metodo": metricas["metodo"],
        "historico": metricas["historico_anual_eur_mwh"],
        "escenarios": {
            "anio": esc["anio"].astype(int).tolist(),
            "bajo": esc["bajo_p10"].round(2).tolist(),
            "medio": esc["medio_p50"].round(2).tolist(),
            "alto": esc["alto_p90"].round(2).tolist(),
            "media": esc["media"].round(2).tolist(),
        },
        "periodo_completo": metricas["periodo_completo"],
        "backtest": {
            "resumen": metricas["backtest"],
            "cortes": [
                {
                    "anio": int(_num(r.anio)),
                    "real": round(_num(r.real), 1),
                    "p10": round(_num(r.p10), 1),
                    "p50": round(_num(r.p50), 1),
                    "p90": round(_num(r.p90), 1),
                    "ingenuo": round(_num(r.ingenuo_ultimo_anio), 1),
                    "dentro": bool(r.dentro_p10_p90),
                }
                for r in bt.itertuples()
            ],
        },
    }


@lru_cache(maxsize=32)
def prevision_demanda(ccaa: str = ESPANA, anios: int = 10) -> dict[str, Any]:
    """Previsión mensual de la demanda con intervalo del 95 %.

    Usa los resultados de A1 si están entrenados; si no, ajusta un ETS al vuelo.
    """
    a1 = _demanda_a1(ccaa)
    if a1 is not None:
        return a1
    s = serie_demanda(ccaa)
    test = 24
    # Backtest: entrenar sin los dos últimos años y predecirlos
    ajuste_bt = _ets(s.iloc[:-test])
    pred_bt = np.asarray(ajuste_bt.forecast(test))
    real = s.iloc[-test:].to_numpy()
    ingenuo = s.iloc[-test - 12 : -12].to_numpy()

    ajuste = _ets(s)
    h = anios * 12
    pred = ajuste.get_prediction(start=len(s), end=len(s) + h - 1).summary_frame(
        alpha=0.05
    )
    anual = s.groupby(pd.DatetimeIndex(s.index).year).sum()
    anual_pred = pred["mean"].groupby(pred.index.year).sum()
    ultimo_anio = int(anual.index[-1])
    crec = (anual_pred.iloc[-1] / anual.loc[ultimo_anio]) ** (1 / anios) - 1
    return {
        "ccaa": ccaa,
        "modelo": "ETS(A,Ad,A) · Holt-Winters amortiguado, estacionalidad 12 meses",
        "historico": {"fecha": _fechas(s.index), "valor": s.round(0).tolist()},
        "prevision": {
            "fecha": _fechas(pred.index),
            "valor": pred["mean"].round(0).tolist(),
            "inferior": pred["pi_lower"].round(0).tolist(),
            "superior": pred["pi_upper"].round(0).tolist(),
        },
        "backtest": {
            "meses": test,
            "fecha": _fechas(s.index[-test:]),
            "real": real.round(0).tolist(),
            "prediccion": pred_bt.round(0).tolist(),
            "mape_modelo": round(_mape(real, pred_bt), 2),
            "mape_ingenuo": round(_mape(real, ingenuo), 2),
            "mae_modelo": round(_mae(real, pred_bt), 0),
            "mae_ingenuo": round(_mae(real, ingenuo), 0),
        },
        "resumen": {
            "ultimo_anio": ultimo_anio,
            "demanda_ultimo_anio_gwh": round(float(anual.loc[ultimo_anio]) / 1000, 1),
            "demanda_final_gwh": round(float(anual_pred.iloc[-1]) / 1000, 1),
            "anio_final": int(anual_pred.index[-1]),
            "crecimiento_anual_pct": round(float(crec) * 100, 2),
            "aic": round(float(ajuste.aic), 1),
        },
    }


@lru_cache(maxsize=1)
def prevision_precio(meses: int = 36) -> dict[str, Any]:
    """Previsión del precio mayorista mensual (€/MWh) con intervalo del 95 %.

    Backtest de origen móvil: se predice cada uno de los 3 últimos años
    entrenando solo con los anteriores.
    """
    s = serie_precio()
    pliegues = []
    for corte in (24, 12, 0):
        fin = len(s) - corte
        entreno, real = s.iloc[: fin - 12], s.iloc[fin - 12 : fin].to_numpy()
        pred = np.exp(np.asarray(_sarima(entreno).forecast(12)))
        ingenuo = s.iloc[fin - 24 : fin - 12].to_numpy()
        pliegues.append(
            {
                "anio": int(s.index[fin - 1].year),
                "fecha": _fechas(s.index[fin - 12 : fin]),
                "real": real.round(2).tolist(),
                "prediccion": pred.round(2).tolist(),
                "mae_modelo": round(_mae(real, pred), 2),
                "mae_ingenuo": round(_mae(real, ingenuo), 2),
            }
        )

    ajuste = _sarima(s)
    p = ajuste.get_forecast(meses)
    media = np.exp(p.predicted_mean)
    ic = np.exp(p.conf_int(alpha=0.05))
    return {
        "modelo": "SARIMA(1,0,0)(1,0,0)12 con constante sobre log(precio)",
        "historico": {"fecha": _fechas(s.index), "valor": s.round(2).tolist()},
        "prevision": {
            "fecha": _fechas(media.index),
            "valor": media.round(2).tolist(),
            "inferior": ic.iloc[:, 0].round(2).tolist(),
            "superior": ic.iloc[:, 1].round(2).tolist(),
        },
        "backtest": {
            "pliegues": pliegues,
            "mae_modelo": round(float(np.mean([f["mae_modelo"] for f in pliegues])), 2),
            "mae_ingenuo": round(
                float(np.mean([f["mae_ingenuo"] for f in pliegues])), 2
            ),
        },
        "resumen": {
            "precio_medio_ultimo_anio": round(float(s.iloc[-12:].mean()), 2),
            "precio_medio_proximo_anio": round(float(media.iloc[:12].mean()), 2),
            "aic": round(float(ajuste.aic), 1),
        },
    }
