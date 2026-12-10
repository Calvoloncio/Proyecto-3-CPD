"""Tests del modelo A4 con datos sintéticos (no necesitan data/)."""

import numpy as np
import pandas as pd
import pytest

from proyecto_3_cpd.modelos import a4_precio_industrial as a4


def _panel(a: float = 30.0, b1: float = 0.6, b2: float = 0.3) -> pd.DataFrame:
    """Dos bandas, 20 semestres, precio = a + b1·spot + b2·spot_ant exacto."""
    rng = np.random.default_rng(0)
    spot = rng.uniform(30, 150, 21)
    periodos = [f"{2015 + i // 2}-S{i % 2 + 1}" for i in range(21)]
    filas = []
    for banda, extra in [("MWH_GE150000", 0.0), ("MWH2000-19999", 25.0)]:
        for i in range(1, 21):
            filas.append(
                {
                    "periodo": periodos[i],
                    "banda": banda,
                    "spot": spot[i],
                    "spot_ant": spot[i - 1],
                    "precio": a + extra + b1 * spot[i] + b2 * spot[i - 1],
                }
            )
    return pd.DataFrame(filas)


def test_regresion_con_retardo_recupera_los_coeficientes() -> None:
    d = _panel()
    p = a4.ajustar(d, "lineal_retardo")
    assert p["MWH_GE150000"]["a"] == pytest.approx(30.0)
    assert p["MWH_GE150000"]["b_spot"] == pytest.approx(0.6)
    assert p["MWH_GE150000"]["b_spot_ant"] == pytest.approx(0.3)
    # Cada banda tiene su propia parte fija
    assert p["MWH2000-19999"]["a"] == pytest.approx(55.0)
    np.testing.assert_allclose(a4.predecir(p, d, "lineal_retardo"), d["precio"])


def test_lineas_base() -> None:
    d = _panel()
    ult = d[d["periodo"] == d["periodo"].max()].set_index("banda")
    p = a4.ajustar(d, "ingenuo")
    assert p["MWH_GE150000"]["precio"] == pytest.approx(
        ult.loc["MWH_GE150000", "precio"]
    )
    f = a4.ajustar(d, "factor_fijo")["MWH_GE150000"]["factor"]
    fila = ult.loc["MWH_GE150000"]
    assert f == pytest.approx(fila["precio"] / fila["spot"])


def test_precio_largo_plazo_y_factor_variable() -> None:
    p = {"a": 30.0, "b_spot": 0.6, "b_spot_ant": 0.3}
    # A largo plazo el spot anterior es igual al actual: 30 + 0,9·spot
    assert a4.precio_largo_plazo(p, 100.0) == pytest.approx(120.0)
    # La parte fija pesa más con el spot barato: el factor baja al subir el spot
    assert (
        a4.precio_largo_plazo(p, 40.0) / 40.0 > a4.precio_largo_plazo(p, 160.0) / 160.0
    )


def test_escenarios_por_banda_y_escenario() -> None:
    params = {"MWH_GE150000": {"a": 30.0, "b_spot": 0.9}}
    anual = pd.DataFrame(
        {
            "anio": [2026, 2027],
            "precio_luz_eur_mwh_p10": [40.0, 40.0],
            "precio_luz_eur_mwh_p50": [60.0, 60.0],
            "precio_luz_eur_mwh_p90": [120.0, 120.0],
        }
    )
    esc = a4.escenarios(params, anual)
    assert len(esc) == 2
    assert esc["precio_industrial_eur_mwh_p50"].iloc[0] == pytest.approx(84.0)
    assert esc["factor_precio_industrial_p50"].iloc[0] == pytest.approx(1.4)
    # El escenario alto encarece el precio pero reduce el factor
    fila = esc.iloc[0]
    assert fila["precio_industrial_eur_mwh_p90"] > fila["precio_industrial_eur_mwh_p10"]
    assert fila["factor_precio_industrial_p90"] < fila["factor_precio_industrial_p10"]
