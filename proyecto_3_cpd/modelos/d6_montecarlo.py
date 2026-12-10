"""D6 · Simulación de Montecarlo del VAN.

Combina incertidumbre de precio, PUE, alquiler, ocupación y CAPEX.
No sustituye el modelo de costes base: estima su distribución por municipio.

Entradas de otros modelos del grupo (si faltan, se usa un valor por defecto):
- A3: precio mayorista (spot) P10/P50/P90 de 2026-2045.
- A4: factor precio industrial / spot de la banda de consumo de un CPD grande.
- B3: PUE con el clima de la vida útil (aire o evaporativa según la refrigeración).
- C1: alquiler por municipio y su error típico.

    python -m proyecto_3_cpd.modelos.d6_montecarlo
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import numpy as _np
import pandas as pd

from proyecto_3_cpd.core import costes, datos
from proyecto_3_cpd.core.tipos_cpd import PERFILES, PerfilCPD, Refrigeracion
from proyecto_3_cpd.modelos.entrega import guardar_entrega

ID = "D6"
N_SIMULACIONES = 10_000
SEMILLA = 42
M2_POR_PERSONA_ALQUILER = 25.0
Z90 = 1.2816  # cuantil 0,90 de la normal estándar
# Valores por defecto si falta una entrega
SPOT_DEFECTO = (57.49, 71.83, 91.18)  # €/MWh, A3 2026-2045
FACTOR_DEFECTO = (1.306, 1.258, 1.217)  # A4, banda >= 150 GWh/año
# Columna de B3 según la refrigeración (la inmersión no la cubre B3)
COLUMNA_PUE_B3 = {
    Refrigeracion.AIRE: "pue_estimado",
    Refrigeracion.EVAPORATIVA: "pue_evap_estimado",
    Refrigeracion.ADIABATICA: "pue_evap_estimado",
}


def carpeta() -> Path:
    return datos.GOLD_DIR / "modelos" / ID


def _lognormal_percentiles(
    rng: _np.random.Generator, p10: float, p50: float, p90: float
) -> _np.ndarray:
    """Muestra lognormal con mediana P50 y el 80 % central entre P10 y P90.

    P10 y P90 son percentiles, no límites: el 20 % de las simulaciones cae fuera.
    """
    p10, p50, p90 = (max(v, 1e-9) for v in (p10, p50, p90))
    sigma = max(float(_np.log(p90) - _np.log(p10)) / (2 * Z90), 0.0)
    muestra: _np.ndarray = p50 * _np.exp(sigma * rng.standard_normal(N_SIMULACIONES))
    return muestra


def simular_van(
    perfil: PerfilCPD,
    muni: pd.Series,
    precio_p10: float,
    precio_p50: float,
    precio_p90: float,
    alquiler_eur_m2: float,
    alquiler_error_log_sd: float,
    rng: _np.random.Generator,
    pue_b3: float | None = None,
) -> tuple[_np.ndarray, _np.ndarray]:
    """Devuelve 10.000 VAN simulados para un municipio.

    ``precio_p*`` es el precio industrial (€/MWh, spot de A3 × factor de A4).
    ``pue_b3`` es el PUE de B3 sin redundancia; si falta, se usa el del motor.
    """
    if pue_b3 is not None and _np.isfinite(pue_b3):
        pue_base = pue_b3 + costes.PUE_EXTRA_TIER.get(perfil.tier, 0.03)
    else:
        pue_base = float(
            costes.pue(
                float(muni["dias_media_bajo_18c_normal"]),
                float(muni["dias_max_35c_normal"]),
                perfil.refrigeracion,
                perfil.tier,
            )
        )

    precio_mwh = _lognormal_percentiles(rng, precio_p10, precio_p50, precio_p90)
    precio_kwh = precio_mwh / 1000.0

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


def _entrega(id_modelo: str, fichero: str) -> pd.DataFrame | None:
    ruta = datos.GOLD_DIR / "modelos" / id_modelo / fichero
    if not ruta.exists():
        return None
    df = pd.read_parquet(ruta)
    df["mun_code"] = df["mun_code"].astype(str)
    return df.set_index("mun_code")


def _columna(
    df: pd.DataFrame | None, columna: str, codigos: pd.Series, defecto: float
) -> _np.ndarray:
    """Valor de una entrega por municipio, con ``defecto`` si falta."""
    if df is None or columna not in df.columns:
        return _np.full(len(codigos), defecto)
    return df[columna].reindex(codigos).astype(float).fillna(defecto).to_numpy()


def entrenar(verbose: bool = True) -> dict[str, Any]:
    """Ejecuta 10.000 simulaciones para cada municipio con perfil hyperscale."""
    perfil = PERFILES["hyperscale"]
    rng = _np.random.default_rng(SEMILLA)
    muni = datos.municipios().reset_index(drop=True)
    codigos = muni["mun_code"].astype(str)

    a3 = _entrega("A3", "por_municipio.parquet")
    a4 = _entrega("A4", "por_municipio.parquet")
    b3 = _entrega("B3", "predicciones.parquet")
    c1 = _entrega("C1", "predicciones.parquet")
    usadas = [
        m
        for m, df in (("A3", a3), ("A4", a4), ("B3", b3), ("C1", c1))
        if df is not None
    ]

    # Precio industrial = spot (A3) × factor industrial (A4), escenario a escenario
    precio = {
        q: _columna(a3, f"precio_luz_eur_mwh_{q}", codigos, spot)
        * _columna(a4, col, codigos, factor)
        for q, spot, factor, col in zip(
            ("p10", "p50", "p90"),
            SPOT_DEFECTO,
            FACTOR_DEFECTO,
            (
                "factor_precio_industrial_p10",
                "factor_precio_industrial",
                "factor_precio_industrial_p90",
            ),
            strict=True,
        )
    }
    col_pue = COLUMNA_PUE_B3.get(perfil.refrigeracion)
    pue_b3 = (
        _columna(b3, col_pue, codigos, _np.nan)
        if col_pue
        else _np.full(len(codigos), _np.nan)
    )
    alquiler = _columna(c1, "alquiler_eur_m2", codigos, _np.nan)
    alquiler = _np.where(
        _np.isfinite(alquiler),
        alquiler,
        muni["alquiler_mensual_eur"].to_numpy(dtype=float),
    )
    alquiler_sd = _columna(c1, "alquiler_error_log_sd", codigos, 0.20)
    alquiler_sd = _np.where(_np.isfinite(alquiler_sd), alquiler_sd, 0.0)

    filas: list[dict[str, float | str | bool]] = []
    for i in range(len(muni)):
        row = muni.iloc[i]
        code = str(row["mun_code"])
        van, retorno_muestra = simular_van(
            perfil,
            row,
            float(precio["p10"][i]),
            float(precio["p50"][i]),
            float(precio["p90"][i]),
            float(alquiler[i]),
            float(alquiler_sd[i]),
            rng,
            pue_b3=float(pue_b3[i]),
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
    prob = por_municipio["prob_van_positivo"]
    metricas: dict[str, Any] = {
        "id": ID,
        "nombre": "Montecarlo del VAN",
        "objetivo": "Distribución del VAN y probabilidad de VAN positivo por municipio",
        "filtro_web": ["inversión", "retorno"],
        "modelo": {
            "nombre": "Montecarlo de costes del perfil hyperscale",
            "n_simulaciones": N_SIMULACIONES,
            "resultado": {
                "prob_van_positivo_media": round(float(prob.mean()), 4),
                "pct_municipios_prob_80": round(float((prob >= 0.8).mean() * 100), 2),
                "van_p50_mediana_meur": round(
                    float(por_municipio["van_p50"].median()) / 1e6, 1
                ),
                "anios_retorno_mediana": round(
                    float(por_municipio["anios_retorno"].median()), 1
                ),
            },
        },
        "linea_base": {
            "nombre": "VAN determinista existente (mismos costes sin muestreo)",
            "test": "No aplica: simulación de riesgo",
        },
        "tipo_validacion": (
            "Backtest no aplicable; análisis de sensibilidad por percentiles"
        ),
        "entregas_usadas": usadas,
        "variables": [
            "precio spot de A3 × factor industrial de A4",
            "PUE de B3 (clima 2026-2040) + redundancia del tier",
            "alquiler C1",
            "ocupación",
            "CAPEX",
        ],
        "hipotesis": {
            "perfil": "hyperscale",
            "precio": "lognormal con mediana P50 y P10/P90 como percentiles",
            "desviacion_pue": 0.05,
            "desviacion_ocupacion": 0.08,
            "desviacion_log_capex": 0.12,
            "metros_cuadrados_por_persona_alquiler": M2_POR_PERSONA_ALQUILER,
        },
        "limites": [
            "Sin backtest: no hay VAN reales de CPD españoles con los que comparar.",
            "Las incertidumbres de precio, PUE, ocupación y CAPEX se suponen "
            "independientes.",
            "El factor industrial de A4 supone peajes, cargos e impuestos como en "
            "2015-2025.",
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
        print(f"\nEntregas usadas: {', '.join(usadas) or 'ninguna'}")
        print(f"Probabilidad VAN positivo media: {prob.mean():.1%}")
    return metricas


if __name__ == "__main__":
    entrenar()
