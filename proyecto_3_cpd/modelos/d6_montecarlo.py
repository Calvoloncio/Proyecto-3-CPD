"""D6 · Simulación de Montecarlo del VAN.

Combina incertidumbre de precio, PUE, alquiler, ocupación y CAPEX.
No sustituye el modelo de costes base: estima su distribución por municipio.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import numpy as _np
import pandas as pd

from proyecto_3_cpd.core import costes, datos
from proyecto_3_cpd.core.tipos_cpd import PERFILES, PerfilCPD
from proyecto_3_cpd.modelos.entrega import guardar_entrega

ID = "D6"
N_SIMULACIONES = 10_000
SEMILLA = 42
M2_POR_PERSONA_ALQUILER = 25.0


def carpeta() -> Path:
    return datos.GOLD_DIR / "modelos" / ID


def _triangular(
    rng: _np.random.Generator, p10: float, p50: float, p90: float
) -> _np.ndarray:
    """Muestra con P10/P50/P90 como límites y moda aproximada de P50."""
    left = max(p10, 1e-9)
    peak = max(p50, left)
    right = max(p90, peak)
    return rng.triangular(left, peak, right, N_SIMULACIONES)


def simular_van(
    perfil: PerfilCPD,
    muni: pd.Series,
    precio_p10: float,
    precio_p50: float,
    precio_p90: float,
    alquiler_eur_m2: float,
    alquiler_error_log_sd: float,
    rng: _np.random.Generator,
) -> tuple[_np.ndarray, _np.ndarray]:
    """Devuelve 10.000 VAN simulados para un municipio."""
    dias_libres = float(muni["dias_media_bajo_18c_normal"])
    dias_calor = float(muni["dias_max_35c_normal"])
    pue_base = float(
        costes.pue(
            dias_libres,
            dias_calor,
            perfil.refrigeracion,
            perfil.tier,
        )
    )

    precio_mwh = _triangular(rng, precio_p10, precio_p50, precio_p90)
    factor_industrial = rng.normal(1.0, 0.07, N_SIMULACIONES).clip(0.80, 1.20)
    precio_kwh = precio_mwh * factor_industrial / 1000.0

    pue_muestra: _np.ndarray = (
        pue_base * rng.lognormal(mean=0.0, sigma=0.05, size=N_SIMULACIONES)
    ).clip(1.01, 2.0)
    ocupacion = rng.normal(perfil.ocupacion, 0.08, N_SIMULACIONES).clip(0.50, 1.00)
    capex_base = (
        perfil.potencia_ti_mw * perfil.capex_meur_por_mw * 1e6
        + perfil.superficie_parcela_m2 * float(muni["precio_suelo_eur_m2"])
    )
    capex_muestra = capex_base * rng.lognormal(
        mean=0.0, sigma=0.12, size=N_SIMULACIONES
    )

    alquiler = max(alquiler_eur_m2, 0.0)
    if alquiler_error_log_sd > 0:
        alquiler_muestra = rng.lognormal(
            mean=_np.log(alquiler), sigma=alquiler_error_log_sd, size=N_SIMULACIONES
        )
    else:
        alquiler_muestra = _np.full(N_SIMULACIONES, alquiler)

    energia_mwh = perfil.potencia_ti_mw * costes.HORAS_ANIO * ocupacion * pue_muestra
    coste_electricidad = energia_mwh * 1000.0 * precio_kwh

    energia_ti_kwh = perfil.potencia_ti_mw * costes.HORAS_ANIO * ocupacion * 1000.0
    agua_m3 = energia_ti_kwh * costes.WUE_L_KWH[perfil.refrigeracion] / 1000.0
    coste_agua_unitario = float(muni["coste_agua_eur_m3"])
    if not _np.isfinite(coste_agua_unitario):
        coste_agua_unitario = float(datos.municipios()["coste_agua_eur_m3"].median())
    coste_agua = agua_m3 * coste_agua_unitario

    personal = float(perfil.personal)
    coste_personal = _np.full(N_SIMULACIONES, personal * costes.SALARIO_MEDIO_EUR)
    mantenimiento = (
        perfil.potencia_ti_mw * perfil.capex_meur_por_mw * 1e6
    ) * costes.MANTENIMIENTO_PCT_CAPEX
    coste_vivienda = alquiler_muestra * personal * M2_POR_PERSONA_ALQUILER * 12.0

    opex = (
        coste_electricidad
        + coste_agua
        + coste_personal
        + mantenimiento
        + coste_vivienda
    ) * (1.0 + costes.OTROS_OPEX_PCT)

    ingresos = (
        perfil.potencia_ti_mw * 1000.0 * perfil.ingreso_eur_kw_mes * 12.0 * ocupacion
        + coste_electricidad * perfil.repercusion_energia
    )
    flujo = ingresos - opex
    r = costes.TASA_DESCUENTO
    n = perfil.vida_util_anios
    van = -capex_muestra + flujo * (1 - (1 + r) ** -n) / r
    retorno = _np.where(flujo > 0, capex_muestra / flujo, _np.inf)
    return van, retorno


def entrenar(verbose: bool = True) -> dict[str, Any]:
    """Ejecuta 10.000 simulaciones para cada municipio con perfil hyperscale."""
    perfil = PERFILES["hyperscale"]
    rng = _np.random.default_rng(SEMILLA)
    muni = datos.municipios().reset_index(drop=True)
    codigos = muni["mun_code"].astype(str)

    a3_ruta = datos.GOLD_DIR / "modelos" / "A3" / "por_municipio.parquet"
    c1_ruta = datos.GOLD_DIR / "modelos" / "C1" / "predicciones.parquet"

    if a3_ruta.exists():
        a3 = pd.read_parquet(a3_ruta).set_index("mun_code")
    else:
        a3 = pd.DataFrame(
            {
                "precio_luz_eur_mwh_p10": 57.49,
                "precio_luz_eur_mwh_p50": 71.83,
                "precio_luz_eur_mwh_p90": 91.18,
            },
            index=codigos,
        )

    if c1_ruta.exists():
        c1 = pd.read_parquet(c1_ruta).set_index("mun_code")
    else:
        c1 = pd.DataFrame(
            {
                "alquiler_eur_m2": muni["alquiler_mensual_eur"].to_numpy(),
                "alquiler_error_log_sd": 0.20,
            },
            index=codigos,
        )

    filas: list[dict[str, float | str | bool]] = []
    for _, row in muni.iterrows():
        code = str(row["mun_code"])
        if code in a3.index:
            p10 = float(
                a3.loc[[code], "precio_luz_eur_mwh_p10"].to_numpy(dtype=float)[0]
            )
            p50 = float(
                a3.loc[[code], "precio_luz_eur_mwh_p50"].to_numpy(dtype=float)[0]
            )
            p90 = float(
                a3.loc[[code], "precio_luz_eur_mwh_p90"].to_numpy(dtype=float)[0]
            )
        else:
            p10, p50, p90 = 57.49, 71.83, 91.18

        if code in c1.index:
            alquiler = float(c1.loc[[code], "alquiler_eur_m2"].to_numpy(dtype=float)[0])
            sd = (
                float(c1.loc[[code], "alquiler_error_log_sd"].to_numpy(dtype=float)[0])
                if "alquiler_error_log_sd" in c1.columns
                else 0.20
            )
        else:
            alquiler = float(row["alquiler_mensual_eur"])
            sd = 0.20

        van, retorno_muestra = simular_van(
            perfil,
            row,
            p10,
            p50,
            p90,
            alquiler,
            sd,
            rng,
        )
        p10_v, p50_v, p90_v = _np.quantile(van, [0.10, 0.50, 0.90])
        positivos = van > 0
        retornos_validos = retorno_muestra[_np.isfinite(retorno_muestra)]
        retorno = (
            float(_np.median(retornos_validos))
            if len(retornos_validos)
            else float("inf")
        )
        filas.append(
            {
                "mun_code": code,
                "van_p10": round(float(p10_v), 0),
                "van_p50": round(float(p50_v), 0),
                "van_p90": round(float(p90_v), 0),
                "prob_van_positivo": round(float(positivos.mean()), 4),
                "anios_retorno": round(float(retorno), 1),
            }
        )

    por_municipio = pd.DataFrame(filas)
    metricas: dict[str, Any] = {
        "id": ID,
        "nombre": "Montecarlo del VAN",
        "objetivo": "Distribución del VAN y probabilidad de VAN positivo por municipio",
        "modelo": {
            "nombre": "Montecarlo de costes del perfil hyperscale",
            "n_simulaciones": N_SIMULACIONES,
        },
        "linea_base": {
            "nombre": "VAN determinista existente (mismos costes sin muestreo)",
            "test": "No aplica: simulación de riesgo",
        },
        "tipo_validacion": (
            "Backtest no aplicable; análisis de sensibilidad por percentiles"
        ),
        "variables": [
            "precio de la luz A3",
            "factor industrial A4 aproximado",
            "PUE del perfil y clima",
            "alquiler C1",
            "ocupación",
            "CAPEX",
        ],
        "hipotesis": {
            "perfil": "hyperscale",
            "desviacion_precio_industrial": 0.07,
            "desviacion_pue": 0.05,
            "desviacion_ocupacion": 0.08,
            "desviacion_log_capex": 0.12,
            "metros_cuadrados_por_persona_alquiler": M2_POR_PERSONA_ALQUILER,
        },
        "limites": [
            "A4 aún no aporta factor entrenado: se usa ±7 % alrededor de 1.",
            "B3 aún no aporta PUE futuro: se muestrea alrededor del PUE "
            "climático base.",
            "C1 se usa si existe; si no, se usa el alquiler municipal disponible.",
        ],
        "semilla": SEMILLA,
        "fecha_entrenamiento": date.today().isoformat(),
    }

    predicciones = por_municipio.copy()
    guardar_entrega(
        ID,
        predicciones,
        metricas,
        por_municipio=por_municipio,
    )
    if verbose:
        print(por_municipio.head().to_string(index=False))
        print(
            f"\nProbabilidad VAN positivo media: "
            f"{por_municipio['prob_van_positivo'].mean():.1%}"
        )
    return metricas
