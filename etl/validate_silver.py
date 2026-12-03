"""Valida la capa Plata (data/silver).

    python -m etl.validate_silver

Para cada tabla Parquet comprueba:
- que la clave primaria no tiene nulos ni duplicados;
- que cada `mun_code` existe en la tabla maestra y qué % de municipios cubre;
- rangos físicos (porcentajes 0-100, coordenadas en el entorno de España, temperaturas);
- columnas con muchos nulos (aviso, no error).
"""

import sys

import pandas as pd

from config.settings import SILVER_DIR

# Clave primaria de cada tabla (carpeta/nombre sin extensión)
CLAVES = {
    "00_maestro/municipios": ["mun_code"],
    "01_demografia/poblacion_padron": ["mun_code", "anio"],
    "01_demografia/indicadores_demograficos": ["mun_code", "anio"],
    "01_demografia/nivel_estudios": ["mun_code", "anio"],
    "02_socioeconomico/renta_hogares": ["mun_code", "anio"],
    "02_socioeconomico/paro_registrado_mensual": ["mun_code", "fecha"],
    "02_socioeconomico/ocupados_municipio": ["mun_code", "anio"],
    "02_socioeconomico/viviendas_municipio": ["mun_code"],
    "04_agua/coste_agua_ccaa": ["ccaa_code", "anio"],
    "02_socioeconomico/alquiler_municipio": ["mun_code", "anio"],
    "02_socioeconomico/suelo_precio": [
        "nivel",
        "codigo",
        "tramo_municipio",
        "anio",
        "trimestre",
    ],
    "02_socioeconomico/movilidad_zonas": ["mun_code"],
    "02_socioeconomico/movilidad_obligada": [
        "fecha",
        "origen_mitma",
        "destino_mitma",
        "recurrencia",
    ],
    "06_telecomunicaciones/banda_ancha_municipio": ["mun_code", "anio"],
    "03_energia/demanda_electrica_ccaa_mensual": ["ree_geo_id", "fecha"],
    "03_energia/generacion_ccaa_mensual": ["ree_geo_id", "fecha", "tecnologia"],
    "03_energia/renovables_ccaa_anual": ["ree_geo_id", "anio"],
    "03_energia/emisiones_co2_nacional_mensual": ["fecha"],
    "03_energia/precio_spot_horario": ["fecha_hora_utc"],
    "03_energia/precio_spot_mensual": ["fecha"],
    "03_energia/capacidad_acceso_nudos": ["nudo", "cod_subestacion"],
    "03_energia/subestaciones": ["osm_id"],
    "03_energia/centrales_electricas": ["osm_id"],
    "04_agua/estres_hidrico_municipio": ["mun_code"],
    "04_agua/embalses_reservas_semanales": ["embalse", "fecha"],
    "04_agua/embalses_osm": ["osm_id"],
    "05_clima/celdas_clima": ["celda"],
    "05_clima/clima_diario_nasa_power": ["celda", "fecha"],
    "05_clima/clima_diario_open_meteo": ["celda", "fecha"],
    "05_clima/clima_anual_celda": ["celda", "anio"],
    "05_clima/climatologia_municipio": ["mun_code"],
    "06_telecomunicaciones/centros_datos_existentes": ["origen", "id"],
    "06_telecomunicaciones/puntos_neutros_ixp": ["ix_id"],
    "06_telecomunicaciones/cables_submarinos_amarres": ["id"],
    "06_telecomunicaciones/cables_submarinos_lista": ["id"],
    "07_logistica/salidas_autopista": ["osm_id"],
    "07_logistica/aeropuertos": ["osm_id"],
    "07_logistica/puertos": ["osm_id"],
    "07_logistica/ferrocarril_playas_vias": ["osm_id"],
    "08_riesgos/terremotos": ["id"],
    "09_ambiental/natura2000_espacios": ["codigo"],
    "09_ambiental/natura2000_por_municipio": ["mun_code"],
}
# Tablas por municipio que deberían cubrir (casi) todos los municipios
COBERTURA_MINIMA = {
    "00_maestro/municipios": 1.0,
    "01_demografia/poblacion_padron": 0.99,
    "02_socioeconomico/renta_hogares": 0.99,
    "02_socioeconomico/paro_registrado_mensual": 0.99,
    "04_agua/estres_hidrico_municipio": 0.99,
    "05_clima/climatologia_municipio": 1.0,
    "09_ambiental/natura2000_por_municipio": 1.0,
    "01_demografia/indicadores_demograficos": 0.95,
    "01_demografia/nivel_estudios": 0.90,
    "02_socioeconomico/ocupados_municipio": 0.90,
    "02_socioeconomico/viviendas_municipio": 0.35,
    "02_socioeconomico/movilidad_zonas": 1.0,
    "06_telecomunicaciones/banda_ancha_municipio": 1.0,
    "02_socioeconomico/alquiler_municipio": 0.25,
}
SIN_CLAVE = {
    "03_energia/precio_electricidad_no_domestica_europa",
    "03_energia/capacidad_acceso_nudos_completo",
    "diccionario_datos",
}

resultados = []


def check(tabla, ok, msg, aviso=False):
    nivel = "OK   " if ok else ("AVISO" if aviso else "ERROR")
    resultados.append(nivel)
    print(f"[{nivel}] {tabla:<48} {msg}")


def validar_tabla(rel, df, municipios):
    check(rel, len(df) > 0, f"{len(df):,} filas x {df.shape[1]} columnas")

    clave = CLAVES.get(rel)
    if clave:
        faltan = [c for c in clave if c not in df]
        if faltan:
            check(rel, False, f"faltan columnas de la clave: {faltan}")
        else:
            nulos = int(df[clave].isna().any(axis=1).sum())
            dup = int(df.duplicated(clave).sum())
            check(
                rel,
                nulos == 0 and dup == 0,
                f"clave {clave}: {nulos} nulos, {dup} duplicados",
            )
    elif rel not in SIN_CLAVE:
        check(rel, False, "tabla sin clave definida en CLAVES", aviso=True)

    if "mun_code" in df and rel != "00_maestro/municipios":
        codigos = set(df["mun_code"].dropna())
        huerfanos = codigos - municipios
        check(
            rel,
            len(huerfanos) <= 10,
            f"{len(huerfanos)} mun_code que no están en el maestro {sorted(huerfanos)[:8]}",
            aviso=len(huerfanos) <= 50,
        )
        cobertura = len(codigos & municipios) / len(municipios)
        minimo = COBERTURA_MINIMA.get(rel, 0)
        check(
            rel,
            cobertura >= minimo,
            f"cubre el {cobertura:.1%} de los municipios (mínimo {minimo:.0%})",
        )

    for c in df.columns:
        s = df[c]
        if c.startswith("pct_") and pd.api.types.is_numeric_dtype(s):
            fuera = int(((s < 0) | (s > 100)).sum())
            if fuera:
                check(rel, False, f"{c}: {fuera} valores fuera de 0-100", aviso=True)
        if c in (
            "temp_media_c",
            "temp_max_c",
            "temp_min_c",
        ) and pd.api.types.is_numeric_dtype(s):
            fuera = int(((s < -40) | (s > 50)).sum())
            if fuera:
                check(rel, False, f"{c}: {fuera} valores fuera de -40..50 °C")
    if {"lat", "lon"} <= set(df.columns):
        lat, lon = (
            pd.to_numeric(df["lat"], errors="coerce"),
            pd.to_numeric(df["lon"], errors="coerce"),
        )
        sin = int((lat.isna() | lon.isna()).sum())
        fuera = int((~lat.between(26, 45) | ~lon.between(-19, 6)).sum()) - sin
        check(
            rel,
            fuera == 0,
            f"coordenadas: {sin} sin coordenadas, {fuera} fuera del entorno de España",
            aviso=True,
        )

    muy_nulas = {
        c: f"{df[c].isna().mean():.0%}" for c in df.columns if df[c].isna().mean() > 0.5
    }
    if muy_nulas:
        check(rel, False, f"columnas con >50% nulos: {muy_nulas}", aviso=True)


def main():
    if not SILVER_DIR.exists():
        sys.exit("No existe data/silver: ejecuta antes python -m etl.clean_all")
    maestro = pd.read_parquet(SILVER_DIR / "00_maestro" / "municipios.parquet")
    municipios = set(maestro["mun_code"])
    tablas = sorted(SILVER_DIR.rglob("*.parquet"))
    for p in tablas:
        rel = p.relative_to(SILVER_DIR).with_suffix("").as_posix()
        if rel.endswith("_geo") or rel == "diccionario_datos":
            continue
        validar_tabla(rel, pd.read_parquet(p), municipios)
    for rel in CLAVES:
        if not (SILVER_DIR / f"{rel}.parquet").exists():
            check(rel, False, "tabla no generada")
    n_err, n_av = resultados.count("ERROR"), resultados.count("AVISO")
    print(
        f"\nResumen: {len(tablas)} tablas, {len(resultados)} comprobaciones, {n_err} errores, {n_av} avisos"
    )
    sys.exit(1 if n_err else 0)


if __name__ == "__main__":
    main()
