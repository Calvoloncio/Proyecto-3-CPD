"""Tests del modelo B1 (sequía y embalses). Los sintéticos no necesitan data/."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from proyecto_3_cpd.modelos import b1_sequia, entrega


def _serie_estacional(anios: int = 20) -> pd.Series:
    fechas = pd.date_range("2000-01-01", periods=12 * anios, freq="MS")
    valores = 60 + 20 * np.sin(2 * np.pi * np.arange(len(fechas)) / 12)
    return pd.Series(valores, index=fechas)


def test_ingenuo_repite_el_ultimo_anio() -> None:
    s = _serie_estacional()
    pred = b1_sequia.prever(s, "ingenuo", pasos=24)
    assert np.allclose(pred, np.resize(s.to_numpy()[-12:], 24))


def test_origen_movil_sin_error_en_serie_perfecta() -> None:
    s = _serie_estacional()
    d = b1_sequia.origen_movil(
        s, pd.Timestamp("2012-01-01"), pd.Timestamp("2016-01-01"), "ingenuo"
    )
    assert d["origen"].nunique() == 4 and len(d) == 48
    assert np.allclose(d["real"], d["pred"])


def test_spi_es_normal_estandar() -> None:
    rng = np.random.default_rng(0)
    fechas = pd.date_range("1990-01-01", "2025-12-01", freq="MS")
    lluvia = pd.Series(rng.gamma(4.0, 120.0, len(fechas)), index=fechas)
    s = b1_sequia.spi(lluvia)
    anios = pd.DatetimeIndex(s.index).year
    ref = s[(anios >= 1991) & (anios <= 2020)]
    assert abs(ref.mean()) < 0.15 and abs(ref.std() - 1) < 0.15


def test_indice_reparte_el_peso_sin_cuenca() -> None:
    d = pd.DataFrame(
        {
            "prob_reservas_bajo_40": [1.0, np.nan],
            "pct_meses_bajo_40_desde_1990": [100.0, np.nan],
            "pct_meses_sequia_severa": [15.0, 15.0],
            "estres_hidrico_score": [5.0, 5.0],
        }
    )
    assert b1_sequia.indice_riesgo(d).tolist() == [100.0, 100.0]
    d.loc[0, "estres_hidrico_score"] = 0.0
    assert b1_sequia.indice_riesgo(d).iloc[0] == 70.0


def test_contrato_b1(tmp_path: Path) -> None:
    pred = pd.DataFrame({"mun_code": ["01001", "01002"], "prob_sequia": [0.1, 0.5]})
    assert (entrega.guardar_entrega("B1", pred, {}, carpeta=tmp_path)).exists()
    with pytest.raises(ValueError, match="prob_sequia"):
        entrega.guardar_entrega(
            "B1", pred.drop(columns="prob_sequia"), {}, carpeta=tmp_path
        )


HAY_B1 = (entrega.MODELOS_DIR / "B1" / "predicciones.parquet").exists()


@pytest.mark.skipif(not HAY_B1, reason="falta data/gold/modelos/B1")
def test_entrega_b1_razonable() -> None:
    p = pd.read_parquet(entrega.MODELOS_DIR / "B1" / "predicciones.parquet")
    assert p["mun_code"].is_unique and len(p) > 8000
    assert p["prob_sequia"].between(0, 1).all()
    assert p["riesgo_hidrico"].between(0, 100).all()
    assert set(p["prob_sequia_fuente"]) <= {"reservas_cuenca", "spi_climatologico"}


@pytest.mark.skipif(not HAY_B1, reason="falta data/gold/modelos/B1")
def test_metricas_b1_en_formato_comun() -> None:
    """La tarjeta de la web lee modelo/linea_base.test.mae y tipo_validacion."""
    m = json.loads((entrega.MODELOS_DIR / "B1" / "metricas.json").read_text("utf-8"))
    assert m["tipo_validacion"] and m["filtro_web"]
    assert m["modelo"]["test"]["mae"] < m["linea_base"]["test"]["mae"]
    assert isinstance(m["notas"], list)
