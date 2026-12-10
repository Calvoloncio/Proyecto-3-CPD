"""Utilidades comunes para entregar un modelo (split 60/20/20, métricas, ficheros).

Todos los modelos del grupo usan este módulo, así los resultados salen siempre
en el mismo formato y la tabla final se construye sin tocar nada a mano.

Reparto 60/20/20:
- 60 % entrenamiento (train): aquí se ajusta el modelo.
- 20 % validación (val): aquí se comparan modelos y se ajustan hiperparámetros.
- 20 % test: se mira UNA sola vez, con el modelo ya elegido.

Series temporales -> `split_temporal_60_20_20` (por orden cronológico).
Modelos por municipio -> `split_grupos_60_20_20` (por provincia, sin mezclar).
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

SEMILLA = 42
PROPORCIONES = (0.6, 0.2, 0.2)

RAIZ = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("CPD_DATA_DIR", RAIZ / "data"))
GOLD_DIR = DATA_DIR / "gold"
MODELOS_DIR = GOLD_DIR / "modelos"

# Contrato: columnas que cada modelo DEBE entregar por municipio. Nombres y
# unidades fijos: la tabla final y la web dependen de ellos.
CONTRATO: dict[str, list[str]] = {
    "A3": [
        "precio_luz_eur_mwh_p10",
        "precio_luz_eur_mwh_p50",
        "precio_luz_eur_mwh_p90",
    ],
    "A4": ["factor_precio_industrial"],
    "B1": ["prob_sequia"],
    "B3": ["pue_estimado", "dias_free_cooling"],
    "B5": ["precio_agua_eur_m3"],
    "C1": ["alquiler_eur_m2", "alquiler_es_real"],
    "C5": ["ocupados_industria", "paro_industria"],
    "C6": ["suelo_eur_m2_2030"],
    "D2": ["prob_sismo_m5_30a"],
    "D3": ["trabajadores_30min", "trabajadores_60min"],
    "D6": ["van_p10", "van_p50", "van_p90", "prob_van_positivo", "anios_retorno"],
    # Random Forest PU: parecido (0-1) con los municipios donde ya hay CPD
    "E1": ["prob_cpd_pu"],
}


# --- Splits 60/20/20 -----------------------------------------------------------


def split_temporal_60_20_20(
    df: pd.DataFrame, col_fecha: str | None = None
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Corta por orden cronológico: 60 % más antiguo, 20 % intermedio, 20 % reciente.

    Con datos de panel (varias filas por fecha) corta por fechas, de modo que una
    misma fecha nunca queda repartida entre dos tramos. Si `col_fecha` es None se
    usa el índice, que debe ser temporal.
    """
    d = df.sort_index() if col_fecha is None else df.sort_values(col_fecha)
    clave = pd.Index(d.index) if col_fecha is None else pd.Index(d[col_fecha])
    fechas = clave.unique().sort_values()
    if len(fechas) < 10:
        raise ValueError(
            f"Solo hay {len(fechas)} fechas: muy pocas para 60/20/20. "
            "Usa backtest de origen móvil."
        )
    f1 = fechas[int(len(fechas) * PROPORCIONES[0])]
    f2 = fechas[int(len(fechas) * (PROPORCIONES[0] + PROPORCIONES[1]))]
    return (
        d[np.asarray(clave < f1)],
        d[np.asarray((clave >= f1) & (clave < f2))],
        d[np.asarray(clave >= f2)],
    )


def split_grupos_60_20_20(
    grupos: pd.Series | np.ndarray, semilla: int = SEMILLA
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Reparte filas en train/val/test sin partir nunca un grupo (p. ej. provincia).

    Devuelve tres arrays de POSICIONES (para `.iloc`). Reparte los grupos de
    mayor a menor, cada uno al tramo al que más le falta, así las proporciones
    de filas quedan muy cerca de 60/20/20. Determinista con `semilla`.
    """
    g = pd.Series(np.asarray(grupos)).reset_index(drop=True)
    if g.isna().any():
        raise ValueError("Hay filas sin grupo (nulos): asígnales uno antes de partir.")
    tam = g.value_counts()
    rng = np.random.default_rng(semilla)
    orden = (
        pd.DataFrame(
            {
                "grupo": tam.index,
                "n": tam.to_numpy(),
                "r": rng.permutation(len(tam)),
            }
        )
        .sort_values(["n", "r"], ascending=[False, True])
        .reset_index(drop=True)
    )
    objetivo = len(g) * np.array(PROPORCIONES)
    lleno = np.zeros(3)
    destino: dict[Any, int] = {}
    for grupo, n in zip(orden["grupo"], orden["n"], strict=True):
        k = int(np.argmax(objetivo - lleno))
        destino[grupo] = k
        lleno[k] += n
    tramo = g.map(destino).to_numpy()
    return (
        np.flatnonzero(tramo == 0),
        np.flatnonzero(tramo == 1),
        np.flatnonzero(tramo == 2),
    )


# --- Métricas ------------------------------------------------------------------


def metricas_regresion(real: Any, pred: Any) -> dict[str, float]:
    """MAE, RMSE, R² y MAPE (en %). Ignora pares con nulos."""
    r = np.asarray(real, dtype=float)
    p = np.asarray(pred, dtype=float)
    ok = ~(np.isnan(r) | np.isnan(p))
    r, p = r[ok], p[ok]
    if len(r) == 0:
        raise ValueError("No hay datos para calcular métricas.")
    err = r - p
    ss_tot = float(np.sum((r - r.mean()) ** 2))
    no_cero = r != 0
    out: dict[str, float] = {
        "n": int(len(r)),
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err**2))),
        "r2": float(1 - np.sum(err**2) / ss_tot) if ss_tot > 0 else float("nan"),
        "mape_pct": float(np.mean(np.abs(err[no_cero] / r[no_cero])) * 100)
        if no_cero.any()
        else float("nan"),
    }
    return {k: (round(v, 4) if k != "n" else v) for k, v in out.items()}


# --- Validación y escritura de la entrega ----------------------------------------


def validar_predicciones(id_modelo: str, df: pd.DataFrame) -> list[str]:
    """Devuelve la lista de problemas del fichero (vacía si todo está bien)."""
    problemas: list[str] = []
    if "mun_code" in df.columns:
        mc = df["mun_code"]
        if not (pd.api.types.is_string_dtype(mc) or mc.dtype == object):
            problemas.append(f"mun_code debe ser texto, es {mc.dtype}")
        else:
            if mc.isna().any():
                problemas.append("mun_code tiene nulos")
            if not mc.dropna().astype(str).str.fullmatch(r"\d{5}").all():
                problemas.append("mun_code debe tener exactamente 5 dígitos ('01001')")
            if mc.duplicated().any():
                problemas.append("mun_code duplicado: una fila por municipio")
        faltan = [c for c in CONTRATO.get(id_modelo, []) if c not in df.columns]
        if faltan:
            problemas.append(f"faltan columnas del contrato {id_modelo}: {faltan}")
        for c in CONTRATO.get(id_modelo, []):
            if c in df.columns and df[c].isna().all():
                problemas.append(f"la columna {c} está vacía")
    elif not ({"fecha"} <= set(df.columns) or {"anio"} <= set(df.columns)):
        problemas.append(
            "sin mun_code: necesita 'fecha' (o 'anio') más una columna de región"
        )
    return problemas


def guardar_entrega(
    id_modelo: str,
    predicciones: pd.DataFrame,
    metricas: dict[str, Any],
    por_municipio: pd.DataFrame | None = None,
    carpeta: Path | None = None,
) -> Path:
    """Escribe data/gold/modelos/<id>/ con predicciones.parquet y metricas.json.

    - `predicciones`: salida con la granularidad natural del modelo (por municipio,
      o fecha/año + región si es una serie).
    - `por_municipio`: obligatorio si `predicciones` no tiene `mun_code`. Es la
      tabla (mun_code + columnas del contrato) que usa la tabla final.
    Lanza ValueError si algo no cumple el contrato.
    """
    id_modelo = id_modelo.upper()
    problemas = validar_predicciones(id_modelo, predicciones)
    if por_municipio is not None:
        problemas += [
            f"por_municipio: {p}"
            for p in validar_predicciones(id_modelo, por_municipio)
        ]
    elif "mun_code" not in predicciones.columns:
        problemas.append("falta `por_municipio` (la web filtra por municipio)")
    if problemas:
        raise ValueError(f"Entrega {id_modelo} no válida:\n- " + "\n- ".join(problemas))

    destino = (carpeta or MODELOS_DIR) / id_modelo
    destino.mkdir(parents=True, exist_ok=True)
    predicciones.to_parquet(
        destino / "predicciones.parquet", compression="zstd", index=False
    )
    if por_municipio is not None:
        por_municipio.to_parquet(
            destino / "por_municipio.parquet", compression="zstd", index=False
        )

    meta = {
        "id": id_modelo,
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "semilla": SEMILLA,
        "reparto": "60/20/20",
        **metricas,
    }
    (destino / "metricas.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False, default=_json_default),
        encoding="utf-8",
    )
    return destino


def _json_default(o: Any) -> Any:
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, (np.ndarray, pd.Index)):
        return o.tolist()
    if isinstance(o, (pd.Timestamp, datetime)):
        return o.isoformat()
    raise TypeError(f"No serializable: {type(o)}")
