"""Tests de los endpoints de entregas de modelos (/api/modelos/...).

Usan una app mínima con solo este router, así no dependen de main.py.
"""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from proyecto_3_cpd.api import entregas
from proyecto_3_cpd.core import datos

app = FastAPI()
app.include_router(entregas.router)
cliente = TestClient(app)

hay_entregas = (
    datos.GOLD_DIR / "modelos" / "C1" / "predicciones.parquet"
).exists() and (datos.GOLD_DIR / "modelos" / "A3" / "predicciones.parquet").exists()
necesita_entregas = pytest.mark.skipif(
    not hay_entregas, reason="faltan las entregas C1 y A3"
)


def test_sin_entregas_responde_vacio_y_404(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(entregas, "_carpeta", lambda: tmp_path)
    assert cliente.get("/api/modelos/entregas").json() == {"modelos": []}
    r = cliente.get("/api/modelos/A3/escenarios")
    assert r.status_code == 404 and "A3_precio_luz_escenarios" in r.json()["detail"]
    assert cliente.get("/api/modelos/C1/28079").status_code == 404


def test_c1_rechaza_codigo_mal_formado() -> None:
    assert cliente.get("/api/modelos/C1/1001").status_code == 422
    assert cliente.get("/api/modelos/C1/abcde").status_code == 422


@necesita_entregas
def test_resumen_de_entregas() -> None:
    modelos = {
        m["id"]: m for m in cliente.get("/api/modelos/entregas").json()["modelos"]
    }
    assert {"A3", "C1"} <= set(modelos)
    c1 = modelos["C1"]
    assert c1["modelo"]["test"]["mae"] < c1["linea_base"]["test"]["mae"]


@necesita_entregas
def test_escenarios_ordenados_y_coherentes() -> None:
    d = cliente.get("/api/modelos/A3/escenarios").json()
    e = d["escenarios"]
    assert e["anio"][0] == 2026 and e["anio"][-1] == 2045
    assert all(
        a <= b <= c for a, b, c in zip(e["p10"], e["p50"], e["p90"], strict=True)
    )
    assert d["historico"]["anio"][0] == 2015


@necesita_entregas
def test_alquiler_de_un_municipio_real_o_imputado() -> None:
    r = cliente.get("/api/modelos/C1/28079")  # Madrid
    assert r.status_code == 200
    j = r.json()
    assert j["alquiler_eur_m2"] > 0 and isinstance(j["es_real"], bool)
    assert cliente.get("/api/modelos/C1/99999").status_code == 404


def test_metricas_incompletas_no_rompen_la_pagina(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(entregas, "_carpeta", lambda: tmp_path)
    (tmp_path / "Z9").mkdir()
    (tmp_path / "Z9" / "metricas.json").write_text('{"id": "Z9"}', encoding="utf-8")
    m = cliente.get("/api/modelos/entregas").json()["modelos"][0]
    assert (
        m["id"] == "Z9" and m["modelo"]["test"] == {} and m["linea_base"]["test"] == {}
    )
