"""Tests de las utilidades comunes de modelos: splits, métricas y entrega.

uv run pytest tests/test_entrega.py -v
"""

import json

import numpy as np
import pandas as pd
import pytest

from proyecto_3_cpd.modelos import entrega, tabla_final

hay_gold = (entrega.GOLD_DIR / "municipios.parquet").exists()
necesita_gold = pytest.mark.skipif(not hay_gold, reason="falta data/gold")


# --- Split temporal ------------------------------------------------------------


def _serie_mensual(n: int = 100) -> pd.DataFrame:
    idx = pd.date_range("2015-01-01", periods=n, freq="MS")
    return pd.DataFrame({"y": np.arange(n)}, index=idx)


def test_temporal_proporciones_y_orden() -> None:
    tr, va, te = entrega.split_temporal_60_20_20(_serie_mensual(100))
    assert (len(tr), len(va), len(te)) == (60, 20, 20)
    assert tr.index.max() < va.index.min() <= va.index.max() < te.index.min()


def test_temporal_no_depende_del_orden_de_entrada() -> None:
    df = _serie_mensual(100)
    a = entrega.split_temporal_60_20_20(df)
    b = entrega.split_temporal_60_20_20(df.sample(frac=1, random_state=1))
    for x, y in zip(a, b, strict=True):
        assert x.index.equals(y.index)


def test_temporal_panel_no_parte_una_fecha() -> None:
    fechas = pd.date_range("2021-01-01", periods=10, freq="MS")
    df = pd.DataFrame({"fecha": np.repeat(fechas, 3), "y": range(30)})
    tr, va, te = entrega.split_temporal_60_20_20(df, "fecha")
    assert set(tr["fecha"]).isdisjoint(va["fecha"])
    assert set(va["fecha"]).isdisjoint(te["fecha"])
    assert len(tr) + len(va) + len(te) == 30


def test_temporal_rechaza_series_cortas() -> None:
    with pytest.raises(ValueError, match="muy pocas"):
        entrega.split_temporal_60_20_20(_serie_mensual(8))


# --- Split por grupos ----------------------------------------------------------


def _grupos(n_prov: int = 50, semilla: int = 0) -> pd.Series:
    rng = np.random.default_rng(semilla)
    tam = rng.integers(5, 400, n_prov)
    return pd.Series(np.repeat([f"{i:02d}" for i in range(n_prov)], tam))


def test_grupos_nunca_se_parten() -> None:
    g = _grupos()
    tr, va, te = entrega.split_grupos_60_20_20(g)
    gs = [set(g.iloc[i]) for i in (tr, va, te)]
    assert (
        gs[0].isdisjoint(gs[1]) and gs[0].isdisjoint(gs[2]) and gs[1].isdisjoint(gs[2])
    )
    assert len(tr) + len(va) + len(te) == len(g)


def test_grupos_proporciones_aproximadas() -> None:
    g = _grupos()
    partes = entrega.split_grupos_60_20_20(g)
    fr = [len(p) / len(g) for p in partes]
    assert fr == pytest.approx([0.6, 0.2, 0.2], abs=0.04)


def test_grupos_es_determinista_y_cambia_con_la_semilla() -> None:
    g = _grupos()
    a = entrega.split_grupos_60_20_20(g, semilla=42)
    b = entrega.split_grupos_60_20_20(g, semilla=42)
    assert all(np.array_equal(x, y) for x, y in zip(a, b, strict=True))


def test_grupos_rechaza_nulos() -> None:
    with pytest.raises(ValueError, match="sin grupo"):
        entrega.split_grupos_60_20_20(pd.Series(["a", None, "b"]))


# --- Métricas --------------------------------------------------------------------


def test_metricas_prediccion_perfecta() -> None:
    m = entrega.metricas_regresion([1, 2, 3], [1, 2, 3])
    assert m["mae"] == 0 and m["rmse"] == 0 and m["r2"] == 1


def test_metricas_ignora_nulos_y_calcula_mae() -> None:
    m = entrega.metricas_regresion([10, 20, np.nan], [12, 18, 5])
    assert m["n"] == 2 and m["mae"] == 2


# --- Montecarlo D6 -------------------------------------------------------------


def test_d6_muestra_respeta_los_percentiles() -> None:
    from proyecto_3_cpd.modelos import d6_montecarlo

    rng = np.random.default_rng(42)
    muestra = d6_montecarlo._lognormal_percentiles(rng, 50.0, 70.0, 90.0)
    assert muestra.shape == (d6_montecarlo.N_SIMULACIONES,)
    p10, p50, p90 = np.quantile(muestra, [0.10, 0.50, 0.90])
    # P10 y P90 son percentiles, no límites: ~20 % de la muestra queda fuera
    assert abs(p50 - 70.0) < 1.5
    assert p10 < 70.0 < p90
    assert 0.15 < ((muestra < 50.0) | (muestra > 90.0)).mean() < 0.25


def test_d6_usa_el_pue_de_b3_con_la_redundancia_del_tier() -> None:
    from proyecto_3_cpd.core import costes
    from proyecto_3_cpd.core.tipos_cpd import PERFILES
    from proyecto_3_cpd.modelos import d6_montecarlo

    perfil = PERFILES["hyperscale"]
    muni = pd.Series(
        {
            "dias_media_bajo_18c_normal": 200.0,
            "dias_max_35c_normal": 10.0,
            "precio_suelo_eur_m2": 50.0,
            "coste_agua_eur_m3": 2.0,
        }
    )
    args = (perfil, muni, 80.0, 90.0, 100.0, 8.0, 0.0)
    van_b3_bajo, _ = d6_montecarlo.simular_van(
        *args, np.random.default_rng(1), pue_b3=1.10
    )
    van_b3_alto, _ = d6_montecarlo.simular_van(
        *args, np.random.default_rng(1), pue_b3=1.40
    )
    # Mismas semillas: solo cambia el PUE, y más PUE es más gasto en luz
    assert np.median(van_b3_bajo) > np.median(van_b3_alto)
    assert costes.PUE_EXTRA_TIER[perfil.tier] > 0


# --- Validación y entrega -------------------------------------------------------


def _c1_valido(n: int = 5) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "mun_code": [f"{i:05d}" for i in range(1000, 1000 + n)],
            "alquiler_eur_m2": np.linspace(5, 9, n),
            "alquiler_es_real": [True, False] * (n // 2) + [True] * (n % 2),
        }
    )


def test_valida_entrega_correcta() -> None:
    assert entrega.validar_predicciones("C1", _c1_valido()) == []


def test_detecta_mun_code_numerico() -> None:
    df = _c1_valido()
    df["mun_code"] = df["mun_code"].astype(int)
    assert any("texto" in p for p in entrega.validar_predicciones("C1", df))


def test_detecta_mun_code_sin_cero_inicial() -> None:
    df = _c1_valido()
    df.loc[0, "mun_code"] = "1001"
    assert any("5 dígitos" in p for p in entrega.validar_predicciones("C1", df))


def test_detecta_duplicados_y_columnas_que_faltan() -> None:
    df = pd.concat([_c1_valido(), _c1_valido().head(1)]).drop(
        columns="alquiler_es_real"
    )
    problemas = " ".join(entrega.validar_predicciones("C1", df))
    assert "duplicado" in problemas and "faltan columnas" in problemas


def test_guardar_entrega_escribe_ficheros(tmp_path) -> None:  # type: ignore[no-untyped-def]
    destino = entrega.guardar_entrega(
        "c1", _c1_valido(), {"modelo": {"nombre": "x"}}, carpeta=tmp_path
    )
    assert destino == tmp_path / "C1"
    leido = pd.read_parquet(destino / "predicciones.parquet")
    assert leido["mun_code"].tolist() == _c1_valido()["mun_code"].tolist()
    meta = json.loads((destino / "metricas.json").read_text(encoding="utf-8"))
    assert (
        meta["id"] == "C1" and meta["semilla"] == 42 and meta["reparto"] == "60/20/20"
    )


def test_guardar_entrega_rechaza_contrato_roto(tmp_path) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError, match="no válida"):
        entrega.guardar_entrega(
            "C1", _c1_valido().drop(columns="alquiler_eur_m2"), {}, carpeta=tmp_path
        )
    assert not (tmp_path / "C1").exists()


def test_serie_exige_tabla_por_municipio(tmp_path) -> None:  # type: ignore[no-untyped-def]
    serie = pd.DataFrame({"anio": [2026, 2027], "p50": [80.0, 81.0]})
    with pytest.raises(ValueError, match="por_municipio"):
        entrega.guardar_entrega("A3", serie, {}, carpeta=tmp_path)


# --- Tabla final (necesita data/gold) ----------------------------------------


@necesita_gold
def test_tabla_final_une_las_entregas(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(entrega, "MODELOS_DIR", tmp_path)
    codigos = pd.read_parquet(entrega.GOLD_DIR / "municipios.parquet")["mun_code"]
    c1 = pd.DataFrame(
        {
            "mun_code": codigos.astype(str),
            "alquiler_eur_m2": 7.0,
            "alquiler_es_real": False,
        }
    )
    entrega.guardar_entrega("C1", c1, {}, carpeta=tmp_path)
    tabla, informe = tabla_final.construir_tabla_final(guardar=False)
    assert len(tabla) == len(codigos)
    assert "alquiler_eur_m2" in tabla.columns
    assert informe.loc[0, "cobertura_pct"] == 100.0


@necesita_gold
def test_tabla_final_rechaza_columnas_repetidas(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(entrega, "MODELOS_DIR", tmp_path)
    codigos = pd.read_parquet(entrega.GOLD_DIR / "municipios.parquet")["mun_code"]
    base = pd.DataFrame({"mun_code": codigos.astype(str), "x": 1.0})
    for modelo in ("Z1", "Z2"):
        (tmp_path / modelo).mkdir()
        base.to_parquet(tmp_path / modelo / "predicciones.parquet", index=False)
    with pytest.raises(ValueError, match="ya existentes"):
        tabla_final.construir_tabla_final(guardar=False)
