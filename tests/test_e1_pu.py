"""Tests del modelo E1 (Random Forest PU). Los sintéticos no necesitan data/."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from proyecto_3_cpd.api.main import app
from proyecto_3_cpd.modelos import e1_pu, entrega


def test_auc_y_top() -> None:
    nota = np.array([0.9, 0.8, 0.3, 0.2, 0.1])
    positivo = np.array([True, True, False, False, False])
    assert e1_pu.auc(nota, positivo) == 1.0
    assert e1_pu.auc(-nota, positivo) == 0.0
    assert e1_pu.en_top(nota, positivo, 0.4) == 100.0
    assert e1_pu.en_top(nota, positivo, 0.2) == 50.0


def test_pu_bagging_encuentra_positivos_ocultos() -> None:
    """Positivos reales: 'a' > 1. Solo la mitad están etiquetados; el modelo debe
    dar más nota a los positivos ocultos que a los negativos de verdad."""
    rng = np.random.default_rng(0)
    n = 600
    x = pd.DataFrame({"a": rng.normal(size=n), "ruido": rng.normal(size=n)})
    real = (x["a"] > 1).to_numpy()
    positivo = real & (rng.random(n) < 0.5)
    oob, prueba, bosques = e1_pu.pu_bagging(
        x, positivo, rondas=10, x_prueba=x, ratio_sin_etiqueta=3
    )
    assert len(bosques) == 10
    assert prueba is not None and prueba.shape == (n,)
    assert np.isnan(oob[positivo]).all()  # los positivos siempre se entrenan
    u = ~positivo
    assert e1_pu.auc(oob[u], real[u]) > 0.85


def test_contrato_e1(tmp_path: Path) -> None:
    pred = pd.DataFrame({"mun_code": ["01001", "01002"], "prob_cpd_pu": [0.1, 0.9]})
    destino = entrega.guardar_entrega("E1", pred, {"nombre": "x"}, carpeta=tmp_path)
    assert (destino / "metricas.json").exists()
    with pytest.raises(ValueError, match="prob_cpd_pu"):
        entrega.guardar_entrega(
            "E1", pred.drop(columns="prob_cpd_pu"), {}, carpeta=tmp_path
        )


HAY_E1 = (entrega.MODELOS_DIR / "E1" / "predicciones.parquet").exists()


@pytest.mark.skipif(not HAY_E1, reason="falta data/gold/modelos/E1")
def test_api_e1() -> None:
    cliente = TestClient(app)
    r = cliente.get("/api/modelos/E1/resumen").json()
    assert r["importancia_shap"] and r["modelo"]["test"]["roc_auc"] > 0.5
    madrid = cliente.get("/api/modelos/E1/28079").json()
    assert madrid["n_cpd_existentes"] > 0 and len(madrid["razones"]) == 3
    assert cliente.get("/api/modelos/E1/123").status_code == 422
    ids = {m["id"] for m in cliente.get("/api/modelos/entregas").json()["modelos"]}
    assert "E1" in ids
