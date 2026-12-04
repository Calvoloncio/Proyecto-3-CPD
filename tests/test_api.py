"""Tests de la API (necesitan data/gold y data/silver; se saltan si no están)."""

import pytest
from fastapi.testclient import TestClient

from proyecto_3_cpd.api.main import app, limpiar
from proyecto_3_cpd.core import datos

pytestmark = pytest.mark.skipif(
    not (datos.GOLD_DIR / "municipios.parquet").exists(),
    reason="falta data/gold (ejecuta la ETL)",
)

cliente = TestClient(app)


def test_limpiar_nan_e_infinito() -> None:
    assert limpiar({"a": float("nan"), "b": [float("inf"), 1.0]}) == {
        "a": None,
        "b": [None, 1.0],
    }


def test_salud() -> None:
    r = cliente.get("/api/salud")
    assert r.status_code == 200 and r.json()["municipios"] > 8000


def test_tipos_cpd() -> None:
    tipos = cliente.get("/api/tipos-cpd").json()["tipos"]
    assert {t["clave"] for t in tipos} >= {"edge", "hyperscale"}


def test_evaluar_por_defecto() -> None:
    r = cliente.post("/api/evaluar", json={"tipo": "colocation", "limite": 5})
    assert r.status_code == 200
    j = r.json()
    assert len(j["ranking"]) == 5
    assert len(j["mapa"]["mun_code"]) == j["resumen"]["evaluados"]


def test_evaluar_con_filtros_y_cambios() -> None:
    cuerpo = {
        "tipo": "hyperscale",
        "cambios": {"potencia_ti_mw": 80, "refrigeracion": "inmersion"},
        "filtros": {"provincias": ["15"], "retorno_max_anios": 12},
        "escenario": {"factor_precio_luz": 1.2},
    }
    j = cliente.post("/api/evaluar", json=cuerpo).json()
    assert j["perfil"]["potencia_ti_mw"] == 80
    assert all(f["mun_code"].startswith("15") for f in j["ranking"])


def test_tipo_no_valido() -> None:
    assert cliente.post("/api/evaluar", json={"tipo": "xx"}).status_code == 422


def test_ficha_y_404() -> None:
    assert cliente.post("/api/ficha", json={"mun_code": "28079"}).status_code == 200
    assert cliente.post("/api/ficha", json={"mun_code": "99999"}).status_code == 404


def test_buscar_sin_acentos() -> None:
    res = cliente.get("/api/buscar", params={"q": "aviles"}).json()["resultados"]
    assert res and res[0]["mun_name"].startswith("Avilés")


def test_capas() -> None:
    for c in cliente.get("/api/capas").json()["capas"]:
        j = cliente.get(f"/api/capas/{c['nombre']}").json()
        assert j["n"] > 0 and {"lat", "lon"} <= set(j["puntos"][0])


def test_movilidad() -> None:
    j = cliente.get("/api/movilidad/28079").json()
    assert j["origenes"] and j["origenes"][0]["personas"] > 0


def test_series() -> None:
    p = cliente.get("/api/series/precio").json()
    assert len(p["fecha"]) == len(p["medio"]) > 100
    d = cliente.get("/api/series/demanda").json()
    assert len(d["fecha"]) > 100


def test_demanda_sin_doble_conteo() -> None:
    espana = cliente.get("/api/series/demanda").json()
    madrid = cliente.get(
        "/api/series/demanda", params={"ccaa": "Comunidad de Madrid"}
    ).json()
    # España ronda 20-25 TWh/mes; si se sumara 'Peninsular' saldría el doble
    assert 15e6 < espana["demanda_mwh"][-1] < 30e6
    assert madrid["demanda_mwh"][-1] < espana["demanda_mwh"][-1]


def test_previsiones() -> None:
    d = cliente.get("/api/previsiones/demanda").json()
    assert len(d["prevision"]["fecha"]) == 120
    assert all(
        lo <= v <= hi
        for lo, v, hi in zip(
            d["prevision"]["inferior"],
            d["prevision"]["valor"],
            d["prevision"]["superior"],
            strict=True,
        )
    )
    p = cliente.get("/api/previsiones/precio").json()
    assert len(p["backtest"]["pliegues"]) == 3
    assert p["backtest"]["mae_modelo"] < p["backtest"]["mae_ingenuo"]


def test_ciudades_para_rotular() -> None:
    c = cliente.get("/api/ciudades").json()["ciudades"]
    assert c[0]["mun_name"] == "Madrid" and all(x["poblacion"] >= 20_000 for x in c)


def test_provincias_geo() -> None:
    r = cliente.get("/api/geo/provincias")
    assert r.status_code == 200
    f = r.json()["features"]
    assert len(f) == 52
    assert all(x["properties"]["prov_name"] for x in f)


def test_municipios_por_provincia() -> None:
    r = cliente.get("/api/geo/municipios/28")
    assert r.status_code == 200
    codigos = [f["properties"]["mun_code"] for f in r.json()["features"]]
    assert len(codigos) == 179  # municipios de la Comunidad de Madrid
    assert all(c.startswith("28") for c in codigos)
    assert cliente.get("/api/geo/municipios/99").status_code == 404


def test_ruta_api_inexistente_es_404() -> None:
    assert cliente.get("/api/no-existe").status_code == 404
