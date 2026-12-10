"""Tests del modelo B3 (PUE futuro). Los sintéticos no necesitan data/."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from proyecto_3_cpd.modelos import b3_pue, entrega


def test_pue_frio_seco_es_el_minimo() -> None:
    t = np.array([5.0, 10.0])
    td = np.array([0.0, 2.0])
    pue, libre = b3_pue.pue_horario(t, td, "aire")
    minimo = 1 + b3_pue.PERDIDAS_FIJAS + b3_pue.VENTILADORES
    assert np.allclose(pue, minimo)
    assert libre.all()


def test_calor_y_humedad_suben_el_pue() -> None:
    td = np.array([5.0, 5.0])
    pue, _ = b3_pue.pue_horario(np.array([20.0, 35.0]), td, "aire")
    assert pue[1] > pue[0] > 1.11
    # mismo calor suave, pero muy húmedo: sin free cooling
    _, libre_humedo = b3_pue.pue_horario(np.array([17.0]), np.array([16.0]), "aire")
    assert not libre_humedo[0]


def test_evaporativa_mejor_que_aire_en_clima_seco() -> None:
    t, td = np.array([30.0]), np.array([5.0])
    aire, _ = b3_pue.pue_horario(t, td, "aire")
    evap, _ = b3_pue.pue_horario(t, td, "evap")
    assert evap[0] < aire[0]
    with pytest.raises(ValueError):
        b3_pue.pue_horario(t, td, "otro")


def test_psicrometria() -> None:
    t = np.array([20.0])
    assert abs(b3_pue.bulbo_humedo(t, np.array([99.0]))[0] - 20.0) < 0.5
    assert b3_pue.bulbo_humedo(t, np.array([30.0]))[0] < 13
    td = b3_pue.rocio(t, np.array([50.0]))
    assert abs(b3_pue.humedad_relativa(t, td)[0] - 50.0) < 0.1
    assert b3_pue.cop(np.array([-10.0, 100.0])).tolist() == [6.0, 2.0]


def test_tendencia_recupera_la_pendiente() -> None:
    anios = np.arange(1990, 2026, dtype=float)
    temp = 15 + 0.04 * (anios - 1990)
    pend, _ = b3_pue.ajustar(anios, temp, "tendencia")
    assert abs(pend - 0.04) < 1e-9
    pend15, _ = b3_pue.ajustar(anios, temp, "tendencia_15")
    assert abs(pend15 - 0.04) < 1e-9
    pend0, media = b3_pue.ajustar(anios, temp, "ingenuo")
    assert pend0 == 0.0 and media == pytest.approx(float(temp.mean()))


def test_horas_respeta_maxima_y_minima() -> None:
    dia = pd.DataFrame(
        {
            "temp_media_c": [20.0],
            "temp_max_c": [28.0],
            "temp_min_c": [12.0],
            "humedad_relativa_pct": [50.0],
        }
    )
    t, td = b3_pue.horas(dia)
    assert t.shape == (1, 24)
    assert t.max() == pytest.approx(28.0) and t.min() == pytest.approx(12.0)
    assert (td <= t).all()


def test_contrato_b3(tmp_path: Path) -> None:
    pred = pd.DataFrame(
        {"mun_code": ["01001"], "pue_estimado": [1.2], "dias_free_cooling": [250.0]}
    )
    assert (entrega.guardar_entrega("B3", pred, {}, carpeta=tmp_path)).exists()
    with pytest.raises(ValueError, match="dias_free_cooling"):
        entrega.guardar_entrega(
            "B3", pred.drop(columns="dias_free_cooling"), {}, carpeta=tmp_path
        )


HAY_B3 = (entrega.MODELOS_DIR / "B3" / "predicciones.parquet").exists()


@pytest.mark.skipif(not HAY_B3, reason="falta data/gold/modelos/B3")
def test_entrega_b3_razonable() -> None:
    p = pd.read_parquet(entrega.MODELOS_DIR / "B3" / "predicciones.parquet")
    assert p["mun_code"].is_unique and len(p) > 8000
    assert p["pue_estimado"].between(1.05, 1.6).all()
    assert p["dias_free_cooling"].between(0, 365).all()
    assert (p["pue_aire_2050"] >= p["pue_aire_actual"] - 1e-9).all()


@pytest.mark.skipif(not HAY_B3, reason="falta data/gold/modelos/B3")
def test_metricas_b3_en_formato_comun() -> None:
    """La tarjeta de la web lee modelo/linea_base.test.mae y tipo_validacion."""
    m = json.loads((entrega.MODELOS_DIR / "B3" / "metricas.json").read_text("utf-8"))
    assert m["tipo_validacion"] and m["filtro_web"]
    assert m["modelo"]["test"]["mae"] < m["linea_base"]["test"]["mae"]
    assert isinstance(m["notas"], list)
