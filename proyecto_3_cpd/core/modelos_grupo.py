"""Modelos del grupo dentro del motor (data/gold/modelos/<ID>/).

Qué cambia cada uno cuando se usan (``Escenario.usar_modelos``, activo por defecto):

- B3: PUE de cada municipio con el clima de la vida útil (2026-2040), en vez de la
  fórmula de días de free cooling. Se suma el extra del tier y, si el simulador sube
  la temperatura, el mismo incremento que da la fórmula.
- A3 × A4: precio de la luz = precio industrial medio 2026-2045 de la banda de consumo
  (spot de A3 por el factor de A4), en vez del último dato de Eurostat.
- C1: alquiler de los municipios sin dato del Mitma estimado por el modelo, en vez de
  la mediana de la provincia.
- B1: riesgo de sequía con las reservas de la cuenca, el SPI-12 y Aqueduct (índice
  0-100 pasado a 0-5), en vez de solo Aqueduct.

Y en la ficha, sin tocar la nota: rango de VAN de D6, parecido con los sitios con CPD
de E1, sequía de la cuenca de B1, alquiler de C1 y demanda de la comunidad de A1.

Si falta una entrega, el motor usa su valor base: nada se rompe.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from proyecto_3_cpd.core import datos
from proyecto_3_cpd.core.tipos_cpd import PerfilCPD, Refrigeracion

# Columna de B3 según la refrigeración (la inmersión no la cubre B3)
COLUMNA_PUE_B3 = {
    Refrigeracion.AIRE: "pue_estimado",
    Refrigeracion.EVAPORATIVA: "pue_evap_estimado",
    Refrigeracion.ADIABATICA: "pue_evap_estimado",
}
NIVEL_ALQUILER_C1 = "modelo C1"


def carpeta() -> Path:
    return datos.GOLD_DIR / "modelos"


@lru_cache(maxsize=16)
def _leer(id_modelo: str, fichero: str) -> pd.DataFrame | None:
    ruta = carpeta() / id_modelo / fichero
    if not ruta.exists():
        return None
    df = pd.read_parquet(ruta)
    if "mun_code" in df.columns:
        df["mun_code"] = df["mun_code"].astype(str)
        df = df.set_index("mun_code", drop=False)
    return df


@lru_cache(maxsize=1)
def _etiquetas_e1() -> dict[str, str]:
    ruta = carpeta() / "E1" / "metricas.json"
    if not ruta.exists():
        return {}
    etiquetas: dict[str, str] = json.loads(ruta.read_text(encoding="utf-8")).get(
        "etiquetas", {}
    )
    return etiquetas


def limpiar_cache() -> None:
    """Para cuando se reentrena un modelo con la API en marcha (y en los tests)."""
    _leer.cache_clear()
    municipios.cache_clear()
    _precio_bandas.cache_clear()
    _ratio_alquiler.cache_clear()
    _etiquetas_e1.cache_clear()


def disponibles() -> list[str]:
    """Entregas que el motor está usando."""
    usadas = {
        "A3": ("A3", "predicciones.parquet"),
        "A4": ("A4", "predicciones.parquet"),
        "B1": ("B1", "predicciones.parquet"),
        "B3": ("B3", "predicciones.parquet"),
        "C1": ("C1", "predicciones.parquet"),
        "D6": ("D6", "por_municipio.parquet"),
        "E1": ("E1", "predicciones.parquet"),
        "A1": ("A1", "predicciones.parquet"),
    }
    return sorted(k for k, (i, f) in usadas.items() if _leer(i, f) is not None)


# --- Datos del municipio: C1 (alquiler) y B1 (sequía) ------------------------------


@lru_cache(maxsize=1)
def _ratio_alquiler() -> float:
    """€/mes de una vivienda por cada €/m², con los municipios que tienen los dos."""
    c1 = _leer("C1", "predicciones.parquet")
    m = datos.municipios()
    if c1 is None:
        return float("nan")
    reales = c1[c1["alquiler_es_real"].astype(bool)].index.intersection(m.index)
    ratio = m.loc[reales, "alquiler_mensual_eur"] / c1.loc[reales, "alquiler_eur_m2"]
    return float(ratio.replace([np.inf, -np.inf], np.nan).median())


@lru_cache(maxsize=2)
def municipios(usar_modelos: bool = True) -> pd.DataFrame:
    """Tabla de municipios con las columnas que corrigen C1 y B1.

    Sin modelos es ``datos.municipios()`` tal cual. Con modelos es una copia: la
    original no se toca.
    """
    base = datos.municipios()
    if not usar_modelos:
        return base
    m = base.copy()

    c1 = _leer("C1", "predicciones.parquet")
    ratio = _ratio_alquiler()
    if c1 is not None and np.isfinite(ratio):
        estimados = c1.index[~c1["alquiler_es_real"].astype(bool)].intersection(m.index)
        # Solo donde el dato era la mediana de la provincia (no el del propio municipio)
        estimados = estimados[m.loc[estimados, "alquiler_nivel"] != "municipio"]
        m.loc[estimados, "alquiler_mensual_eur"] = (
            c1.loc[estimados, "alquiler_eur_m2"] * ratio
        ).round(0)
        m.loc[estimados, "alquiler_nivel"] = NIVEL_ALQUILER_C1

    b1 = _leer("B1", "predicciones.parquet")
    if b1 is not None:
        riesgo = b1["riesgo_hidrico"].reindex(m.index) / 20  # 0-100 → 0-5
        m["riesgo_sequia_score"] = riesgo.fillna(m["riesgo_sequia_score"]).round(2)
    return m


# --- Costes: B3 (PUE) y A3 × A4 (precio de la luz) ---------------------------------


def pue_b3(perfil: PerfilCPD, muni: pd.DataFrame) -> pd.Series | None:
    """PUE de B3 sin el extra del tier, o None si B3 no cubre esa refrigeración."""
    col = COLUMNA_PUE_B3.get(perfil.refrigeracion)
    b3 = _leer("B3", "predicciones.parquet")
    if col is None or b3 is None or col not in b3.columns:
        return None
    return b3[col].reindex(muni.index.astype(str)).set_axis(muni.index).astype(float)


@lru_cache(maxsize=1)
def _precio_bandas() -> pd.DataFrame | None:
    """Precio industrial medio 2026-2045 por banda de consumo (A4 con el spot de A3)."""
    a4 = _leer("A4", "predicciones.parquet")
    if a4 is None:
        return None
    cols = [f"precio_industrial_eur_mwh_{q}" for q in ("p10", "p50", "p90")]
    medias = a4.groupby("banda")[cols].mean()
    limites = datos.precio_electricidad().set_index("banda")["consumo_min_mwh"]
    medias["consumo_min_mwh"] = limites.reindex(medias.index)
    return medias.dropna(subset=["consumo_min_mwh"]).sort_values("consumo_min_mwh")


def precio_luz_eur_kwh(consumo_mwh: float, escenario: str = "p50") -> float | None:
    """Precio industrial (€/kWh) de la banda de ``consumo_mwh``, o None si no hay.

    A4 cubre las bandas desde 2 GWh/año; por debajo se queda el dato de Eurostat.
    """
    bandas = _precio_bandas()
    if bandas is None or bandas.empty or consumo_mwh < bandas["consumo_min_mwh"].min():
        return None
    fila = bandas[bandas["consumo_min_mwh"] <= consumo_mwh].iloc[-1]
    return float(fila[f"precio_industrial_eur_mwh_{escenario}"]) / 1000


def escenarios_precio() -> dict[str, float] | None:
    """Factores del simulador para los escenarios bajo y alto de A3 (medio = 1)."""
    a3 = _leer("A3", "predicciones.parquet")
    if a3 is None:
        return None
    p = {q: float(a3[f"precio_luz_eur_mwh_{q}"].mean()) for q in ("p10", "p50", "p90")}
    return {
        "bajo": round(p["p10"] / p["p50"], 3),
        "medio": 1.0,
        "alto": round(p["p90"] / p["p50"], 3),
    }


def calentamiento_b3() -> dict[str, float] | None:
    """Calentamiento medio de España que proyecta B3 (°C sobre el clima actual)."""
    b3 = _leer("B3", "predicciones.parquet")
    if b3 is None:
        return None
    return {
        "vida_util": round(float(b3["calentamiento_estimado_c"].median()), 2),
        "anio_2050": round(float(b3["calentamiento_2050_c"].median()), 2),
    }


# --- Ficha: lo que aportan D6, E1, B1, C1 y A1 --------------------------------------


def _num(v: Any, d: int = 3) -> float | None:
    if v is None or pd.isna(v):
        return None
    return round(float(v), d)


def _fila(id_modelo: str, fichero: str, mun_code: str) -> pd.Series | None:
    df = _leer(id_modelo, fichero)
    if df is None or mun_code not in df.index:
        return None
    fila = df.loc[mun_code]
    return fila if isinstance(fila, pd.Series) else None


def info_ficha(mun_code: str, ccaa_name: str, perfil: PerfilCPD) -> dict[str, Any]:
    """Resultados de los modelos para un municipio (sin cambiar la nota)."""
    out: dict[str, Any] = {"disponibles": disponibles()}

    d6 = _fila("D6", "por_municipio.parquet", mun_code)
    if d6 is not None:
        out["d6"] = {
            "perfil": "hyperscale",
            "aplica": perfil.clave == "hyperscale",
            "van_p10_eur": _num(d6["van_p10"], 0),
            "van_p50_eur": _num(d6["van_p50"], 0),
            "van_p90_eur": _num(d6["van_p90"], 0),
            "prob_van_positivo": _num(d6["prob_van_positivo"], 4),
            "anios_retorno": _num(d6["anios_retorno"], 1),
        }

    e1 = _fila("E1", "predicciones.parquet", mun_code)
    if e1 is not None:
        total = _leer("E1", "predicciones.parquet")
        out["e1"] = {
            "prob_cpd_pu": _num(e1["prob_cpd_pu"], 4),
            "puesto": int(e1["puesto_pu"]),
            "de": 0 if total is None else len(total),
            "n_cpd_existentes": int(e1["n_cpd_existentes"]),
            "razones": [
                {
                    "variable": str(e1[f"razon_{i}"]),
                    "etiqueta": _etiquetas_e1().get(
                        str(e1[f"razon_{i}"]), str(e1[f"razon_{i}"])
                    ),
                    "shap": _num(e1[f"shap_{i}"], 4),
                }
                for i in (1, 2, 3)
            ],
        }

    b1 = _fila("B1", "predicciones.parquet", mun_code)
    if b1 is not None:
        out["b1"] = {
            "cuenca": str(b1["cuenca"]),
            "prob_sequia": _num(b1["prob_sequia"], 3),
            "pct_llenado_ultimo": _num(b1["pct_llenado_ultimo"], 1),
            "riesgo_hidrico": _num(b1["riesgo_hidrico"], 1),
            "nivel": str(b1["nivel_riesgo_hidrico"]),
            "recomendacion": str(b1["recomendacion_refrigeracion"]),
        }

    c1 = _fila("C1", "predicciones.parquet", mun_code)
    if c1 is not None:
        out["c1"] = {
            "alquiler_eur_m2": _num(c1["alquiler_eur_m2"], 2),
            "es_real": bool(c1["alquiler_es_real"]),
            "error_log_sd": _num(c1.get("alquiler_error_log_sd"), 4),
        }

    b3 = _fila("B3", "predicciones.parquet", mun_code)
    if b3 is not None:
        out["b3"] = {
            "pue_aire_actual": _num(b3["pue_aire_actual"]),
            "pue_aire_vida_util": _num(b3["pue_estimado"]),
            "pue_aire_2050": _num(b3["pue_aire_2050"]),
            "calentamiento_c": _num(b3["calentamiento_estimado_c"], 2),
            "dias_free_cooling": _num(b3["dias_free_cooling"], 0),
        }

    a1 = _leer("A1", "predicciones.parquet")
    if a1 is not None:
        nombre = ccaa_name.replace("Ciudad Autónoma de ", "")
        serie = a1[a1["ccaa"] == nombre]
        if not serie.empty:
            anual = serie.groupby(pd.to_datetime(serie["fecha"]).dt.year)[
                "prevision_mwh"
            ].sum()
            ini, fin = int(anual.index.min()), int(anual.index.max())
            out["a1"] = {
                "ccaa": nombre,
                "anio_inicio": ini,
                "anio_fin": fin,
                "demanda_inicio_twh": round(float(anual[ini]) / 1e6, 2),
                "demanda_fin_twh": round(float(anual[fin]) / 1e6, 2),
                "crecimiento_pct": round(float(anual[fin] / anual[ini] - 1) * 100, 1),
            }
    return out
