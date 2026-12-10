"""B3 · PUE futuro: eficiencia energética de un CPD en cada municipio, hoy y mañana.

Por qué importa: la electricidad es el mayor gasto de un CPD y el PUE la multiplica
(consumo total = consumo de TI × PUE). Un sitio frío y seco refrigera casi todo el año
con aire exterior (free cooling); uno caluroso o húmedo necesita enfriadoras. Y el clima
se calienta.

Dos partes:

1. Proyección del clima (serie temporal por celda de 0,5°, NASA POWER 1990-2025).
   Se comparan tres modelos de la temperatura media anual:
   - ``ingenuo``: la media de los años de entrenamiento (línea base).
   - ``tendencia``: recta de mínimos cuadrados con todos los años de entrenamiento.
   - ``tendencia_15``: la misma recta con los últimos 15 años (recoge la aceleración).
   Reparto 60/20/20 por años (``entrega.split_temporal_60_20_20``): se entrena con
   1990-2010, se elige el modelo con 2011-2017 y se mide una sola vez en 2018-2025
   (reentrenado con 1990-2017). El modelo elegido, ajustado con 1990-2025, desplaza los
   días reales de 2016-2025 (método delta) al año que se quiera.

2. PUE hora a hora (modelo físico; no hay PUE medidos de CPD españoles para entrenar).
   Las 24 h de cada día se reconstruyen con una senoide entre mínima y máxima y punto de
   rocío constante. Supuestos (CPD moderno):
   - Pérdidas fijas 0,07 (SAI, distribución, iluminación) y ventiladores 0,04.
   - Aire: free cooling hasta 18 °C, mixto hasta 27 °C, enfriadora por encima. Sin free
     cooling si el punto de rocío supera 15 °C (límite de humedad de ASHRAE).
   - Evaporativa/adiabática: igual con el bulbo húmedo (Stull) y tramo 18-24 °C; gasta
     unos 2 L/kWh de agua en las horas con más de 18 °C.
   - Enfriadora: COP = 7,5 − 0,15·T, entre 2 y 6.

Contrato: ``pue_estimado`` es el PUE con refrigeración por aire para el clima medio
de la vida útil (2026-2040, centro 2033); ``dias_free_cooling`` son las horas de free
cooling de ese clima / 24. Columnas extra: actual, 2050, escenario alto, evaporativa
y agua.

    python -m proyecto_3_cpd.modelos.b3_pue

Escribe data/gold/modelos/B3/ con ``entrega.guardar_entrega()`` y ``backtest.parquet``.
"""

from __future__ import annotations

import time
from typing import Any

import numpy as np
import pandas as pd

from proyecto_3_cpd.core import datos
from proyecto_3_cpd.modelos import entrega

ID = "B3"
GRADIENTE = -6.5 / 1000  # °C por metro de altitud
AÑO_REF = 2020.5  # centro del clima de referencia 2016-2025
PERIODO_REF = (2016, 2025)
HORIZONTE = 2033  # centro de la vida útil 2026-2040
HORAS_AÑO = 8760
OFFSETS = np.arange(-9.0, 7.01, 0.5)  # desplazamientos de temperatura precalculados
MODELOS = ("ingenuo", "tendencia", "tendencia_15")
NOMBRES = {
    "ingenuo": "Media de los años de entrenamiento",
    "tendencia": "Tendencia lineal (MCO) con todos los años",
    "tendencia_15": "Tendencia lineal con los últimos 15 años",
}

# Supuestos del modelo de PUE
PERDIDAS_FIJAS = 0.07
VENTILADORES = 0.04
T_FREE, T_MECANICO = 18.0, 27.0
T_FREE_EVAP, T_MEC_EVAP = 18.0, 24.0
ROCIO_MAX = 15.0
WUE_EVAP_L_KWH = 2.0


# --- Física ------------------------------------------------------------------


def cop(t: np.ndarray) -> np.ndarray:
    """Rendimiento de la enfriadora: baja cuando hace calor fuera."""
    return np.clip(7.5 - 0.15 * t, 2.0, 6.0)


def rocio(t: np.ndarray, hr: np.ndarray) -> np.ndarray:
    """Punto de rocío (°C) con la fórmula de Magnus."""
    a, b = 17.62, 243.12
    g = np.log(np.clip(hr, 1, 100) / 100) + a * t / (b + t)
    return np.asarray(b * g / (a - g))


def humedad_relativa(t: np.ndarray, td: np.ndarray) -> np.ndarray:
    """Humedad relativa (%) a partir de la temperatura y el punto de rocío."""
    a, b = 17.62, 243.12
    return np.asarray(100 * np.exp(a * td / (b + td) - a * t / (b + t)))


def bulbo_humedo(t: np.ndarray, hr: np.ndarray) -> np.ndarray:
    """Temperatura de bulbo húmedo (°C), aproximación de Stull (2011)."""
    hr = np.clip(hr, 5, 99)
    return np.asarray(
        t * np.arctan(0.151977 * np.sqrt(hr + 8.313659))
        + np.arctan(t + hr)
        - np.arctan(hr - 1.676331)
        + 0.00391838 * hr**1.5 * np.arctan(0.023101 * hr)
        - 4.686035
    )


def horas(diario: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Días (media, máx., mín., HR) -> matrices (días × 24) de T y punto de rocío."""
    onda = np.cos(2 * np.pi * (np.arange(24) - 15) / 24)  # máximo a las 15 h
    tmed = diario["temp_media_c"].to_numpy(float)
    amp = (diario["temp_max_c"] - diario["temp_min_c"]).to_numpy(float)[:, None] / 2
    t = tmed[:, None] + amp * onda[None, :]
    td = rocio(tmed, diario["humedad_relativa_pct"].to_numpy(float))[:, None]
    return t, np.minimum(td, t)


def pue_horario(
    t: np.ndarray, td: np.ndarray, sistema: str
) -> tuple[np.ndarray, np.ndarray]:
    """PUE de cada hora y si esa hora basta el free cooling, para 'aire' o 'evap'."""
    if sistema == "aire":
        x, f0, f1 = t, T_FREE, T_MECANICO
        bloqueo = td > ROCIO_MAX  # demasiado húmedo para meter aire de fuera
    elif sistema == "evap":
        x, f0, f1 = bulbo_humedo(t, humedad_relativa(t, td)), T_FREE_EVAP, T_MEC_EVAP
        bloqueo = np.zeros_like(t, dtype=bool)
    else:
        raise ValueError(f"sistema desconocido: {sistema}")
    mecanico = np.where(bloqueo, 1.0, np.clip((x - f0) / (f1 - f0), 0, 1))
    pue = 1 + PERDIDAS_FIJAS + VENTILADORES + mecanico / cop(t)
    return pue, mecanico == 0


# --- Proyección del clima -----------------------------------------------------


def ajustar(anios: np.ndarray, temp: np.ndarray, modelo: str) -> tuple[float, float]:
    """(pendiente °C/año, intercepto) del modelo de temperatura media anual."""
    if modelo == "ingenuo":
        return 0.0, float(np.mean(temp))
    if modelo == "tendencia_15":
        ultimos = anios >= anios.max() - 14
        anios, temp = anios[ultimos], temp[ultimos]
    elif modelo != "tendencia":
        raise ValueError(f"modelo desconocido: {modelo}")
    pend, inter = np.polyfit(anios, temp, 1)
    return float(pend), float(inter)


def predecir(
    anual: pd.DataFrame, entreno: pd.DataFrame, prueba: pd.DataFrame, modelo: str
) -> pd.DataFrame:
    """Predicción por celda y año de `prueba` con el modelo ajustado en `entreno`."""
    filas = []
    for celda, g in entreno.groupby("celda"):
        pend, inter = ajustar(
            g["anio"].to_numpy(float), g["temp_media_c"].to_numpy(float), modelo
        )
        p = prueba[prueba["celda"] == celda]
        filas.append(
            pd.DataFrame(
                {
                    "celda": celda,
                    "anio": p["anio"].to_numpy(),
                    "real": p["temp_media_c"].to_numpy(),
                    "pred": pend * p["anio"].to_numpy(float) + inter,
                }
            )
        )
    return pd.concat(filas, ignore_index=True).assign(modelo=modelo)


def validar_clima(anual: pd.DataFrame) -> tuple[str, pd.DataFrame, dict[str, Any]]:
    """Reparto 60/20/20 por años: elige el modelo en val y lo mide una vez en test."""
    train, val, test = entrega.split_temporal_60_20_20(anual, col_fecha="anio")
    en_val = pd.concat([predecir(anual, train, val, m) for m in MODELOS])
    mae_val: dict[str, float] = {}
    for m in MODELOS:
        g = en_val[en_val["modelo"] == m]
        mae_val[m] = entrega.metricas_regresion(g["real"], g["pred"])["mae"]
    elegido: str = min(mae_val, key=lambda k: mae_val[k])
    train_val = pd.concat([train, val])
    candidatos: list[pd.DataFrame] = [
        predecir(anual, train_val, test, m) for m in dict.fromkeys([elegido, "ingenuo"])
    ]
    en_test = pd.concat(candidatos, ignore_index=True)
    test_elegido = en_test[en_test["modelo"] == elegido]
    test_ingenuo = en_test[en_test["modelo"] == "ingenuo"]
    backtest = pd.concat(
        [en_val.assign(tramo="val"), en_test.assign(tramo="test")], ignore_index=True
    )
    sesgo = round(float((test_elegido["pred"] - test_elegido["real"]).mean()), 4)
    # Mismo formato que el resto de entregas: la web lee modelo/linea_base .test
    metricas = {
        "tipo_validacion": "60/20/20 temporal por años (split_temporal_60_20_20)",
        "periodos": {
            "train": f"{train['anio'].min()}-{train['anio'].max()}",
            "val": f"{val['anio'].min()}-{val['anio'].max()}",
            "test": f"{test['anio'].min()}-{test['anio'].max()}",
        },
        "modelo": {
            "nombre": f"{NOMBRES[elegido]} del clima + PUE físico horario",
            "id_clima": elegido,
            "val": {"mae": mae_val[elegido]},
            "test": {
                **entrega.metricas_regresion(
                    test_elegido["real"], test_elegido["pred"]
                ),
                "sesgo": sesgo,
            },
        },
        "linea_base": {
            "nombre": NOMBRES["ingenuo"],
            "val": {"mae": mae_val["ingenuo"]},
            "test": entrega.metricas_regresion(
                test_ingenuo["real"], test_ingenuo["pred"]
            ),
        },
        "comparacion_validacion_mae": mae_val,
        "unidad_metricas": "°C (temperatura media anual por celda)",
    }
    return elegido, backtest, metricas


def tendencias(anual: pd.DataFrame, modelo: str) -> pd.DataFrame:
    """Pendiente final (todos los años) y su error típico por celda."""
    filas = []
    for celda, g in anual.groupby("celda"):
        x, y = g["anio"].to_numpy(float), g["temp_media_c"].to_numpy(float)
        if modelo == "tendencia_15":
            x, y = x[x >= x.max() - 14], y[x >= x.max() - 14]
        if modelo == "ingenuo":
            pend, se = 0.0, 0.0
        else:
            pend, inter = np.polyfit(x, y, 1)
            resid = y - (pend * x + inter)
            se = float(np.sqrt(resid.var(ddof=2) / ((x - x.mean()) ** 2).sum()))
        filas.append({"celda": celda, "pendiente": float(pend), "error_tipico": se})
    return pd.DataFrame(filas)


# --- PUE por celda y municipio ------------------------------------------------


def curvas_pue(clima: pd.DataFrame) -> pd.DataFrame:
    """PUE medio, horas de free cooling y WUE de cada celda para cada desplazamiento
    de temperatura de OFFSETS (vectorizado: todos los desplazamientos a la vez)."""
    anios = pd.to_datetime(clima["fecha"]).dt.year
    ref = clima[anios.between(*PERIODO_REF)]
    off = OFFSETS[:, None]
    partes = []
    for celda, g in ref.groupby("celda"):
        t0, td0 = horas(g)
        t = t0.ravel()[None, :] + off
        td = td0.ravel()[None, :] + off  # con HR ~ constante el rocío sube igual
        for sistema in ("aire", "evap"):
            pue, libre = pue_horario(t, td, sistema)
            parte: dict[str, Any] = {
                "celda": celda,
                "offset": OFFSETS,
                "sistema": sistema,
                "pue": pue.mean(axis=1),
                "horas_free_cooling": libre.mean(axis=1) * HORAS_AÑO,
            }
            if sistema == "evap":
                parte["wue_l_kwh"] = WUE_EVAP_L_KWH * (t > T_FREE).mean(axis=1)
            partes.append(pd.DataFrame(parte))
    return pd.concat(partes, ignore_index=True)


def interpolar(
    curvas: pd.DataFrame,
    celdas: pd.Series,
    desplazamiento: np.ndarray,
    sistema: str,
    columna: str,
) -> np.ndarray:
    """Valor de la curva de cada celda en el desplazamiento de cada municipio."""
    tabla = curvas[curvas["sistema"] == sistema].pivot(
        index="offset", columns="celda", values=columna
    )
    xs = tabla.index.to_numpy(float)
    out = np.full(len(celdas), np.nan)
    for i, (c, o) in enumerate(zip(celdas, desplazamiento, strict=True)):
        if c in tabla.columns and np.isfinite(o):
            out[i] = np.interp(o, xs, tabla[c].to_numpy(float))
    return out


def entrenar() -> tuple[pd.DataFrame, dict[str, Any], pd.DataFrame]:
    t0 = time.time()
    clima = datos.tabla_plata("05_clima/clima_diario_nasa_power").dropna(
        subset=["temp_media_c", "temp_max_c", "temp_min_c", "humedad_relativa_pct"]
    )
    celdas = datos.tabla_plata("05_clima/celdas_clima")
    m = datos.municipios().reset_index(drop=True)

    anual: pd.DataFrame = (
        clima.assign(anio=pd.to_datetime(clima["fecha"]).dt.year)
        .groupby(["celda", "anio"])["temp_media_c"]
        .mean()
        .reset_index()
    )
    elegido, backtest, metricas = validar_clima(anual)
    print(
        f"  clima elegido en validación: {elegido} · test {metricas['modelo']['test']}"
        f" · base {metricas['linea_base']['test']}"
    )
    tend = tendencias(anual, elegido)

    print("  curvas de PUE por celda (~2 min)")
    curvas = curvas_pue(clima)

    d = m[["mun_code", "celda_clima", "elevacion_m"]].merge(
        celdas[["celda", "elevacion_modelo_m"]],
        left_on="celda_clima",
        right_on="celda",
        how="left",
    )
    d = d.merge(tend, on="celda", how="left")
    alt = ((d["elevacion_m"] - d["elevacion_modelo_m"]) * GRADIENTE).fillna(0)
    alt_np = alt.to_numpy(float)
    pend = d["pendiente"].to_numpy(float)
    alto = pend + 1.96 * d["error_tipico"].to_numpy(float)
    delta = {
        "actual": np.zeros(len(d)),
        "estimado": pend * (HORIZONTE - AÑO_REF),
        "2050": pend * (2050 - AÑO_REF),
        "2050_alto": alto * (2050 - AÑO_REF),
    }

    def curva(nombre: str, sistema: str, col: str) -> np.ndarray:
        return interpolar(curvas, d["celda"], alt_np + delta[nombre], sistema, col)

    pred = pd.DataFrame({"mun_code": d["mun_code"].astype(str)})
    pred["pue_estimado"] = curva("estimado", "aire", "pue").round(3)
    pred["dias_free_cooling"] = (
        curva("estimado", "aire", "horas_free_cooling") / 24
    ).round(1)
    pred["pue_aire_actual"] = curva("actual", "aire", "pue").round(3)
    pred["pue_aire_2050"] = curva("2050", "aire", "pue").round(3)
    pred["pue_aire_2050_alto"] = curva("2050_alto", "aire", "pue").round(3)
    pred["pue_evap_estimado"] = curva("estimado", "evap", "pue").round(3)
    pred["wue_evap_l_kwh"] = curva("estimado", "evap", "wue_l_kwh").round(3)
    # 1 MW de TI × 8.760 h × WUE (L/kWh) = m³ al año
    pred["agua_evap_m3_mw_anio"] = (pred["wue_evap_l_kwh"] * HORAS_AÑO).round(0)
    pred["calentamiento_estimado_c"] = delta["estimado"].round(2)
    pred["calentamiento_2050_c"] = delta["2050"].round(2)
    pred["tendencia_c_decada"] = (10 * pend).round(3)

    metricas.update(
        {
            "nombre": "PUE futuro: proyección del clima + modelo físico horario",
            "filtro_web": ["gasto mensual"],
            "modelos_comparados": NOMBRES,
            "horizonte_pue_estimado": f"clima de {HORIZONTE} (vida útil 2026-2040)",
            "supuestos": {
                "perdidas_fijas": PERDIDAS_FIJAS,
                "ventiladores": VENTILADORES,
                "free_cooling_aire_c": [T_FREE, T_MECANICO],
                "free_cooling_evap_bulbo_humedo_c": [T_FREE_EVAP, T_MEC_EVAP],
                "punto_rocio_max_c": ROCIO_MAX,
                "cop": "7,5 − 0,15·T entre 2 y 6",
                "wue_evap_l_kwh": WUE_EVAP_L_KWH,
                "gradiente_altitud_c_m": GRADIENTE,
            },
            "resumen_municipios": {
                c: {
                    k: round(float(v), 3)
                    for k, v in pred[c].describe()[["min", "50%", "max"]].items()
                }
                for c in ("pue_estimado", "dias_free_cooling", "pue_aire_2050")
            },
            "notas": [
                "No hay PUE medidos para entrenar: el PUE sale de un modelo físico "
                "con supuestos estándar de un CPD moderno; lo que se valida con datos "
                "es la proyección del clima (métricas en °C).",
                "La tendencia subestima el calentamiento reciente (sesgo negativo en "
                "test): las cifras futuras son prudentes; ver pue_aire_2050_alto.",
                "Las horas se reconstruyen a partir de datos diarios.",
            ],
            "segundos": round(time.time() - t0, 1),
        }
    )
    return pred, metricas, backtest


def main() -> None:
    pred, metricas, backtest = entrenar()
    destino = entrega.guardar_entrega(ID, pred, metricas)
    backtest.to_parquet(destino / "backtest.parquet", compression="zstd", index=False)
    print(f"Entrega {ID} en {destino}")
    print(pred.describe().T[["min", "50%", "max"]].round(3).to_string())


if __name__ == "__main__":
    main()
