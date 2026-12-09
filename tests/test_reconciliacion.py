"""Reconciliación de la previsión de España con la suma de comunidades (A1)."""

import numpy as np
import pandas as pd
import pytest

from proyecto_3_cpd.modelos.a1_demanda import ESPANA, reconciliar


@pytest.fixture
def base() -> pd.DataFrame:
    fechas = pd.date_range("2026-01-01", periods=3, freq="MS")
    df = pd.DataFrame(
        {
            ESPANA: [110.0, 120.0, 90.0],
            "A": [60.0, 70.0, 50.0],
            "B": [40.0, 40.0, 30.0],
        },
        index=fechas,
    )
    df.columns.name = "ccaa"
    return df


VARIANZAS = pd.Series({ESPANA: 1.0, "A": 4.0, "B": 9.0})


@pytest.mark.parametrize("metodo", ["ascendente", "proporcional", "wls"])
def test_reconciliada_suma(base: pd.DataFrame, metodo: str) -> None:
    rec = reconciliar(base, metodo, VARIANZAS)
    np.testing.assert_allclose(rec[ESPANA], rec[["A", "B"]].sum(axis=1))
    assert list(rec.columns) == list(base.columns)
    assert rec.columns.name == "ccaa"


def test_ascendente_no_toca_comunidades(base: pd.DataFrame) -> None:
    rec = reconciliar(base, "ascendente")
    pd.testing.assert_frame_equal(rec[["A", "B"]], base[["A", "B"]])


def test_proporcional_respeta_espana(base: pd.DataFrame) -> None:
    rec = reconciliar(base, "proporcional")
    np.testing.assert_allclose(rec[ESPANA], base[ESPANA])


def test_wls_mueve_mas_la_serie_peor_predicha(base: pd.DataFrame) -> None:
    rec = reconciliar(base, "wls", VARIANZAS)
    cambio = (rec - base).abs().iloc[0]
    assert cambio["B"] > cambio["A"] > cambio[ESPANA]


def test_coherente_no_cambia(base: pd.DataFrame) -> None:
    coherente = base.copy()
    coherente[ESPANA] = coherente[["A", "B"]].sum(axis=1)
    for metodo in ("ascendente", "proporcional", "wls"):
        rec = reconciliar(coherente, metodo, VARIANZAS)
        np.testing.assert_allclose(rec.to_numpy(), coherente.to_numpy())
