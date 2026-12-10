"""Tests del núcleo: tipos de CPD, fórmulas de costes, puntuación y recomendador.

Los que necesitan data/gold se saltan si no se ha ejecutado la ETL (p. ej. en CI).
"""

import math

import pandas as pd
import pytest

from proyecto_3_cpd.core import costes, datos
from proyecto_3_cpd.core.tipos_cpd import (
    PERFILES,
    Dimension,
    Refrigeracion,
    normalizar_pesos,
    obtener_perfil,
)

hay_datos = (datos.GOLD_DIR / "municipios.parquet").exists()
necesita_datos = pytest.mark.skipif(
    not hay_datos, reason="falta data/gold (ejecuta la ETL)"
)


# --- Tipos de CPD --------------------------------------------------------------


def test_pesos_de_cada_perfil_suman_1() -> None:
    for perfil in PERFILES.values():
        assert math.isclose(sum(perfil.pesos.values()), 1.0)
        assert set(perfil.pesos) == set(Dimension)


def test_potencia_por_defecto_dentro_de_su_rango() -> None:
    for p in PERFILES.values():
        assert p.rango_mw[0] <= p.potencia_ti_mw <= p.rango_mw[1]


def test_cambios_del_usuario() -> None:
    p = obtener_perfil("hyperscale", potencia_ti_mw=80, refrigeracion="aire")
    assert p.potencia_ti_mw == 80
    assert p.refrigeracion is Refrigeracion.AIRE
    assert PERFILES["hyperscale"].potencia_ti_mw == 50  # el original no cambia


def test_tipo_desconocido() -> None:
    with pytest.raises(KeyError):
        obtener_perfil("no_existe")


def test_normalizar_pesos_vacios() -> None:
    pesos = normalizar_pesos({})
    assert math.isclose(sum(pesos.values()), 1.0)


# --- Fórmulas -------------------------------------------------------------------


def test_pue_mas_frio_es_mejor() -> None:
    frio = costes.pue(300.0, 0.0, Refrigeracion.AIRE, 3)
    calido = costes.pue(100.0, 30.0, Refrigeracion.AIRE, 3)
    assert 1.0 < frio < calido


def test_pue_inmersion_menor_que_aire() -> None:
    assert costes.pue(200.0, 5.0, Refrigeracion.INMERSION, 3) < costes.pue(
        200.0, 5.0, Refrigeracion.AIRE, 3
    )


def test_tir_hace_van_cero() -> None:
    capex, flujo, n = 100.0, 15.0, 20
    r = costes.tir(capex, flujo, n)
    assert r is not None
    van = -capex + flujo * (1 - (1 + r) ** -n) / r
    assert abs(van) < 1e-6


def test_tir_sin_beneficio() -> None:
    assert costes.tir(100.0, -5.0, 20) is None


def test_flujos_caja_acumulado() -> None:
    filas = costes.flujos_caja(100.0, 25.0, 4)
    assert filas[0]["acumulado"] == -100
    assert filas[-1]["acumulado"] == 0


# --- Con datos reales -------------------------------------------------------------


@necesita_datos
def test_maestro_municipios() -> None:
    m = datos.municipios()
    assert len(m) > 8000
    assert m.index.is_unique
    assert m["mun_code"].str.len().eq(5).all()


@necesita_datos
def test_evaluar_todos_los_tipos() -> None:
    from proyecto_3_cpd.core import recomendador

    for perfil in PERFILES.values():
        res = recomendador.evaluar(perfil)
        assert res["puntuacion"].between(0, 100).all()
        assert res["ranking"].is_monotonic_increasing
        assert (res["capex_eur"] > 0).all()


@necesita_datos
def test_filtro_de_provincia() -> None:
    from proyecto_3_cpd.core import recomendador

    res = recomendador.evaluar(
        PERFILES["edge"], recomendador.Filtros(provincias=["28"])
    )
    assert set(res["mun_code"].str[:2]) == {"28"}


@necesita_datos
def test_sin_ninguno_que_cumpla_muestra_el_mas_cercano() -> None:
    from proyecto_3_cpd.core import recomendador

    imposible = recomendador.Filtros(presupuesto_max_eur=1, retorno_max_anios=0.5)
    res = recomendador.evaluar(PERFILES["hyperscale"], imposible)
    assert not res["cumple_todo"].any()
    assert len(res) > 0  # aun así hay recomendación
    primero = res.iloc[0]
    assert primero["n_cumplidos"] == res["n_cumplidos"].max()


def test_latencia_ixp() -> None:
    import pandas as pd

    from proyecto_3_cpd.core import recomendador

    # 100 km en línea recta = 150 km de fibra = 0,75 ms por sentido
    lat = recomendador.latencia_ixp_ms(pd.Series([0.0, 100.0]))
    assert lat.tolist() == [0.0, 1.5]


@necesita_datos
def test_filtro_de_latencia() -> None:
    from proyecto_3_cpd.core import recomendador

    res = recomendador.evaluar(
        PERFILES["edge"], recomendador.Filtros(latencia_max_ms=1.0)
    )
    cumplen = res[res["cumple_latencia"]]
    assert len(cumplen) > 0
    assert (cumplen["latencia_ixp_ms"] <= 1.0).all()
    # los que cumplen todo van primero
    assert res["cumple_latencia"].iloc[0]


@necesita_datos
def test_filtro_de_nota_minima() -> None:
    from proyecto_3_cpd.core import recomendador

    res = recomendador.evaluar(
        PERFILES["hyperscale"],
        recomendador.Filtros(exigir_capacidad_red=False, nota_min=60),
    )
    cumplen = res[res["cumple_todo"]]
    assert 0 < len(cumplen) < len(res)
    assert (cumplen["puntuacion"] >= 60).all()
    assert (res.loc[~res["cumple_todo"], "puntuacion"] < 60).all()


@necesita_datos
def test_ficha_municipio() -> None:
    from proyecto_3_cpd.core import recomendador

    f = recomendador.ficha("28079", PERFILES["hyperscale"])
    assert isinstance(f["puntuacion"], float)
    assert isinstance(f["dimensiones"], dict) and set(f["dimensiones"]) == {
        d.value for d in Dimension
    }
    assert isinstance(f["costes"], dict) and f["costes"]["capex_eur"] > 0


@necesita_datos
def test_escenario_luz_cara_empeora_retorno() -> None:
    from proyecto_3_cpd.core import recomendador

    p = PERFILES["hyperscale"]
    base = recomendador.evaluar(p).set_index("mun_code")["retorno_anios"]
    cara = recomendador.evaluar(p, escenario=recomendador.Escenario(1.5)).set_index(
        "mun_code"
    )["retorno_anios"]
    comunes = base.index.intersection(cara.index)
    assert (cara[comunes] >= base[comunes] - 1e-9).mean() > 0.99
    assert isinstance(base, pd.Series)
