"""Motor de recomendación: filtros del usuario + puntuación + costes.

Lógica acordada en el grupo:
- Se muestran los municipios que CUMPLEN TODOS los filtros, ordenados por puntuación.
- Si ninguno los cumple, se muestran los más cercanos: primero los que cumplen más
  filtros y, a igualdad, los que se quedan más cerca de los que no cumplen.

La "distancia" a un filtro incumplido se mide en proporción al límite:
    d = |valor - límite| / |límite|     (0 = justo en el límite)
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from proyecto_3_cpd.core import costes, modelos_grupo, puntuacion
from proyecto_3_cpd.core.tipos_cpd import PerfilCPD

# Latencia de ida y vuelta (RTT) al punto neutro de Internet (IXP) más cercano.
# La luz recorre la fibra a unos 200 km/ms y el cable no va en línea recta:
# se supone un trazado 1,5 veces más largo que la distancia en línea recta.
VELOCIDAD_FIBRA_KM_MS = 200.0
FACTOR_RUTA_FIBRA = 1.5


def latencia_ixp_ms(dist_km: pd.Series) -> pd.Series:
    """RTT estimado (ms) desde la distancia en línea recta al IXP más cercano."""
    return 2 * dist_km * FACTOR_RUTA_FIBRA / VELOCIDAD_FIBRA_KM_MS


@dataclass
class Filtros:
    """Requisitos del usuario. None = sin filtro."""

    ccaa: list[str] = field(default_factory=list)  # códigos de comunidad
    provincias: list[str] = field(default_factory=list)  # códigos de provincia
    exigir_capacidad_red: bool = True  # la red cercana debe poder dar los MW
    presupuesto_max_eur: float | None = None  # CAPEX máximo
    retorno_max_anios: float | None = None  # "riesgo": años para recuperar la inversión
    gasto_mensual_max_eur: float | None = None  # OPEX mensual máximo
    min_cualificados_60km: float | None = None  # trabajadores especializados cerca
    alquiler_max_eur: float | None = None  # vivienda para la plantilla
    estres_hidrico_max: float | None = None  # 0-5
    ftth_min_pct: float | None = None  # % fibra mínimo
    latencia_max_ms: float | None = None  # RTT máximo al IXP más cercano
    poblacion_min: float | None = None
    nota_min: float | None = None  # puntuación mínima (0-100)


@dataclass
class Escenario:
    """Escenarios del simulador."""

    factor_precio_luz: float = 1.0
    incremento_temp_c: float = 0.0
    usar_modelos: bool = True  # PUE B3, luz A3×A4, alquiler C1, sequía B1


def _condiciones(
    f: Filtros, m: pd.DataFrame, c: costes.ResultadoCostes, nota: pd.Series
) -> dict[str, tuple[pd.Series, pd.Series, float]]:
    """Para cada filtro activo: (valor, cumple, límite)."""
    conds: dict[str, tuple[pd.Series, pd.Series, float]] = {}

    def menor(nombre: str, valor: pd.Series, limite: float | None) -> None:
        if limite is not None:
            conds[nombre] = (valor, valor <= limite, float(limite))

    def mayor(nombre: str, valor: pd.Series, limite: float | None) -> None:
        if limite is not None:
            conds[nombre] = (valor, valor >= limite, float(limite))

    if f.exigir_capacidad_red:
        # La red debe dar la potencia total (TI x PUE). Se compara la proporción.
        ratio = m["capacidad_max_nudo_50km_mw"] / c.potencia_red_mw
        conds["capacidad_red"] = (ratio, ratio >= 1, 1.0)
    menor("presupuesto", c.capex_eur, f.presupuesto_max_eur)
    menor("retorno", c.retorno_anios, f.retorno_max_anios)
    menor("gasto_mensual", c.opex_eur / 12, f.gasto_mensual_max_eur)
    mayor("trabajadores", m["ocupados_cualificados_60km"], f.min_cualificados_60km)
    menor("alquiler", m["alquiler_mensual_eur"], f.alquiler_max_eur)
    menor("estres_hidrico", m["estres_hidrico_score"], f.estres_hidrico_max)
    mayor("fibra", m["pct_ftth"], f.ftth_min_pct)
    menor("latencia", latencia_ixp_ms(m["dist_ixp_km"]), f.latencia_max_ms)
    mayor("poblacion", m["poblacion"], f.poblacion_min)
    mayor("nota", nota, f.nota_min)
    return conds


def evaluar(
    perfil: PerfilCPD,
    filtros: Filtros | None = None,
    escenario: Escenario | None = None,
) -> pd.DataFrame:
    """Evalúa TODOS los municipios del ámbito elegido. Una fila por municipio."""
    filtros = filtros or Filtros()
    escenario = escenario or Escenario()
    todos = modelos_grupo.municipios(escenario.usar_modelos)

    # Los percentiles se calculan sobre toda España para que la nota no cambie
    # al filtrar por provincia; después se recorta el ámbito.
    pct = puntuacion.percentiles(todos)
    m = todos
    if filtros.ccaa:
        m = m[m["ccaa_code"].isin(filtros.ccaa)]
    if filtros.provincias:
        m = m[m["prov_code"].isin(filtros.provincias)]
    pct = pct.loc[m.index]

    c = _costes(perfil, m, escenario)
    cobertura = puntuacion.cobertura_red(m, c.potencia_red_mw)
    dims = puntuacion.dimensiones(pct, cobertura)
    nota = puntuacion.total(dims, perfil)

    conds = _condiciones(filtros, m, c, nota)
    cumple = pd.DataFrame({k: v[1] for k, v in conds.items()}, index=m.index).fillna(
        False
    )
    distancia = (
        pd.DataFrame(
            {
                k: np.where(cumple_k, 0.0, (valor - lim).abs() / max(abs(lim), 1e-9))
                for k, (valor, cumple_k, lim) in conds.items()
            },
            index=m.index,
        )
        .replace([np.inf, -np.inf], 10.0)
        .fillna(10.0)
    )

    res = pd.DataFrame(
        {
            "mun_code": m["mun_code"],
            "mun_name": m["mun_name"],
            "prov_name": m["prov_name"],
            "ccaa_name": m["ccaa_name"],
            "lat": m["lat"],
            "lon": m["lon"],
            "puntuacion": nota,
            "pue": c.pue.round(3),
            "potencia_red_mw": c.potencia_red_mw.round(1),
            "capex_eur": c.capex_eur.round(0),
            "opex_mensual_eur": (c.opex_eur / 12).round(0),
            "retorno_anios": c.retorno_anios.round(1),
            "van_eur": c.van_eur.round(0),
            "cobertura_red": cobertura.round(3),
            "latencia_ixp_ms": latencia_ixp_ms(m["dist_ixp_km"]).round(2),
            "n_filtros": len(conds),
            "n_cumplidos": cumple.sum(axis=1).astype(int),
            "distancia_filtros": distancia.sum(axis=1).round(3),
        },
        index=m.index,
    )
    res = res.join(dims.round(1))
    res["cumple_todo"] = res["n_cumplidos"] == res["n_filtros"]
    for k in conds:
        res[f"cumple_{k}"] = cumple[k]

    res = res.sort_values(
        ["cumple_todo", "n_cumplidos", "distancia_filtros", "puntuacion"],
        ascending=[False, False, True, False],
    )
    res["ranking"] = np.arange(1, len(res) + 1)
    return res


def _costes(
    perfil: PerfilCPD, m: pd.DataFrame, escenario: Escenario
) -> costes.ResultadoCostes:
    return costes.calcular(
        perfil,
        m,
        escenario.factor_precio_luz,
        escenario.incremento_temp_c,
        usar_modelos=escenario.usar_modelos,
    )


def _nota_y_costes(
    mun_code: str, perfil: PerfilCPD, escenario: Escenario
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, float, costes.ResultadoCostes]:
    todos = modelos_grupo.municipios(escenario.usar_modelos)
    pct_todos = puntuacion.percentiles(todos)
    m = todos.loc[[mun_code]]
    c = _costes(perfil, m, escenario)
    cobertura = puntuacion.cobertura_red(m, c.potencia_red_mw)
    dims = puntuacion.dimensiones(pct_todos.loc[[mun_code]], cobertura)
    nota = float(puntuacion.total(dims, perfil).iloc[0])
    return m, pct_todos, dims, nota, c


def _valor(v: float) -> float | None:
    return None if not np.isfinite(v) else v


def _aporte_modelos(
    mun_code: str, perfil: PerfilCPD, escenario: Escenario
) -> dict[str, object]:
    """Motor base frente a motor con modelos (mismo escenario) y D6, E1, B1, A1...

    Se calculan los dos lados aunque los modelos estén apagados, para que la web
    pueda enseñar siempre qué cambia cada uno.
    """
    m0, _, _, nota0, c0 = _nota_y_costes(
        mun_code, perfil, replace(escenario, usar_modelos=False)
    )
    m, _, _, nota, c = _nota_y_costes(
        mun_code, perfil, replace(escenario, usar_modelos=True)
    )
    f, f0 = m.iloc[0], m0.iloc[0]
    filas = [
        ("pue", "B3", float(c0.pue.iloc[0]), float(c.pue.iloc[0]), 3),
        ("precio_luz_eur_mwh", "A3 × A4", c0.precio_kwh * 1000, c.precio_kwh * 1000, 1),
        (
            "alquiler_mensual_eur",
            "C1",
            float(f0["alquiler_mensual_eur"]),
            float(f["alquiler_mensual_eur"]),
            0,
        ),
        (
            "riesgo_sequia_score",
            "B1",
            float(f0["riesgo_sequia_score"]),
            float(f["riesgo_sequia_score"]),
            2,
        ),
        (
            "opex_mensual_eur",
            "B3, A3 × A4",
            float(c0.opex_eur.iloc[0]) / 12,
            float(c.opex_eur.iloc[0]) / 12,
            0,
        ),
        (
            "van_eur",
            "B3, A3 × A4",
            float(c0.van_eur.iloc[0]),
            float(c.van_eur.iloc[0]),
            0,
        ),
        (
            "retorno_anios",
            "B3, A3 × A4",
            float(c0.retorno_anios.iloc[0]),
            float(c.retorno_anios.iloc[0]),
            1,
        ),
        ("puntuacion", "C1, B1", nota0, nota, 1),
    ]
    return {
        "activos": escenario.usar_modelos,
        "alquiler_nivel": f.get("alquiler_nivel"),
        "comparacion": [
            {
                "clave": clave,
                "modelo": modelo,
                "base": None if _valor(base) is None else round(base, d),
                "con_modelos": None if _valor(con) is None else round(con, d),
            }
            for clave, modelo, base, con, d in filas
        ],
        **modelos_grupo.info_ficha(mun_code, str(f["ccaa_name"]), perfil),
    }


def ficha(
    mun_code: str,
    perfil: PerfilCPD,
    escenario: Escenario | None = None,
    aporte_modelos: bool = True,
) -> dict[str, object]:
    """Todo lo que se muestra en la ficha de un municipio para un tipo de CPD.

    Con ``aporte_modelos=False`` no se calcula la comparación «sin modelos / con
    modelos» (pestaña Modelos): el simulador pide muchas fichas y no la enseña.
    """
    escenario = escenario or Escenario()
    if mun_code not in modelos_grupo.municipios(False).index:
        raise KeyError(mun_code)
    m, pct_todos, dims, nota, c = _nota_y_costes(mun_code, perfil, escenario)
    fuertes, debiles = puntuacion.fortalezas_debilidades(
        m.iloc[0], pct_todos.loc[[mun_code]].iloc[0], perfil
    )

    capex = float(c.capex_eur.iloc[0])
    flujo = float(c.flujo_anual_eur.iloc[0])
    fila = m.iloc[0]
    agua_m3 = float(c.agua_m3.iloc[0])
    energia = float(c.energia_mwh.iloc[0])
    return {
        "municipio": {
            k: (None if pd.isna(v) else (v.item() if hasattr(v, "item") else v))
            for k, v in fila.items()
        },
        "puntuacion": nota,
        "dimensiones": {k: round(float(v), 1) for k, v in dims.iloc[0].items()},
        "fortalezas": fuertes,
        "debilidades": debiles,
        "costes": {
            "pue": round(float(c.pue.iloc[0]), 3),
            "energia_mwh": round(energia),
            "potencia_red_mw": round(float(c.potencia_red_mw.iloc[0]), 1),
            "agua_m3": round(agua_m3),
            "co2_t": round(float(c.co2_t.iloc[0])),
            "precio_kwh": round(c.precio_kwh, 4),
            "fuente_pue": c.fuente_pue,
            "fuente_precio": c.fuente_precio,
            "capex_eur": round(capex),
            "opex_anual_eur": round(float(c.opex_eur.iloc[0])),
            "opex_desglose": {
                "electricidad": round(float(c.opex_electricidad_eur.iloc[0])),
                "agua": round(float(c.opex_agua_eur.iloc[0])),
                "personal": round(float(c.opex_personal_eur.iloc[0])),
                "mantenimiento": round(float(c.opex_mantenimiento_eur.iloc[0])),
            },
            "ingresos_anual_eur": round(float(c.ingresos_eur.iloc[0])),
            "flujo_anual_eur": round(flujo),
            "retorno_anios": (
                None
                if not np.isfinite(c.retorno_anios.iloc[0])
                else round(float(c.retorno_anios.iloc[0]), 1)
            ),
            "van_eur": round(float(c.van_eur.iloc[0])),
            "tir": costes.tir(capex, flujo, perfil.vida_util_anios),
            "flujos": costes.flujos_caja(capex, flujo, perfil.vida_util_anios),
        },
        # Impacto en los recursos locales (lo pide el enunciado)
        "impacto": {
            "pct_capacidad_red_usada": round(
                100
                * float(c.potencia_red_mw.iloc[0])
                / max(float(fila["capacidad_max_nudo_50km_mw"]), 1e-9),
                1,
            )
            if fila["capacidad_max_nudo_50km_mw"] > 0
            else None,
            "agua_litros_dia": round(agua_m3 * 1000 / 365),
            "agua_equivalente_personas": round(
                agua_m3 * 1000 / 365 / 130
            ),  # 130 l/persona/día
            "empleos_directos": perfil.personal,
            "pct_empleo_sobre_cualificados_60km": round(
                100
                * perfil.personal
                / max(float(fila["ocupados_cualificados_60km"]), 1),
                2,
            ),
            "energia_equivalente_hogares": round(
                energia * 1000 / 3500
            ),  # 3.500 kWh/hogar/año
        },
        "perfil": perfil.a_dict(),
        "modelos": (
            _aporte_modelos(mun_code, perfil, escenario) if aporte_modelos else None
        ),
    }
