"""Modelo de costes de un CPD: fórmulas, no machine learning.

Todas las funciones aceptan un número o una columna de pandas, así que sirven
igual para un municipio (simulador) que para los ~8.000 a la vez (ranking).

Fórmulas principales (ver docs/modelo_costes.md y la sección "Fórmulas" de la web):

    PUE          = PUE_min + (PUE_max - PUE_min) * (1 - f_libre)
                   + 0,002 * días>35 ºC + extra_tier
    f_libre      = días con temperatura media < 18 ºC / 365
                   (días de refrigeración con aire exterior)
    E_anual      = P_TI * 8.760 h * ocupación * PUE                     [MWh]
    Agua         = E_TI * WUE                                            [m³]
    CO2          = E_anual * factor_red * (1 - % renovable contratado)   [t]
    CAPEX        = P_TI * coste/MW + superficie * precio_suelo
    OPEX         = (electricidad + agua + personal + mantenimiento) * 1,05
    Ingresos     = alquiler €/kW·mes * kW * 12 * ocupación + electricidad * repercusión
    Flujo_t      = ingresos - OPEX
    VAN          = -CAPEX + sum( Flujo_t / (1 + r)^t )
    Retorno      = CAPEX / Flujo medio anual                             [años]
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from proyecto_3_cpd.core import datos, modelos_grupo
from proyecto_3_cpd.core.tipos_cpd import PerfilCPD, Refrigeracion

HORAS_ANIO = 8760

# PUE mínimo (clima frío) y máximo (clima cálido) según la refrigeración.
PUE_RANGO: dict[Refrigeracion, tuple[float, float]] = {
    Refrigeracion.AIRE: (1.15, 1.60),
    Refrigeracion.EVAPORATIVA: (1.10, 1.35),
    Refrigeracion.ADIABATICA: (1.12, 1.40),
    Refrigeracion.INMERSION: (1.03, 1.12),
}
# WUE: litros de agua por kWh de TI.
WUE_L_KWH: dict[Refrigeracion, float] = {
    Refrigeracion.AIRE: 0.2,
    Refrigeracion.EVAPORATIVA: 1.8,
    Refrigeracion.ADIABATICA: 0.6,
    Refrigeracion.INMERSION: 0.05,
}
# Más redundancia = más equipos encendidos en reserva = algo más de consumo.
PUE_EXTRA_TIER = {1: 0.0, 2: 0.01, 3: 0.03, 4: 0.06}

SALARIO_MEDIO_EUR = 55_000  # coste empresa por trabajador y año
MANTENIMIENTO_PCT_CAPEX = 0.025  # mantenimiento anual = 2,5 % del CAPEX de equipos
TASA_DESCUENTO = 0.08  # coste del capital para el VAN
OTROS_OPEX_PCT = 0.05  # seguros, licencias, conectividad... sobre el OPEX


def pue[Num: (float, pd.Series)](
    dias_bajo_18c: Num, dias_max_35c: Num, refrigeracion: Refrigeracion, tier: int
) -> Num:
    """PUE estimado según el clima del municipio y la refrigeración elegida."""
    pue_min, pue_max = PUE_RANGO[refrigeracion]
    f_libre = np.clip(dias_bajo_18c / 365, 0, 1)
    valor = (
        pue_min
        + (pue_max - pue_min) * (1 - f_libre)
        + 0.002 * dias_max_35c
        + PUE_EXTRA_TIER.get(tier, 0.03)
    )
    return valor  # type: ignore[no-any-return]


def energia_anual_mwh[Num: (float, pd.Series)](
    perfil: PerfilCPD, pue_valor: Num
) -> Num:
    """Consumo eléctrico anual total del CPD (TI + refrigeración + pérdidas)."""
    return perfil.potencia_ti_mw * HORAS_ANIO * perfil.ocupacion * pue_valor


def precio_electricidad_eur_kwh(consumo_mwh: float) -> float:
    """Precio para empresas (Eurostat, sin IVA) según la banda de consumo anual."""
    bandas = datos.precio_electricidad()
    fila = bandas[bandas["consumo_min_mwh"] <= consumo_mwh].iloc[-1]
    return float(fila["precio_medio_2_anios_eur_kwh"])


@dataclass
class ResultadoCostes:
    """Resultado del modelo de costes. Cada campo es un número o una columna."""

    pue: pd.Series
    energia_mwh: pd.Series
    potencia_red_mw: pd.Series  # potencia que hay que pedir a la red
    agua_m3: pd.Series
    co2_t: pd.Series
    capex_eur: pd.Series
    opex_eur: pd.Series
    opex_electricidad_eur: pd.Series
    opex_agua_eur: pd.Series
    opex_personal_eur: pd.Series
    opex_mantenimiento_eur: pd.Series
    ingresos_eur: pd.Series
    flujo_anual_eur: pd.Series
    retorno_anios: pd.Series
    van_eur: pd.Series
    precio_kwh: float
    fuente_pue: str = "fórmula"
    fuente_precio: str = "Eurostat"


def calcular(
    perfil: PerfilCPD,
    muni: pd.DataFrame,
    factor_precio_luz: float = 1.0,
    incremento_temp_c: float = 0.0,
    usar_modelos: bool = False,
) -> ResultadoCostes:
    """Costes de instalar el CPD en cada municipio de `muni`.

    factor_precio_luz: escenario de precio de la electricidad (1,2 = +20 %).
    incremento_temp_c: escenario climático; cada °C más quita ~12 días de
        refrigeración libre y añade ~4 días por encima de 35 °C.
    usar_modelos: PUE de B3 y precio de A3 × A4 (ver core/modelos_grupo.py) donde
        estén entregados; si no, las fórmulas de arriba.
    """
    dias_libres = (muni["dias_media_bajo_18c_normal"] - 12 * incremento_temp_c).clip(
        0, 365
    )
    dias_calor = (muni["dias_max_35c_normal"] + 4 * incremento_temp_c).clip(0, 365)
    pue_s = pue(dias_libres, dias_calor, perfil.refrigeracion, perfil.tier)
    fuente_pue = "fórmula"
    if usar_modelos:
        b3 = modelos_grupo.pue_b3(perfil, muni)
        if b3 is not None:
            # El escenario de temperatura suma lo mismo que con la fórmula
            pue_hoy = pue(
                muni["dias_media_bajo_18c_normal"],
                muni["dias_max_35c_normal"],
                perfil.refrigeracion,
                perfil.tier,
            )
            pue_b3 = b3 + PUE_EXTRA_TIER.get(perfil.tier, 0.03) + (pue_s - pue_hoy)
            pue_s = pue_b3.fillna(pue_s)
            fuente_pue = "B3"

    energia = energia_anual_mwh(perfil, pue_s)
    potencia_red = perfil.potencia_ti_mw * pue_s

    # Precio de la luz: es nacional y depende de la banda de consumo anual. Base:
    # último dato de Eurostat. Con modelos: precio industrial 2026-2045 de A3 × A4.
    consumo = float(energia.median())
    precio_base = precio_electricidad_eur_kwh(consumo)
    precio_modelo = modelos_grupo.precio_luz_eur_kwh(consumo) if usar_modelos else None
    fuente_precio = "Eurostat" if precio_modelo is None else "A3 × A4"
    precio = (
        precio_base if precio_modelo is None else precio_modelo
    ) * factor_precio_luz
    coste_luz = energia * 1000 * precio

    energia_ti_kwh = perfil.potencia_ti_mw * HORAS_ANIO * perfil.ocupacion * 1000
    agua_m3 = pd.Series(
        energia_ti_kwh * WUE_L_KWH[perfil.refrigeracion] / 1000, index=muni.index
    )
    coste_agua = agua_m3 * muni["coste_agua_eur_m3"].fillna(
        muni["coste_agua_eur_m3"].median()
    )

    capex_equipos = perfil.potencia_ti_mw * perfil.capex_meur_por_mw * 1e6
    capex = capex_equipos + perfil.superficie_parcela_m2 * muni["precio_suelo_eur_m2"]

    personal = pd.Series(
        perfil.personal * SALARIO_MEDIO_EUR, index=muni.index, dtype=float
    )
    mantenimiento = pd.Series(
        capex_equipos * MANTENIMIENTO_PCT_CAPEX, index=muni.index, dtype=float
    )
    opex = (coste_luz + coste_agua + personal + mantenimiento) * (1 + OTROS_OPEX_PCT)

    # Ingresos = alquiler por kW de TI + energía que se repercute a los clientes
    alquiler = (
        perfil.potencia_ti_mw * 1000 * perfil.ingreso_eur_kw_mes * 12 * perfil.ocupacion
    )
    ingresos = alquiler + coste_luz * perfil.repercusion_energia
    flujo = ingresos - opex
    retorno = (capex / flujo).where(flujo > 0, np.inf)

    # VAN con flujo constante: suma de una renta = flujo * (1 - (1+r)^-n) / r
    n, r = perfil.vida_util_anios, TASA_DESCUENTO
    van = -capex + flujo * (1 - (1 + r) ** -n) / r

    co2 = (
        energia
        * datos.factor_emision_tco2_mwh()
        * (1 - perfil.pct_renovable_objetivo / 100)
    )

    return ResultadoCostes(
        pue=pue_s,
        energia_mwh=energia,
        potencia_red_mw=potencia_red,
        agua_m3=agua_m3,
        co2_t=co2,
        capex_eur=capex,
        opex_eur=opex,
        opex_electricidad_eur=coste_luz,
        opex_agua_eur=coste_agua,
        opex_personal_eur=personal,
        opex_mantenimiento_eur=mantenimiento,
        ingresos_eur=ingresos,
        flujo_anual_eur=flujo,
        retorno_anios=retorno,
        van_eur=van,
        precio_kwh=precio,
        fuente_pue=fuente_pue,
        fuente_precio=fuente_precio,
    )


def tir(capex: float, flujo_anual: float, anios: int) -> float | None:
    """Tasa interna de retorno: el tipo r que hace VAN = 0 (bisección)."""
    if flujo_anual <= 0:
        return None

    def van(r: float) -> float:
        return -capex + flujo_anual * (1 - (1 + r) ** -anios) / r

    bajo, alto = 1e-6, 2.0
    if van(bajo) < 0:
        return None
    for _ in range(100):
        medio = (bajo + alto) / 2
        if van(medio) > 0:
            bajo = medio
        else:
            alto = medio
    return (bajo + alto) / 2


def flujos_caja(capex: float, flujo_anual: float, anios: int) -> list[dict[str, float]]:
    """Serie año a año: flujo acumulado (para el gráfico de retorno de la inversión)."""
    acumulado = -capex
    filas = [{"anio": 0, "flujo": -capex, "acumulado": acumulado}]
    for t in range(1, anios + 1):
        acumulado += flujo_anual
        filas.append({"anio": t, "flujo": flujo_anual, "acumulado": acumulado})
    return filas
