"""Valida la capa Oro (data/gold): lo que la web y el modelo dan por hecho.

python -m etl.validate_gold
"""

import sys

import pandas as pd

from config.settings import GOLD_DIR

# Variables que usan los filtros de la web: no pueden tener nulos
SIN_NULOS = [
    "mun_code",
    "mun_name",
    "prov_code",
    "ccaa_code",
    "lat",
    "lon",
    "poblacion",
    "capacidad_max_nudo_50km_mw",
    "dist_subestacion_220kv_km",
    "dist_ixp_km",
    "ocupados_cualificados_30km",
    "parados_30km",
    "trabajadores_habituales_zona",
    "alquiler_mensual_eur",
    "precio_suelo_eur_m2",
    "coste_agua_eur_m3",
    "pct_ftth",
    "temp_media_corr_c_normal",
    "estres_hidrico_score",
    "pct_superficie_natura",
]
RANGOS = {  # columna: (mínimo, máximo) físicamente posibles
    "lat": (27, 44.5),
    "lon": (-18.5, 4.6),
    "poblacion": (0, 4e6),
    "temp_media_corr_c_normal": (-10, 25),
    "alquiler_mensual_eur": (20, 5000),
    "precio_suelo_eur_m2": (1, 5000),
    "coste_agua_eur_m3": (0.3, 6),
    "capacidad_max_nudo_50km_mw": (0, 5000),
    "estres_hidrico_score": (0, 5),
}
resultados = []


def check(ok, msg, aviso=False):
    nivel = "OK   " if ok else ("AVISO" if aviso else "ERROR")
    resultados.append(nivel)
    print(f"[{nivel}] {msg}")


def main():
    p = GOLD_DIR / "municipios.parquet"
    if not p.exists():
        sys.exit(
            "No existe data/gold/municipios.parquet: ejecuta antes python -m etl.build_gold"
        )
    g = pd.read_parquet(p)
    check(
        len(g) == g["mun_code"].nunique() and g["mun_code"].str.match(r"^\d{5}$").all(),
        f"municipios: {len(g):,} filas, una por mun_code de 5 dígitos",
    )
    check(len(g) >= 8100, f"cobertura: {len(g):,} municipios (España ~8.130)")
    for c in SIN_NULOS:
        if c not in g:
            check(False, f"falta la columna {c}")
            continue
        n = int(g[c].isna().sum())
        check(n == 0, f"{c}: {n} nulos")
    for c, (lo, hi) in RANGOS.items():
        if c in g:
            fuera = int((~g[c].between(lo, hi) & g[c].notna()).sum())
            check(fuera == 0, f"{c}: {fuera} valores fuera de [{lo}, {hi}]")
    for c in [c for c in g if c.startswith("pct_")]:
        fuera = int(((g[c] < 0) | (g[c] > 100)).sum())
        if fuera:
            check(False, f"{c}: {fuera} porcentajes fuera de 0-100")
    muy_nulas = {c: f"{g[c].isna().mean():.0%}" for c in g if g[c].isna().mean() > 0.2}
    check(
        not muy_nulas,
        f"columnas con >20% nulos (no usar como filtro obligatorio): {muy_nulas}",
        aviso=True,
    )

    o = GOLD_DIR / "movilidad_origenes.parquet"
    if o.exists():
        mo = pd.read_parquet(o)
        check(
            not mo.duplicated(["destino_mitma", "origen_mitma"]).any(),
            f"movilidad_origenes: {len(mo):,} pares sin duplicar",
        )
        zonas = set(g["zona_movilidad"].dropna())
        check(
            set(mo["destino_mitma"]) <= zonas | set(mo["origen_mitma"]),
            "movilidad_origenes: todas las zonas destino existen",
        )
    pe = GOLD_DIR / "precio_electricidad.parquet"
    if pe.exists():
        e = pd.read_parquet(pe)
        check(
            e["precio_eur_kwh"].between(0.02, 0.6).all(),
            f"precio_electricidad: {len(e)} bandas con precio razonable",
        )
    n_err, n_av = resultados.count("ERROR"), resultados.count("AVISO")
    print(
        f"\nResumen: {len(resultados)} comprobaciones, {n_err} errores, {n_av} avisos"
    )
    sys.exit(1 if n_err else 0)


if __name__ == "__main__":
    main()
