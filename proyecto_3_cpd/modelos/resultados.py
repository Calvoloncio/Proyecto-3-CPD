"""Lee los resultados guardados de los modelos (data/gold/modelos/<id>/).

Sirve a la página «Modelos y datos» para revisar cada modelo entrenado sin
volver a entrenarlo.
"""

from __future__ import annotations

import json
from typing import Any, cast

import pandas as pd

from proyecto_3_cpd.core import datos


def _num(x: object) -> float:
    return float(cast(Any, x))


def _metricas(id_: str) -> dict[str, Any] | None:
    ruta = datos.GOLD_DIR / "modelos" / id_ / "metricas.json"
    if not ruta.exists():
        return None
    return cast(dict[str, Any], json.loads(ruta.read_text(encoding="utf-8")))


def _a3_cortes() -> list[dict[str, Any]]:
    ruta = datos.GOLD_DIR / "modelos" / "A3" / "backtest.parquet"
    if not ruta.exists():
        return []
    bt = pd.read_parquet(ruta).sort_values(["horizonte_anios", "anio"])
    return [
        {
            "horizonte": int(_num(r.horizonte_anios)),
            "anio": int(_num(r.anio)),
            "real": round(_num(r.real), 1),
            "p10": round(_num(r.p10), 1),
            "p50": round(_num(r.p50), 1),
            "p90": round(_num(r.p90), 1),
            "ingenuo": round(_num(r.ingenuo_ultimo_anio), 1),
            "media_3a": round(_num(r.ingenuo_media_3a), 1),
            "dentro": bool(r.dentro_p10_p90),
        }
        for r in bt.itertuples()
    ]


def resultados() -> dict[str, Any]:
    """Métricas de los modelos entrenados en este equipo (faltan los no entrenados)."""
    out: dict[str, Any] = {}
    a1 = _metricas("A1")
    if a1 is not None:
        out["A1"] = a1
    a3 = _metricas("A3")
    if a3 is not None:
        out["A3"] = {**a3, "cortes": _a3_cortes()}
    a4 = _metricas("A4")
    if a4 is not None:
        out["A4"] = a4
    return out
