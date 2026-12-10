"""A4 · Precio industrial real de la electricidad (con peajes, cargos e impuestos).

El precio spot (A3) no es lo que paga un CPD: encima van los peajes de red, los
cargos del sistema y el impuesto eléctrico. Este modelo traduce el precio
mayorista al precio que paga una empresa en España según su consumo anual.

Datos:

- Precio para consumidores no domésticos de Eurostat (``nrg_pc_205``), España,
  en €/kWh sin IVA (las empresas lo recuperan), semestral y por banda de
  consumo. Se usan las cuatro bandas de los tipos de CPD (de 2 GWh/año en
  adelante).
- Precio spot corregido (REE, serie 600), en media por semestre.

Modelo, una ecuación por banda:

    precio_industrial = a + b1 · spot + b2 · spot del semestre anterior

``a`` es la parte que no depende del mercado (peajes y cargos) y el retardo
recoge que los contratos industriales siguen al mercado con unos meses de
retraso. Por eso el factor precio/spot no es fijo: pesa más con el spot barato.

Validación 60/20/20 temporal por semestres (``entrega.split_temporal_60_20_20``):
se comparan dos líneas base (repetir el último precio y un factor fijo
precio/spot) y dos regresiones, se elige en validación y el test se mira una
vez con el modelo elegido, reajustado con entrenamiento + validación.

Escenarios 2026-2045: se aplican las ecuaciones a los escenarios bajo, central
y alto de A3. A largo plazo se toma spot del semestre anterior = spot, así que
precio = a + (b1 + b2) · spot.

    uv run python -m proyecto_3_cpd.modelos.entrenar A4
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from proyecto_3_cpd.core import datos
from proyecto_3_cpd.modelos import a3_precio, entrega

ID = "A4"

# Bandas de consumo anual de Eurostat que corresponden a los tipos de CPD
BANDAS: dict[str, str] = {
    "MWH2000-19999": "2-20 GWh/año",
    "MWH20000-69999": "20-70 GWh/año",
    "MWH70000-149999": "70-150 GWh/año",
    "MWH_GE150000": "≥150 GWh/año",
}
# Banda de los CPD grandes (hyperscale, campus IA): la del factor por municipio
BANDA_REFERENCIA = "MWH_GE150000"
ESCENARIOS = ("p10", "p50", "p90")

MODELOS: dict[str, str] = {
    "ingenuo": "Base: repetir el último precio",
    "factor_fijo": "Base: factor fijo precio/spot (el último)",
    "lineal": "Regresión: a + b · spot",
    "lineal_retardo": "Regresión: a + b1 · spot + b2 · spot del semestre anterior",
}
BASES = ("ingenuo", "factor_fijo")
VARIABLES: dict[str, list[str]] = {
    "lineal": ["spot"],
    "lineal_retardo": ["spot", "spot_ant"],
}


# --- Datos ---------------------------------------------------------------------


def precio_industrial() -> pd.DataFrame:
    """Precio sin IVA de España por semestre y banda (€/MWh)."""
    e = datos.tabla_plata("03_energia/precio_electricidad_no_domestica_europa")
    t = e[
        (e["tabla"] == "NRG_PC_205")
        & (e["pais"] == "ES")
        & (e["currency"] == "EUR")
        & (e["tax"] == "X_VAT")
        & e["nrg_cons"].isin(list(BANDAS))
    ]
    return pd.DataFrame(
        {
            "periodo": t["periodo"].astype(str),
            "banda": t["nrg_cons"].astype(str),
            "precio": t["precio_eur_kwh"].astype(float) * 1000,
        }
    ).reset_index(drop=True)


def spot_semestral() -> pd.Series:
    """Precio spot medio de cada semestre (€/MWh), con índice '2015-S1'..."""
    s = a3_precio.serie()
    idx = pd.DatetimeIndex(s.index)
    semestre = np.where(idx.month <= 6, "S1", "S2")
    periodo = pd.Index(idx.year.astype(str) + "-" + semestre, name="periodo")
    return s.groupby(periodo).mean().rename("spot")


def tabla() -> pd.DataFrame:
    """Panel semestre × banda con precio industrial, spot y spot anterior."""
    spot = spot_semestral()
    sp = pd.DataFrame({"spot": spot, "spot_ant": spot.shift(1)})
    d = precio_industrial().merge(sp, left_on="periodo", right_index=True)
    return d.dropna().sort_values(["periodo", "banda"]).reset_index(drop=True)


# --- Modelos --------------------------------------------------------------------


def ajustar(entreno: pd.DataFrame, modelo: str) -> dict[str, dict[str, float]]:
    """Parámetros de ``modelo`` para cada banda, ajustados con ``entreno``."""
    params: dict[str, dict[str, float]] = {}
    for banda, g in entreno.groupby("banda"):
        g = g.sort_values("periodo")
        if modelo == "ingenuo":
            params[str(banda)] = {"precio": float(g["precio"].iloc[-1])}
        elif modelo == "factor_fijo":
            ultimo = g.iloc[-1]
            params[str(banda)] = {"factor": float(ultimo["precio"] / ultimo["spot"])}
        else:
            cols = VARIABLES[modelo]
            x = np.column_stack([np.ones(len(g)), g[cols].to_numpy(dtype=float)])
            coef = np.linalg.lstsq(x, g["precio"].to_numpy(dtype=float), rcond=None)[0]
            params[str(banda)] = {
                "a": float(coef[0]),
                **{f"b_{c}": float(v) for c, v in zip(cols, coef[1:], strict=True)},
            }
    return params


def predecir(
    params: dict[str, dict[str, float]], d: pd.DataFrame, modelo: str
) -> np.ndarray:
    """Precio industrial (€/MWh) de cada fila de ``d`` con los parámetros dados."""
    out = np.empty(len(d))
    for i, (banda, spot, spot_ant) in enumerate(
        zip(d["banda"], d["spot"], d["spot_ant"], strict=True)
    ):
        p = params[str(banda)]
        if modelo == "ingenuo":
            out[i] = p["precio"]
        elif modelo == "factor_fijo":
            out[i] = p["factor"] * spot
        else:
            out[i] = p["a"] + p["b_spot"] * spot + p.get("b_spot_ant", 0.0) * spot_ant
    return out


def precio_largo_plazo(p: dict[str, float], spot: Any) -> Any:
    """Precio industrial a largo plazo: el spot anterior se toma igual al actual."""
    return p["a"] + (p["b_spot"] + p.get("b_spot_ant", 0.0)) * spot


def _metricas(real: pd.Series, pred: np.ndarray) -> dict[str, float]:
    m = entrega.metricas_regresion(real, pred)
    return {k: m[k] for k in ("mae", "rmse", "mape_pct", "r2")}


# --- Escenarios -------------------------------------------------------------------


def _escenarios_a3() -> tuple[pd.DataFrame, dict[str, float]]:
    """Escenarios anuales de A3 y su media 2026-2045 (lo que entra en un VAN)."""
    carpeta = a3_precio.carpeta()
    anual_f = carpeta / "predicciones.parquet"
    medio_f = carpeta / "por_municipio.parquet"
    if not (anual_f.exists() and medio_f.exists()):
        raise FileNotFoundError(
            "A4 necesita los escenarios de A3. Entrena antes A3: "
            "uv run python -m proyecto_3_cpd.modelos.entrenar A3"
        )
    anual = pd.read_parquet(anual_f)
    fila = pd.read_parquet(medio_f).iloc[0]
    medio = {e: float(fila[f"precio_luz_eur_mwh_{e}"]) for e in ESCENARIOS}
    return anual, medio


def escenarios(
    params: dict[str, dict[str, float]], anual_a3: pd.DataFrame
) -> pd.DataFrame:
    """Precio industrial y factor por año, banda y escenario de A3."""
    filas = []
    for banda, p in params.items():
        base = pd.DataFrame({"anio": anual_a3["anio"].astype(int), "banda": banda})
        base["banda_nombre"] = BANDAS[banda]
        for e in ESCENARIOS:
            spot = anual_a3[f"precio_luz_eur_mwh_{e}"].to_numpy(dtype=float)
            precio = precio_largo_plazo(p, spot)
            base[f"spot_eur_mwh_{e}"] = spot.round(2)
            base[f"precio_industrial_eur_mwh_{e}"] = np.round(precio, 2)
            base[f"factor_precio_industrial_{e}"] = np.round(precio / spot, 3)
        filas.append(base)
    return pd.concat(filas, ignore_index=True)


# --- Entrenamiento -------------------------------------------------------------------


def entrenar(verbose: bool = True) -> dict[str, Any]:
    d = tabla()
    tr, va, te = entrega.split_temporal_60_20_20(d, col_fecha="periodo")

    # 1. Elegir en validación (ajuste solo con entrenamiento)
    val = {m: _metricas(va["precio"], predecir(ajustar(tr, m), va, m)) for m in MODELOS}
    candidatos = [m for m in MODELOS if m not in BASES]
    elegido = min(candidatos, key=lambda m: val[m]["mae"])

    # 2. Test, una sola vez, reajustando con entrenamiento + validación
    tv = pd.concat([tr, va])
    test = {
        m: _metricas(te["precio"], predecir(ajustar(tv, m), te, m)) for m in MODELOS
    }

    # 3. Modelo final con todos los semestres y escenarios de A3
    params = ajustar(d, elegido)
    anual_a3, medio_a3 = _escenarios_a3()
    esc = escenarios(params, anual_a3)
    referencia = {
        e: round(
            precio_largo_plazo(params[BANDA_REFERENCIA], medio_a3[e]) / medio_a3[e], 3
        )
        for e in ESCENARIOS
    }
    por_banda = {
        BANDAS[b]: {
            "a_eur_mwh": round(p["a"], 2),
            **{k: round(v, 3) for k, v in p.items() if k.startswith("b_")},
            **{
                f"precio_eur_mwh_{e}": round(precio_largo_plazo(p, medio_a3[e]), 2)
                for e in ESCENARIOS
            },
            **{
                f"factor_{e}": round(
                    precio_largo_plazo(p, medio_a3[e]) / medio_a3[e], 3
                )
                for e in ESCENARIOS
            },
        }
        for b, p in params.items()
    }

    codigos = pd.read_parquet(
        datos.GOLD_DIR / "municipios.parquet", columns=["mun_code"]
    )["mun_code"].astype(str)
    por_municipio = pd.DataFrame(
        {
            "mun_code": codigos,
            "factor_precio_industrial": referencia["p50"],
            "factor_precio_industrial_p10": referencia["p10"],
            "factor_precio_industrial_p90": referencia["p90"],
        }
    )

    periodos = sorted(d["periodo"].unique())
    metricas: dict[str, Any] = {
        "nombre": "Precio industrial real de la electricidad",
        "filtro_web": ["gasto mensual"],
        "objetivo": "precio sin IVA para empresas (Eurostat nrg_pc_205), €/MWh",
        "tipo_validacion": "60/20/20 temporal por semestres (split_temporal_60_20_20)",
        "n": {
            "train": int(tr["periodo"].nunique()),
            "val": int(va["periodo"].nunique()),
            "test": int(te["periodo"].nunique()),
            "bandas": len(BANDAS),
            "periodos": f"{periodos[0]} a {periodos[-1]}",
        },
        "tramos": {
            "train": f"{tr['periodo'].min()} a {tr['periodo'].max()}",
            "val": f"{va['periodo'].min()} a {va['periodo'].max()}",
            "test": f"{te['periodo'].min()} a {te['periodo'].max()}",
        },
        "variables": ["spot medio del semestre", "spot del semestre anterior"],
        "linea_base": {
            "nombre": "mejor de: repetir el último precio / factor fijo",
            "val": {m: val[m] for m in BASES},
            "test": {m: test[m] for m in BASES},
        },
        "modelo": {
            "nombre": MODELOS[elegido],
            "val": val[elegido],
            "test": test[elegido],
        },
        "comparacion": {
            MODELOS[m]: {"val_mae": val[m]["mae"], "test_mae": test[m]["mae"]}
            for m in MODELOS
        },
        "por_banda": por_banda,
        "factor_referencia": {
            "banda": BANDAS[BANDA_REFERENCIA],
            "spot_a3_media_2026_2045": medio_a3,
            **{f"factor_{e}": v for e, v in referencia.items()},
        },
        "notas": [
            "El precio no depende del municipio sino de la banda de consumo: "
            "por_municipio lleva el factor de la banda ≥150 GWh/año (CPD grandes), "
            "y predicciones.parquet el de cada banda.",
            "factor_precio_industrial = precio industrial / spot, con el spot medio "
            "2026-2045 de A3 (escenario central; _p10 y _p90 para bajo y alto).",
            "A largo plazo se toma spot del semestre anterior = spot.",
            "Supone que peajes, cargos e impuestos siguen como en 2015-2025 (el "
            "impuesto eléctrico se rebajó varias veces entre 2021 y 2024).",
            f"Pocos datos: {len(periodos)} semestres; el test son "
            f"{te['periodo'].nunique()} semestres por banda.",
        ],
    }
    destino = entrega.guardar_entrega(ID, esc, metricas, por_municipio=por_municipio)
    if verbose:
        print(f"Modelo elegido: {MODELOS[elegido]}")
        print(pd.DataFrame(metricas["comparacion"]).T.to_string())
        print(f"Factor ≥150 GWh (bajo/central/alto): {referencia}")
        print(f"Guardado en {destino}")
    return metricas
