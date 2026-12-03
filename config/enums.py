"""Enumeraciones del proyecto (valores cerrados que se usan en todo el código)."""

from enum import Enum


class Fuente(str, Enum):
    """Fuentes de datos. El valor es el nombre de la carpeta en data/raw/."""

    MUNICIPIOS = "municipios"
    INE_PADRON = "ine_padron"
    REE = "ree"
    OPEN_METEO = "open_meteo"
    PEERINGDB = "peeringdb"
    OSM = "osm"
    AQUEDUCT = "aqueduct"
    REE_CAPACIDAD = "ree_capacidad"
    ELEVACION = "elevacion"
    SISMICIDAD = "sismicidad"
    CABLES_SUBMARINOS = "cables_submarinos"
    SEPE_PARO = "sepe_paro"
    EUROSTAT_PRECIOS = "eurostat_precios"
    NATURA2000 = "natura2000"
    INE_ADRH = "ine_adrh"
    INE_CENSO = "ine_censo"
    INE_OCUPADOS = "ine_ocupados"
    INE_AGUA = "ine_agua"
    ALQUILER = "alquiler"
    SUELO = "suelo"
    BANDA_ANCHA = "banda_ancha"
    MOVILIDAD = "movilidad"
    SNCZI = "snczi"
    EMBALSES = "embalses"
    NASA_POWER = "nasa_power"


class Dimension(str, Enum):
    """Dimensiones de la viabilidad que evalúa el simulador."""

    CLIMA = "clima"
    ENERGIA = "energia"
    AGUA = "agua"
    CONECTIVIDAD = "conectividad"
    LOGISTICA = "logistica"
    SUELO = "suelo"
    RIESGOS = "riesgos"
    SOCIOECONOMICO = "socioeconomico"
    AMBIENTAL = "ambiental"


class TipoRefrigeracion(str, Enum):
    AIRE = "aire"
    EVAPORATIVA = "evaporativa"
    ADIABATICA = "adiabatica"
    INMERSION = "inmersion_liquida"


class Tier(int, Enum):
    I = 1
    II = 2
    III = 3
    IV = 4


class Semaforo(str, Enum):
    VERDE = "verde"
    AMBAR = "ambar"
    ROJO = "rojo"
