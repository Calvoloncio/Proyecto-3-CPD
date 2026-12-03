"""Variables por municipio calculadas desde la capa Plata (distancias, densidades, clima, agua,
riesgos...). `calcular()` las devuelve y `etl.build_gold` las amplía y las escribe en la capa Oro."""

from etl.clean.common import leer_silver, municipios, vecino_mas_cercano

CARPETA = "10_tabla_modelo"


def leer(rel, **kw):
    """Lee una tabla de la capa Plata. `rel` admite la ruta antigua con .csv."""
    df = leer_silver(rel.removesuffix(".csv"))
    if df is None:
        print(f"  ! falta {rel}")
    return df


def ultimo(df, col_t="anio"):
    """Último valor no vacío de cada columna por municipio (cada indicador puede acabar en un año distinto)."""
    return df.sort_values(col_t).groupby("mun_code").last()


def calcular():
    """Devuelve (DataFrame indexado por mun_code, {columna: descripción})."""
    m = municipios().copy()
    f = m.set_index("mun_code")
    desc = {}
    pts = m.set_index("mun_code")[["lat", "lon"]]

    # ---- demografía y socioeconomía
    pob = leer("01_demografia/poblacion_padron.csv")
    if pob is not None:
        u = ultimo(pob)
        f["poblacion"] = u["poblacion"]
        f["anio_poblacion"] = u["anio"]
        f["densidad_hab_km2"] = (f["poblacion"] / f["area_km2"]).round(2)
        p10 = pob[pob["anio"] == u["anio"].max() - 10].set_index("mun_code")[
            "poblacion"
        ]
        f["var_poblacion_10a_pct"] = (100 * (f["poblacion"] / p10 - 1)).round(2)
        desc.update(
            poblacion="Población (último padrón)",
            densidad_hab_km2="Habitantes por km²",
            var_poblacion_10a_pct="Variación de la población en 10 años (%)",
        )
    dem = leer("01_demografia/indicadores_demograficos.csv")
    if dem is not None:
        u = ultimo(dem)
        for c in ["edad_media", "pct_65_o_mas", "tamano_medio_hogar"]:
            f[c] = u.get(c)
    est = leer("01_demografia/nivel_estudios.csv")
    if est is not None:
        f["pct_estudios_superiores"] = ultimo(est).get("pct_superior")
    ren = leer("02_socioeconomico/renta_hogares.csv")
    if ren is not None:
        u = ultimo(ren)
        f["renta_neta_media_persona"] = u.get("renta_neta_media_persona")
        f["renta_mediana_unidad_consumo"] = u.get("renta_mediana_unidad_consumo")
    paro = leer("02_socioeconomico/paro_registrado_mensual.csv")
    if paro is not None:
        ult12 = paro[paro["fecha"] >= sorted(paro["fecha"].unique())[-12]]
        f["paro_medio_12m"] = ult12.groupby("mun_code")["paro_total"].mean().round(1)
        if "poblacion" in f:
            f["paro_por_100_hab"] = (100 * f["paro_medio_12m"] / f["poblacion"]).round(
                2
            )
        desc.update(
            paro_por_100_hab="Parados medios de los últimos 12 meses por 100 habitantes "
            "(proxy de tasa de paro; no hay población activa municipal)"
        )

    # ---- energía
    sub = leer("03_energia/subestaciones.csv")
    if sub is not None:
        for kv in (45, 132, 220, 400):
            s = sub[sub["tension_max_kv"] >= kv].reset_index(drop=True)
            r = vecino_mas_cercano(pts, s, radios_km=(25,) if kv in (220, 400) else ())
            f[f"dist_subestacion_{kv}kv_km"] = r["dist_km"].round(2)
            if "n_25km" in r:
                f[f"n_subestaciones_{kv}kv_25km"] = r["n_25km"]
        desc.update(
            {
                f"dist_subestacion_{kv}kv_km": f"Distancia a la subestación ≥{kv} kV más cercana (km)"
                for kv in (45, 132, 220, 400)
            }
        )
    cap = leer("03_energia/capacidad_acceso_nudos.csv")
    if cap is not None:
        cap = cap.dropna(subset=["lat", "lon"]).reset_index(drop=True)
        r = vecino_mas_cercano(pts, cap)
        f["nudo_ree_cercano"] = cap.loc[r["idx"], "nudo"].to_numpy()
        f["dist_nudo_ree_km"] = r["dist_km"].round(2)
        f["capacidad_disponible_nudo_mw"] = cap.loc[
            r["idx"], "disponible_demanda_rdt_mw"
        ].to_numpy()
        con = cap[cap["disponible_demanda_rdt_mw"] > 0].reset_index(drop=True)
        r2 = vecino_mas_cercano(pts, con)
        f["dist_nudo_con_capacidad_km"] = r2["dist_km"].round(2)
        desc.update(
            capacidad_disponible_nudo_mw="MW disponibles para nueva demanda en el nudo REE más cercano",
            dist_nudo_con_capacidad_km="Distancia al nudo REE más cercano con capacidad disponible >0 (km)",
        )
    cen = leer("03_energia/centrales_electricas.csv")
    if cen is not None:
        ren_ = cen[
            cen["fuente"].isin(["solar", "wind", "hydro", "biomass"])
        ].reset_index(drop=True)
        f["n_centrales_renovables_25km"] = vecino_mas_cercano(
            pts, ren_, radios_km=(25,)
        )["n_25km"]
    rv = leer("03_energia/renovables_ccaa_anual.csv")
    if rv is not None:
        u = rv[rv["anio"] == rv["anio"].max()].set_index("ree_geo_id")["pct_renovable"]
        f["pct_renovable_ccaa"] = f["ree_geo_id"].map(u)

    # ---- agua
    agua = leer("04_agua/estres_hidrico_municipio.csv")
    if agua is not None:
        a = agua.set_index("mun_code")
        for c in [
            "estres_hidrico_score",
            "riesgo_sequia_score",
            "riesgo_inundacion_fluvial_score",
            "riesgo_hidrico_global_score",
            "estres_hidrico_tendencial_2030_score",
            "estres_hidrico_tendencial_2050_score",
        ]:
            if c in a:
                f[c] = a[c]
    emb = leer("04_agua/embalses_reservas_semanales.csv")
    if emb is not None and "lat" in emb:
        e = emb.dropna(subset=["lat"]).drop_duplicates("embalse").reset_index(drop=True)
        r = vecino_mas_cercano(pts, e, radios_km=(50,))
        f["dist_embalse_km"] = r["dist_km"].round(2)
        f["n_embalses_50km"] = r["n_50km"]

    # ---- clima
    cl = leer("05_clima/climatologia_municipio.csv")
    if cl is not None:
        c = cl.set_index("mun_code")
        for col in [
            "temp_media_corr_c_normal",
            "temp_max_abs_corr_c_normal",
            "humedad_media_pct_normal",
            "viento_medio_ms_normal",
            "precipitacion_mm_normal",
            "dias_max_35c_normal",
            "dias_media_bajo_18c_normal",
            "temp_media_corr_c_ultimos5",
        ]:
            if col in c:
                f[col] = c[col]

    # ---- telecomunicaciones y logística
    for rel, nombre, radios in [
        ("06_telecomunicaciones/puntos_neutros_ixp.csv", "ixp", ()),
        ("06_telecomunicaciones/centros_datos_existentes.csv", "cpd_existente", (50,)),
        ("06_telecomunicaciones/cables_submarinos_amarres.csv", "amarre_cable", ()),
        ("07_logistica/salidas_autopista.csv", "salida_autopista", ()),
        ("07_logistica/aeropuertos.csv", "aeropuerto", ()),
        ("07_logistica/puertos.csv", "puerto", ()),
        ("07_logistica/ferrocarril_playas_vias.csv", "ferrocarril_mercancias", ()),
    ]:
        d = leer(rel)
        if d is None:
            continue
        r = vecino_mas_cercano(pts, d.reset_index(drop=True), radios_km=radios)
        f[f"dist_{nombre}_km"] = r["dist_km"].round(2)
        desc[f"dist_{nombre}_km"] = (
            f"Distancia en línea recta a {nombre.replace('_', ' ')} más cercano (km)"
        )
        for rr in radios:
            f[f"n_{nombre}_{rr}km"] = r[f"n_{rr}km"]

    # ---- riesgos
    sis = leer("08_riesgos/terremotos.csv")
    if sis is not None:
        for mag in (3, 4):
            s = sis[sis["magnitud"] >= mag].reset_index(drop=True)
            f[f"n_terremotos_m{mag}_50km"] = vecino_mas_cercano(
                pts, s, radios_km=(50,)
            )["n_50km"]
        desc.update(
            n_terremotos_m3_50km="Terremotos M≥3 a menos de 50 km desde 2000",
            n_terremotos_m4_50km="Terremotos M≥4 a menos de 50 km desde 2000",
        )

    # ---- ambiental
    nat = leer("09_ambiental/natura2000_por_municipio.csv")
    if nat is not None:
        f["pct_superficie_natura"] = nat.set_index("mun_code")["pct_superficie_natura"]

    return f, desc


def main():
    # Compatibilidad con `python -m etl.clean_all features`: la tabla final ahora es la capa Oro
    from etl import build_gold

    build_gold.main()
