"""Puntuación multicriterio de cada municipio (0-100) y sus puntos fuertes y débiles.

Método:
1. Cada variable se pasa a percentil (0-100) entre todos los municipios de España,
   con el sentido correcto (más fibra = mejor, más distancia a un IXP = peor).
   El percentil no se deja engañar por valores extremos (Madrid, Barcelona).
2. Cada dimensión es la media de sus variables.
3. La puntuación total es la media ponderada de las dimensiones con los pesos del
   tipo de CPD (o los que elija el usuario).

    s_var  = percentil(x)            si "más es mejor"
    s_var  = 100 - percentil(x)      si "menos es mejor"
    s_dim  = media(s_var de la dimensión)
    S      = sum(w_d * s_dim)        con sum(w_d) = 1

La energía se trata aparte: además del percentil, se mide si la red cercana puede
dar la potencia que pide ESTE CPD (cobertura = MW libres / MW necesarios).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from proyecto_3_cpd.core.tipos_cpd import Dimension, PerfilCPD


@dataclass(frozen=True)
class Variable:
    columna: str
    dimension: Dimension
    mas_es_mejor: bool
    etiqueta: str
    fuerte: Callable[[float], str]  # frase cuando es un punto fuerte
    debil: Callable[[float], str]  # frase cuando es un punto débil


def _n(x: float, dec: int = 0) -> str:
    """Número con separador de miles a la española."""
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


VARIABLES: list[Variable] = [
    # --- Energía ---
    Variable(
        "capacidad_max_nudo_50km_mw",
        Dimension.ENERGIA,
        True,
        "MW libres en la red (≤50 km)",
        lambda v: f"{_n(v)} MW libres en la red eléctrica a menos de 50 km",
        lambda v: f"Solo {_n(v)} MW libres en la red a menos de 50 km",
    ),
    Variable(
        "dist_subestacion_400kv_km",
        Dimension.ENERGIA,
        False,
        "Distancia a subestación 400 kV",
        lambda v: f"Subestación de 400 kV a {_n(v, 1)} km",
        lambda v: f"La subestación de 400 kV más cercana está a {_n(v)} km",
    ),
    Variable(
        "dist_subestacion_220kv_km",
        Dimension.ENERGIA,
        False,
        "Distancia a subestación 220 kV",
        lambda v: f"Subestación de 220 kV a {_n(v, 1)} km",
        lambda v: f"La subestación de 220 kV más cercana está a {_n(v)} km",
    ),
    Variable(
        "n_centrales_renovables_25km",
        Dimension.ENERGIA,
        True,
        "Centrales renovables (≤25 km)",
        lambda v: f"{_n(v)} centrales renovables a menos de 25 km",
        lambda v: f"Pocas renovables cerca ({_n(v)} a menos de 25 km)",
    ),
    Variable(
        "pct_renovable_ccaa",
        Dimension.ENERGIA,
        True,
        "% renovable de la comunidad",
        lambda v: f"El {_n(v)} % de la electricidad de su comunidad es renovable",
        lambda v: f"Solo el {_n(v)} % de la electricidad de su comunidad es renovable",
    ),
    # --- Conectividad ---
    Variable(
        "pct_ftth",
        Dimension.CONECTIVIDAD,
        True,
        "% fibra hasta el hogar",
        lambda v: f"Fibra óptica en el {_n(v)} % de los edificios",
        lambda v: f"Fibra óptica solo en el {_n(v)} % de los edificios",
    ),
    Variable(
        "pct_5g",
        Dimension.CONECTIVIDAD,
        True,
        "% cobertura 5G",
        lambda v: f"Cobertura 5G del {_n(v)} %",
        lambda v: f"Cobertura 5G baja ({_n(v)} %)",
    ),
    Variable(
        "dist_ixp_km",
        Dimension.CONECTIVIDAD,
        False,
        "Distancia a punto neutro (IXP)",
        lambda v: f"Punto neutro de Internet a {_n(v)} km",
        lambda v: f"El punto neutro de Internet más cercano está a {_n(v)} km",
    ),
    Variable(
        "dist_amarre_cable_km",
        Dimension.CONECTIVIDAD,
        False,
        "Distancia a cable submarino",
        lambda v: f"Amarre de cable submarino a {_n(v)} km",
        lambda v: f"Lejos de cables submarinos ({_n(v)} km)",
    ),
    Variable(
        "n_cpd_existente_50km",
        Dimension.CONECTIVIDAD,
        True,
        "CPD existentes (≤50 km)",
        lambda v: f"Ecosistema digital: {_n(v)} CPD a menos de 50 km",
        lambda v: "Sin otros CPD cerca: no hay ecosistema digital",
    ),
    # --- Clima ---
    Variable(
        "dias_media_bajo_18c_normal",
        Dimension.CLIMA,
        True,
        "Días de refrigeración libre",
        lambda v: f"{_n(v)} días al año se puede refrigerar con aire exterior",
        lambda v: f"Solo {_n(v)} días al año de refrigeración con aire exterior",
    ),
    Variable(
        "dias_max_35c_normal",
        Dimension.CLIMA,
        False,
        "Días por encima de 35 ºC",
        lambda v: f"Apenas {_n(v)} días al año por encima de 35 ºC",
        lambda v: f"{_n(v)} días al año por encima de 35 ºC",
    ),
    Variable(
        "temp_media_corr_c_normal",
        Dimension.CLIMA,
        False,
        "Temperatura media",
        lambda v: f"Clima fresco: {_n(v, 1)} ºC de media",
        lambda v: f"Clima cálido: {_n(v, 1)} ºC de media",
    ),
    # --- Agua ---
    Variable(
        "estres_hidrico_score",
        Dimension.AGUA,
        False,
        "Estrés hídrico actual (0-5)",
        lambda v: f"Estrés hídrico bajo ({_n(v, 1)} sobre 5)",
        lambda v: f"Estrés hídrico alto ({_n(v, 1)} sobre 5)",
    ),
    Variable(
        "estres_hidrico_tendencial_2050_score",
        Dimension.AGUA,
        False,
        "Estrés hídrico 2050 (0-5)",
        lambda v: f"Sin problemas de agua previstos para 2050 ({_n(v, 1)}/5)",
        lambda v: f"Estrés hídrico previsto para 2050: {_n(v, 1)} sobre 5",
    ),
    Variable(
        "riesgo_sequia_score",
        Dimension.AGUA,
        False,
        "Riesgo de sequía (0-5)",
        lambda v: f"Riesgo de sequía bajo ({_n(v, 1)}/5)",
        lambda v: f"Riesgo de sequía alto ({_n(v, 1)}/5)",
    ),
    # --- Riesgos ---
    Variable(
        "n_terremotos_m4_50km",
        Dimension.RIESGOS,
        False,
        "Terremotos M≥4 (≤50 km)",
        lambda v: "Sin terremotos de magnitud 4 o más cerca desde 2000",
        lambda v: f"{_n(v)} terremotos de magnitud 4 o más a menos de 50 km desde 2000",
    ),
    Variable(
        "riesgo_inundacion_fluvial_score",
        Dimension.RIESGOS,
        False,
        "Riesgo de inundación (0-5)",
        lambda v: f"Riesgo de inundación bajo ({_n(v, 1)}/5)",
        lambda v: f"Riesgo de inundación alto ({_n(v, 1)}/5)",
    ),
    Variable(
        "pct_superficie_natura",
        Dimension.RIESGOS,
        False,
        "% suelo en Red Natura 2000",
        lambda v: "Sin espacios protegidos que limiten la construcción",
        lambda v: f"El {_n(v)} % del término es Red Natura 2000 (más trámites)",
    ),
    # --- Talento ---
    Variable(
        "ocupados_cualificados_60km",
        Dimension.TALENTO,
        True,
        "Técnicos y profesionales (≤60 km)",
        lambda v: f"{_n(v)} técnicos y profesionales viven a menos de 60 km",
        lambda v: f"Solo {_n(v)} técnicos y profesionales a menos de 60 km",
    ),
    Variable(
        "pct_estudios_superiores",
        Dimension.TALENTO,
        True,
        "% con estudios superiores",
        lambda v: f"El {_n(v)} % de la población tiene estudios superiores",
        lambda v: f"Solo el {_n(v)} % tiene estudios superiores",
    ),
    Variable(
        "parados_60km",
        Dimension.TALENTO,
        True,
        "Parados (≤60 km)",
        lambda v: f"{_n(v)} personas en paro a menos de 60 km para contratar",
        lambda v: f"Poca mano de obra disponible ({_n(v)} parados a 60 km)",
    ),
    # --- Logística ---
    Variable(
        "dist_salida_autopista_km",
        Dimension.LOGISTICA,
        False,
        "Distancia a autopista",
        lambda v: f"Autopista a {_n(v, 1)} km",
        lambda v: f"La autopista más cercana está a {_n(v)} km",
    ),
    Variable(
        "dist_aeropuerto_km",
        Dimension.LOGISTICA,
        False,
        "Distancia a aeropuerto",
        lambda v: f"Aeropuerto a {_n(v)} km",
        lambda v: f"El aeropuerto más cercano está a {_n(v)} km",
    ),
    Variable(
        "dist_ferrocarril_mercancias_km",
        Dimension.LOGISTICA,
        False,
        "Distancia a tren de mercancías",
        lambda v: f"Terminal de mercancías a {_n(v)} km",
        lambda v: f"Lejos del tren de mercancías ({_n(v)} km)",
    ),
    # --- Coste ---
    Variable(
        "precio_suelo_eur_m2",
        Dimension.COSTE,
        False,
        "Precio del suelo (€/m²)",
        lambda v: f"Suelo barato: {_n(v)} €/m²",
        lambda v: f"Suelo caro: {_n(v)} €/m²",
    ),
    Variable(
        "alquiler_mensual_eur",
        Dimension.COSTE,
        False,
        "Alquiler de vivienda (€/mes)",
        lambda v: f"Vivienda asequible para la plantilla: {_n(v)} €/mes",
        lambda v: f"Vivienda cara para la plantilla: {_n(v)} €/mes",
    ),
    Variable(
        "coste_agua_eur_m3",
        Dimension.COSTE,
        False,
        "Coste del agua (€/m³)",
        lambda v: f"Agua barata: {_n(v, 2)} €/m³",
        lambda v: f"Agua cara: {_n(v, 2)} €/m³",
    ),
]

VARIABLES_POR_COLUMNA = {v.columna: v for v in VARIABLES}
UMBRAL_FUERTE = 80  # percentil a partir del cual una variable es un punto fuerte
UMBRAL_DEBIL = 20  # percentil por debajo del cual es un punto débil


def percentiles(muni: pd.DataFrame) -> pd.DataFrame:
    """Percentil (0-100, ya orientado: 100 = mejor) de cada variable y municipio."""
    salida = {}
    for v in VARIABLES:
        col = muni[v.columna]
        pct = col.rank(pct=True, method="average") * 100
        if not v.mas_es_mejor:
            pct = 100 - pct
        salida[v.columna] = pct.fillna(50)  # sin dato = valor neutro
    return pd.DataFrame(salida, index=muni.index)


def cobertura_red(muni: pd.DataFrame, potencia_red_mw: pd.Series) -> pd.Series:
    """Fracción de la potencia pedida que puede dar la red cercana (0-1)."""
    return (muni["capacidad_max_nudo_50km_mw"] / potencia_red_mw).clip(0, 1).fillna(0)


def dimensiones(pct: pd.DataFrame, cobertura: pd.Series | None = None) -> pd.DataFrame:
    """Puntuación 0-100 de cada dimensión."""
    dims = {}
    for d in Dimension:
        cols = [v.columna for v in VARIABLES if v.dimension == d]
        dims[d.value] = pct[cols].mean(axis=1)
    if cobertura is not None:
        # La energía vale la mitad por el percentil y la mitad por si la red da los MW
        dims[Dimension.ENERGIA.value] = (
            0.5 * dims[Dimension.ENERGIA.value] + 50 * cobertura
        )
    return pd.DataFrame(dims, index=pct.index)


def total(dims: pd.DataFrame, perfil: PerfilCPD) -> pd.Series:
    """Puntuación global ponderada con los pesos del perfil."""
    puntuacion = sum(dims[d.value] * w for d, w in perfil.pesos.items())
    return pd.Series(np.asarray(puntuacion, dtype=float), index=dims.index).round(1)


def fortalezas_debilidades(
    fila_muni: pd.Series, fila_pct: pd.Series, perfil: PerfilCPD, n: int = 4
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Puntos fuertes y débiles de un municipio, ordenados por importancia.

    Importancia = lo extremo que es el percentil x el peso de su dimensión en este
    tipo de CPD. Así, a un Campus IA le salen primero los temas de energía.
    """
    fuertes: list[dict[str, Any]] = []
    debiles: list[dict[str, Any]] = []
    for v in VARIABLES:
        valor = fila_muni[v.columna]
        if pd.isna(valor):
            continue
        p = float(fila_pct[v.columna])
        peso = perfil.pesos.get(v.dimension, 0)
        item: dict[str, Any] = {
            "variable": v.columna,
            "dimension": v.dimension.value,
            "percentil": round(p),
            "valor": float(valor),
        }
        if p >= UMBRAL_FUERTE:
            fuertes.append(
                {**item, "texto": v.fuerte(float(valor)), "_orden": (p - 50) * peso}
            )
        elif p <= UMBRAL_DEBIL:
            debiles.append(
                {**item, "texto": v.debil(float(valor)), "_orden": (50 - p) * peso}
            )
    for lista in (fuertes, debiles):
        lista.sort(key=lambda x: float(x["_orden"]), reverse=True)
        for x in lista:
            x.pop("_orden")
    return fuertes[:n], debiles[:n]
