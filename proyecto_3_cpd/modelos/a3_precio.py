"""A3 · Precio de la electricidad a largo plazo, por escenarios (hasta 2045).

Ningún modelo acierta el precio de la luz a 20 años, así que no se da una cifra
sino tres escenarios: bajo (percentil 10), medio (mediana) y alto (percentil 90)
del precio medio de cada año.

Método:

1. SARIMA(1,0,0)(1,0,0)12 con constante sobre el logaritmo del precio spot
   mensual (OMIE vía REE, 2015-2025). Sin diferenciar: el precio tiende a volver
   a su media, y un modelo con tendencia extrapolaría la crisis del gas de 2022.
2. 10.000 trayectorias simuladas a partir del modelo, con *bootstrap* por bloques
   de 12 meses de sus propios errores. Los bloques conservan rachas reales (como
   la subida de 2021-2022), así que los escenarios incluyen crisis plausibles.
3. Percentiles 10, 50 y 90 del precio medio anual de las trayectorias.

Validación: backtest con origen móvil, entrenando hasta diciembre de 2018, 2019...
2024 y prediciendo el precio medio del año siguiente y del de después. Se compara
la mediana con dos referencias ingenuas (repetir el último año y la media de los
tres últimos) y se mide la cobertura del intervalo P10-P90: debería contener el
valor real en torno al 80 % de las veces.
"""

from __future__ import annotations

import json
import warnings
from datetime import date
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd

from proyecto_3_cpd.core import datos

ID = "A3"
ANIO_FINAL = 2045
N_TRAYECTORIAS = 10_000
N_TRAYECTORIAS_BACKTEST = 2_000
BLOQUE = 12
CORTES = tuple(range(2018, 2025))  # se entrena hasta diciembre de cada año
HORIZONTES = (1, 2)  # años vista
SEMILLA = 42
MODELO = "SARIMA(1,0,0)(1,0,0)12 con constante sobre log(precio)"


def carpeta() -> Path:
    return datos.GOLD_DIR / "modelos" / ID


def _num(x: object) -> float:
    """Escalar de pandas/numpy a float (para que mypy no se pierda con los tipos)."""
    return float(cast(Any, x))


def _anual_hist(s: pd.Series) -> pd.Series:
    """Precio medio de cada año del histórico."""
    return s.groupby(pd.DatetimeIndex(s.index).year).mean()


def serie() -> pd.Series:
    """Precio spot medio mensual (€/MWh)."""
    d = datos.tabla_plata("03_energia/precio_spot_mensual")
    s = d.set_index(pd.to_datetime(d["fecha"]))["precio_medio_eur_mwh"].sort_index()
    return s.asfreq("MS")


def _ajustar(s: pd.Series) -> Any:
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return SARIMAX(
            np.log(s), order=(1, 0, 0), seasonal_order=(1, 0, 0, 12), trend="c"
        ).fit(disp=False)


def simular(
    s: pd.Series, meses: int, n: int, rng: np.random.Generator
) -> tuple[np.ndarray, dict[str, float]]:
    """Trayectorias mensuales de precio (n × meses) desde el final de ``s``.

    log p_t = c + φ·log p_{t-1} + Φ·log p_{t-12} − φΦ·log p_{t-13} + e_t, con los
    errores ``e`` tomados en bloques de 12 meses consecutivos de los residuos.
    """
    ajuste = _ajustar(s)
    par = dict(zip(ajuste.model.param_names, np.asarray(ajuste.params), strict=True))
    c, phi, phi_s = par["intercept"], par["ar.L1"], par["ar.S.L12"]
    resid = np.asarray(ajuste.resid)[13:]
    resid = resid - resid.mean()

    # Bloques de errores: cada trayectoria encadena bloques que empiezan al azar
    n_bloques = -(-meses // BLOQUE)
    inicios = rng.integers(0, len(resid) - BLOQUE + 1, size=(n, n_bloques))
    idx = (inicios[:, :, None] + np.arange(BLOQUE)).reshape(n, -1)[:, :meses]
    e = resid[idx]

    hist = np.log(s.to_numpy())
    y = np.empty((n, 13 + meses))
    y[:, :13] = hist[-13:]
    for t in range(13, 13 + meses):
        y[:, t] = (
            c
            + phi * y[:, t - 1]
            + phi_s * y[:, t - 12]
            - phi * phi_s * y[:, t - 13]
            + e[:, t - 13]
        )
    media_larga = float(np.exp(c / ((1 - phi) * (1 - phi_s))))
    info = {
        "c": float(c),
        "phi": float(phi),
        "phi_estacional": float(phi_s),
        "sigma_residuos": float(resid.std()),
        "mediana_largo_plazo_eur_mwh": media_larga,
        "aic": float(ajuste.aic),
    }
    return np.exp(y[:, 13:]), info


def _anual(tray: np.ndarray, inicio: pd.Timestamp) -> pd.DataFrame:
    """Precio medio anual de cada trayectoria (columnas = años)."""
    fechas = pd.date_range(inicio, periods=tray.shape[1], freq="MS")
    df = pd.DataFrame(tray.T, index=fechas)
    return df.groupby(pd.DatetimeIndex(df.index).year).mean().T


def backtest() -> pd.DataFrame:
    s = serie()
    anual = _anual_hist(s)
    rng = np.random.default_rng(SEMILLA)
    filas = []
    for corte in CORTES:
        entreno = s[pd.DatetimeIndex(s.index).year <= corte]
        tray, _ = simular(entreno, 12 * max(HORIZONTES), N_TRAYECTORIAS_BACKTEST, rng)
        a = _anual(tray, pd.Timestamp(f"{corte + 1}-01-01"))
        for h in HORIZONTES:
            anio = corte + h
            if anio not in anual.index:
                continue
            q = a[anio].quantile([0.1, 0.5, 0.9])
            filas.append(
                {
                    "corte": corte,
                    "horizonte_anios": h,
                    "anio": anio,
                    "real": float(anual[anio]),
                    "p10": float(q[0.1]),
                    "p50": float(q[0.5]),
                    "p90": float(q[0.9]),
                    "ingenuo_ultimo_anio": float(anual[corte]),
                    "ingenuo_media_3a": float(anual.loc[corte - 2 : corte].mean()),
                }
            )
    bt = pd.DataFrame(filas)
    bt["dentro_p10_p90"] = (bt["real"] >= bt["p10"]) & (bt["real"] <= bt["p90"])
    return bt


def _resumen_bt(bt: pd.DataFrame) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for h in sorted(int(v) for v in bt["horizonte_anios"].unique()):
        g = bt[bt["horizonte_anios"] == h]
        err = {
            "sarima_mediana": (g["p50"] - g["real"]).abs().mean(),
            "ingenuo_ultimo_anio": (g["ingenuo_ultimo_anio"] - g["real"]).abs().mean(),
            "ingenuo_media_3a": (g["ingenuo_media_3a"] - g["real"]).abs().mean(),
        }
        out[f"{h}_año" if h == 1 else f"{h}_años"] = {
            "n_cortes": int(len(g)),
            "mae_eur_mwh": {k: round(float(v), 2) for k, v in err.items()},
            "cobertura_p10_p90_pct": round(float(g["dentro_p10_p90"].mean() * 100), 1),
        }
    return out


def entrenar(verbose: bool = True) -> dict[str, Any]:
    bt = backtest()
    s = serie()
    meses = (ANIO_FINAL - s.index[-1].year) * 12
    tray, info = simular(s, meses, N_TRAYECTORIAS, np.random.default_rng(SEMILLA))
    a = _anual(tray, s.index[-1] + pd.offsets.MonthBegin(1))
    esc = pd.DataFrame(
        {
            "anio": a.columns.astype(int),
            "bajo_p10": a.quantile(0.1).to_numpy(),
            "medio_p50": a.quantile(0.5).to_numpy(),
            "alto_p90": a.quantile(0.9).to_numpy(),
            "media": a.mean().to_numpy(),
            "prob_mas_100": (a > 100).mean().to_numpy(),
        }
    )
    # Nombres del contrato de entregas (docs/modelos_contrato.md)
    esc["precio_luz_eur_mwh_p10"] = esc["bajo_p10"]
    esc["precio_luz_eur_mwh_p50"] = esc["medio_p50"]
    esc["precio_luz_eur_mwh_p90"] = esc["alto_p90"]
    # Media de todo el periodo de cada trayectoria (lo que importa para un VAN)
    periodo = a.mean(axis=1)
    resumen = _resumen_bt(bt)
    un_anio = resumen["1_año"]

    historico = _anual_hist(s)
    metricas = {
        "id": ID,
        "nombre": "Precio de la electricidad a largo plazo, por escenarios",
        "objetivo": f"precio spot medio anual (€/MWh), {a.columns[0]}-{ANIO_FINAL}",
        "modelo": {
            "nombre": MODELO,
            "test": {"mae": un_anio["mae_eur_mwh"]["sarima_mediana"]},
        },
        "linea_base": {
            "nombre": "repetir el último año / media de los 3 últimos",
            "test": {
                "ultimo_anio": {"mae": un_anio["mae_eur_mwh"]["ingenuo_ultimo_anio"]},
                "media_3_anios": {"mae": un_anio["mae_eur_mwh"]["ingenuo_media_3a"]},
            },
        },
        "filtro_web": ["gasto mensual", "riesgo"],
        "tipo_validacion": (
            f"Origen móvil {CORTES[0]}-{CORTES[-1]}, precio medio del año siguiente"
        ),
        "n": {"cortes": int(un_anio["n_cortes"]), "meses_historico": int(len(s))},
        "metodo": (
            f"{N_TRAYECTORIAS:,} trayectorias simuladas con bootstrap por bloques de "
            f"{BLOQUE} meses de los residuos; escenarios = percentiles 10/50/90 del "
            "precio medio anual."
        ).replace(",", "."),
        "validacion": (
            f"Backtest con origen móvil ({CORTES[0]}-{CORTES[-1]}): se entrena hasta "
            "diciembre y se predice el precio medio del año siguiente y del de "
            "después. Referencias: repetir el último año y media de los tres últimos."
        ),
        "backtest": resumen,
        "parametros": {k: round(v, 4) for k, v in info.items()},
        "historico_anual_eur_mwh": {
            int(_num(k)): round(_num(v), 2) for k, v in historico.items()
        },
        "periodo_completo": {
            "anios": f"{a.columns[0]}-{ANIO_FINAL}",
            "bajo_p10": round(float(periodo.quantile(0.1)), 2),
            "medio_p50": round(float(periodo.quantile(0.5)), 2),
            "alto_p90": round(float(periodo.quantile(0.9)), 2),
        },
        "datos": (
            "Precio spot horario de REE (serie 600, «Precio mercado spot»), "
            "agregado a meses."
        ),
        "limitaciones": [
            "Solo usa la historia del precio: no incluye futuros (OMIP), precio del "
            "gas ni del CO2, ni la entrada de renovables.",
            "Supone que el futuro se parece a 2015-2025, que incluye la crisis "
            "del gas.",
            "Es el precio mayorista; lo que paga un CPD añade peajes, cargos e "
            "impuestos (modelo A4).",
        ],
        "notas": [
            "El precio mayorista es nacional: igual en todos los municipios.",
            "por_municipio.parquet lleva los percentiles de la media 2026-2045 de "
            "cada trayectoria (el valor que entra en un VAN a 20 años).",
            "El A3 anterior de Javier se conserva en "
            "data/gold/modelos/_comparar/A3_javier (entrenado con la serie de "
            "precios antigua, que mezclaba el PVPC).",
        ],
        "semilla": SEMILLA,
        "fecha_entrenamiento": date.today().isoformat(),
    }
    destino = carpeta()
    destino.mkdir(parents=True, exist_ok=True)
    esc.to_parquet(destino / "predicciones.parquet", index=False)
    bt.to_parquet(destino / "backtest.parquet", index=False)
    municipios = datos.GOLD_DIR / "municipios.parquet"
    codigos = pd.read_parquet(municipios, columns=["mun_code"])["mun_code"]
    pd.DataFrame(
        {
            "mun_code": codigos.astype(str),
            "precio_luz_eur_mwh_p10": round(float(periodo.quantile(0.1)), 2),
            "precio_luz_eur_mwh_p50": round(float(periodo.quantile(0.5)), 2),
            "precio_luz_eur_mwh_p90": round(float(periodo.quantile(0.9)), 2),
        }
    ).to_parquet(destino / "por_municipio.parquet", index=False)
    (destino / "metricas.json").write_text(
        json.dumps(metricas, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if verbose:
        print(esc.iloc[[0, 4, 9, -1]].round(1).to_string(index=False))
    return metricas
