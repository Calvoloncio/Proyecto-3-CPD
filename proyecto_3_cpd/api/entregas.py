"""Entregas de los modelos del grupo (data/gold/modelos/<ID>/) para la web.

Módulo independiente: se activa con `app.include_router(entregas.router)` en main.py.
Si no hay entregas, los endpoints responden vacío o 404 con un mensaje claro.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import APIRouter, HTTPException

from proyecto_3_cpd.core import datos

router = APIRouter(prefix="/api/modelos", tags=["modelos"])

CAMPOS_RESUMEN = (
    "id",
    "nombre",
    "filtro_web",
    "tipo_validacion",
    "fecha_entrenamiento",
    "n",
    "linea_base",
    "modelo",
    "modelo_escenarios",
    "notas",
)


def _carpeta() -> Path:
    return datos.GOLD_DIR / "modelos"


def _falta(id_modelo: str, notebook: str) -> HTTPException:
    return HTTPException(
        404,
        f"Falta data/gold/modelos/{id_modelo}. "
        f"Ejecuta notebooks/{notebook} para generarlo.",
    )


@router.get("/entregas")
def entregas() -> dict[str, Any]:
    """Resumen (métricas, línea base, validación) de cada modelo entregado."""
    modelos: list[dict[str, Any]] = []
    for fichero in sorted(_carpeta().glob("*/metricas.json")):
        meta = json.loads(fichero.read_text(encoding="utf-8"))
        resumen = {campo: meta.get(campo) for campo in CAMPOS_RESUMEN}
        # Un metricas.json incompleto no debe romper la página: se rellenan huecos.
        resumen["id"] = resumen["id"] or fichero.parent.name
        resumen["nombre"] = resumen["nombre"] or fichero.parent.name
        for clave in ("modelo", "linea_base"):
            resumen[clave] = {"nombre": "—", "test": {}, **(resumen[clave] or {})}
        modelos.append(resumen)
    return {"modelos": modelos}


@router.get("/A3/escenarios")
def escenarios_precio() -> dict[str, Any]:
    """Escenarios bajo/medio/alto del precio de la luz (A3) junto al histórico anual."""
    fichero = _carpeta() / "A3" / "predicciones.parquet"
    if not fichero.exists():
        raise _falta("A3", "A3_precio_luz_escenarios.ipynb")
    esc = pd.read_parquet(fichero).sort_values("anio")
    try:
        spot = datos.tabla_plata("03_energia/precio_spot_mensual")
    except datos.DatosNoEncontrados as exc:
        raise HTTPException(
            404,
            "Falta data/silver/03_energia/precio_spot_mensual.parquet. "
            "Ejecuta python -m etl.build_gold.",
        ) from exc
    spot["anio"] = pd.to_datetime(spot["fecha"]).dt.year
    hist = spot.groupby("anio")["precio_medio_eur_mwh"].mean().round(2)
    return {
        "historico": {"anio": hist.index.tolist(), "valor": hist.tolist()},
        "escenarios": {
            "anio": esc["anio"].tolist(),
            "p10": esc["precio_luz_eur_mwh_p10"].tolist(),
            "p50": esc["precio_luz_eur_mwh_p50"].tolist(),
            "p90": esc["precio_luz_eur_mwh_p90"].tolist(),
        },
    }


@router.get("/C1/{mun_code}")
def alquiler_municipio(mun_code: str) -> dict[str, Any]:
    """Alquiler €/m² de un municipio (C1): dato real o imputado por el modelo."""
    if not re.fullmatch(r"\d{5}", mun_code):
        raise HTTPException(422, "mun_code debe tener 5 dígitos, p. ej. '28079'.")
    fichero = _carpeta() / "C1" / "predicciones.parquet"
    if not fichero.exists():
        raise _falta("C1", "C1_alquiler.ipynb")
    df = pd.read_parquet(fichero)
    fila = df[df["mun_code"] == mun_code]
    if fila.empty:
        raise HTTPException(404, f"El municipio {mun_code} no está en la entrega C1.")
    r = fila.iloc[0]
    return {
        "mun_code": mun_code,
        "alquiler_eur_m2": float(r["alquiler_eur_m2"]),
        "es_real": bool(r["alquiler_es_real"]),
        "error_log_sd": float(r["alquiler_error_log_sd"])
        if "alquiler_error_log_sd" in df.columns
        else None,
    }
