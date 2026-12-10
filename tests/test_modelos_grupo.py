"""Integración de los modelos del grupo en el motor (core/modelos_grupo.py)."""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np
import pandas as pd
import pytest

from proyecto_3_cpd.core import costes, datos, modelos_grupo, recomendador
from proyecto_3_cpd.core.tipos_cpd import PERFILES, obtener_perfil

MADRID = "28079"

# La capa Oro (municipios.parquet) no está en el repo: sin ella estos tests se saltan,
# igual que los de test_core.py (en GitHub Actions solo están las entregas de modelos)
pytestmark = pytest.mark.skipif(
    not (datos.GOLD_DIR / "municipios.parquet").exists(),
    reason="falta data/gold/municipios.parquet (ejecuta la ETL)",
)


@pytest.fixture(autouse=True)
def _cache_limpia() -> Iterator[None]:
    modelos_grupo.limpiar_cache()
    yield
    modelos_grupo.limpiar_cache()


def test_sin_modelos_el_motor_no_cambia() -> None:
    perfil = PERFILES["hyperscale"]
    m = datos.municipios()
    base = costes.calcular(perfil, m)
    sin = costes.calcular(perfil, m, usar_modelos=False)
    pd.testing.assert_series_equal(base.van_eur, sin.van_eur)
    assert base.fuente_pue == "fórmula" and base.fuente_precio == "Eurostat"


def test_con_modelos_usa_b3_y_a3_por_a4() -> None:
    perfil = PERFILES["hyperscale"]
    m = datos.municipios()
    c = costes.calcular(perfil, m, usar_modelos=True)
    assert c.fuente_pue == "B3" and c.fuente_precio == "A3 × A4"
    b3 = modelos_grupo.pue_b3(perfil, m)
    assert b3 is not None
    extra = costes.PUE_EXTRA_TIER[perfil.tier]
    np.testing.assert_allclose(c.pue, (b3 + extra).fillna(c.pue), atol=1e-9)
    # A4 para un CPD de >= 150 GWh/año: media 2026-2045 del escenario central
    assert 0.05 < c.precio_kwh < 0.15


def test_el_escenario_de_temperatura_sigue_funcionando_con_b3() -> None:
    perfil = PERFILES["hyperscale"]
    m = datos.municipios()
    hoy = costes.calcular(perfil, m, usar_modelos=True)
    calor = costes.calcular(perfil, m, incremento_temp_c=2, usar_modelos=True)
    assert (calor.pue >= hoy.pue - 1e-12).all()
    assert calor.pue.mean() > hoy.pue.mean()


def test_inmersion_se_queda_con_la_formula() -> None:
    perfil = PERFILES["campus_ia"]  # refrigeración por inmersión: B3 no la cubre
    c = costes.calcular(perfil, datos.municipios(), usar_modelos=True)
    assert c.fuente_pue == "fórmula"


def test_sin_entrega_se_usa_el_valor_base(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(modelos_grupo, "_leer", lambda *_: None)
    monkeypatch.setattr(modelos_grupo, "_precio_bandas", lambda: None)
    perfil = PERFILES["hyperscale"]
    m = datos.municipios()
    base = costes.calcular(perfil, m)
    con = costes.calcular(perfil, m, usar_modelos=True)
    pd.testing.assert_series_equal(base.van_eur, con.van_eur)
    assert con.fuente_pue == "fórmula" and con.fuente_precio == "Eurostat"


def test_precio_por_debajo_de_las_bandas_de_a4_es_none() -> None:
    assert modelos_grupo.precio_luz_eur_kwh(100.0) is None
    assert modelos_grupo.precio_luz_eur_kwh(400_000.0) is not None


def test_c1_y_b1_no_tocan_la_tabla_original() -> None:
    original = datos.municipios().copy()
    con = modelos_grupo.municipios(True)
    pd.testing.assert_frame_equal(datos.municipios(), original)
    cambiados = con["alquiler_nivel"] == modelos_grupo.NIVEL_ALQUILER_C1
    assert cambiados.sum() > 0
    # Solo cambia el alquiler donde no había dato del propio municipio
    assert (original.loc[cambiados, "alquiler_nivel"] != "municipio").all()
    assert con["riesgo_sequia_score"].between(0, 5).all()


def test_ficha_compara_motor_base_y_con_modelos() -> None:
    f = recomendador.ficha(MADRID, PERFILES["hyperscale"])
    mod = f["modelos"]
    assert isinstance(mod, dict) and mod["activos"] is True
    claves = {fila["clave"] for fila in mod["comparacion"]}
    assert {"pue", "precio_luz_eur_mwh", "van_eur", "puntuacion"} <= claves
    for k in ("d6", "e1", "b1", "b3", "c1", "a1"):
        assert k in mod, k
    assert mod["d6"]["aplica"] is True
    assert mod["e1"]["razones"][0]["etiqueta"]


def test_ficha_con_modelos_apagados_sigue_comparando() -> None:
    perfil = obtener_perfil("colocation")
    esc = recomendador.Escenario(usar_modelos=False)
    f = recomendador.ficha(MADRID, perfil, esc)
    assert f["costes"]["fuente_pue"] == "fórmula"  # type: ignore[index]
    pue = next(x for x in f["modelos"]["comparacion"] if x["clave"] == "pue")  # type: ignore[index]
    assert pue["base"] != pue["con_modelos"]
    assert f["modelos"]["d6"]["aplica"] is False  # type: ignore[index]


def test_ranking_con_y_sin_modelos() -> None:
    perfil = PERFILES["hyperscale"]
    con = recomendador.evaluar(perfil)
    sin = recomendador.evaluar(
        perfil, escenario=recomendador.Escenario(usar_modelos=False)
    )
    assert len(con) == len(sin)
    assert con["pue"].mean() < sin["pue"].mean()  # B3: CPD moderno, más eficiente


def test_escenarios_del_simulador() -> None:
    p = modelos_grupo.escenarios_precio()
    clima = modelos_grupo.calentamiento_b3()
    assert p is not None and p["bajo"] < 1 < p["alto"]
    assert clima is not None and 0 < clima["vida_util"] < clima["anio_2050"]
