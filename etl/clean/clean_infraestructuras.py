"""06_telecomunicaciones, 07_logistica, 08_riesgos y 09_ambiental."""

import glob

import pandas as pd

from etl.clean.common import guardar, leer_json, municipios_gdf, puntos_osm, raw

F_OSM = "OpenStreetMap (ODbL)"


def telecom():
    c = "06_telecomunicaciones"
    fac = pd.DataFrame(leer_json(raw("peeringdb", "fac_es.json")))
    ix = pd.DataFrame(leer_json(raw("peeringdb", "ix_es.json")))
    ixfac = pd.DataFrame(leer_json(raw("peeringdb", "ixfac_es.json")))

    cpd = pd.DataFrame(
        {
            "origen": "peeringdb",
            "id": fac["id"].astype(str),
            "nombre": fac["name"],
            "operador": fac["org_name"],
            "ciudad": fac.get("city"),
            "lat": fac["latitude"],
            "lon": fac["longitude"],
            "n_redes": fac.get("net_count"),
            "n_ixp": fac.get("ix_count"),
        }
    )
    o = puntos_osm("data_centers")
    if o is not None:
        cpd = pd.concat(
            [
                cpd,
                pd.DataFrame(
                    {
                        "origen": "osm",
                        "id": o["osm_id"],
                        "nombre": o.get("name"),
                        "operador": o.get("operator"),
                        "lat": o["lat"],
                        "lon": o["lon"],
                    }
                ),
            ],
            ignore_index=True,
        )
    guardar(
        cpd,
        c,
        "centros_datos_existentes",
        "CPDs existentes en España (PeeringDB + OSM). Sirve de etiqueta/ejemplo para el modelo.",
        "PeeringDB + OpenStreetMap",
        {
            "origen": "peeringdb / osm",
            "n_redes": "Redes presentes (PeeringDB)",
            "n_ixp": "Puntos neutros presentes",
        },
    )

    # Coordenadas de cada IXP = media de los CPDs donde está presente
    pos = ixfac.merge(
        fac[["id", "latitude", "longitude"]], left_on="fac_id", right_on="id"
    )
    pos = pos.groupby("ix_id")[["latitude", "longitude"]].mean()
    ixp = pd.DataFrame(
        {
            "ix_id": ix["id"],
            "nombre": ix["name"],
            "nombre_largo": ix.get("name_long"),
            "ciudad": ix["city"],
            "web": ix.get("website"),
            "n_redes": ix.get("net_count"),
        }
    )
    ixp["lat"] = ixp["ix_id"].map(pos["latitude"])
    ixp["lon"] = ixp["ix_id"].map(pos["longitude"])
    guardar(
        ixp,
        c,
        "puntos_neutros_ixp",
        "Puntos neutros de Internet (IXP) en España.",
        "PeeringDB",
        {
            "lat": "Latitud (media de los CPDs donde está presente)",
            "n_redes": "Redes conectadas",
        },
    )

    lp = leer_json(raw("cables_submarinos", "landing_points.geojson"))["features"]
    cab = leer_json(raw("cables_submarinos", "cables.geojson"))["features"]
    am = pd.DataFrame(
        [
            {
                "id": f["properties"]["id"],
                "nombre": f["properties"]["name"],
                "lon": f["geometry"]["coordinates"][0],
                "lat": f["geometry"]["coordinates"][1],
            }
            for f in lp
        ]
    )
    am = am[am["lat"].between(26, 45) & am["lon"].between(-19, 6)]  # España y entorno
    am["pais"] = am["nombre"].str.split(",").str[-1].str.strip()
    guardar(
        am,
        c,
        "cables_submarinos_amarres",
        "Puntos de amarre de cables submarinos en España y su entorno (PT, FR, Marruecos...).",
        "TeleGeography Submarine Cable Map (CC BY-SA 4.0)",
    )
    guardar(
        pd.DataFrame(
            [
                {"id": f["properties"]["id"], "nombre": f["properties"]["name"]}
                for f in cab
            ]
        ).drop_duplicates("id"),
        c,
        "cables_submarinos_lista",
        "Lista mundial de cables submarinos.",
        "TeleGeography Submarine Cable Map (CC BY-SA 4.0)",
    )


def logistica():
    c = "07_logistica"
    capas = {
        "autopista_salidas": (
            "salidas_autopista",
            "Salidas/enlaces de autopista y autovía",
            ["ref", "name"],
        ),
        "aeropuertos": (
            "aeropuertos",
            "Aeropuertos con código IATA",
            ["name", "iata", "icao"],
        ),
        "puertos": (
            "puertos",
            "Puertos comerciales e industriales",
            ["name", "port", "cargo"],
        ),
        "ferrocarril_mercancias": (
            "ferrocarril_playas_vias",
            "Playas de vías y terminales ferroviarias",
            ["name", "service", "operator"],
        ),
    }
    for capa, (nombre, desc, etiquetas) in capas.items():
        d = puntos_osm(capa)
        if d is None:
            print(f"  ! falta la capa OSM {capa}")
            continue
        cols = ["osm_id", "lat", "lon"] + [e for e in etiquetas if e in d]
        guardar(
            d[cols].rename(columns={"name": "nombre"}),
            c,
            nombre,
            desc + " (OpenStreetMap).",
            F_OSM,
        )


def riesgos():
    filas = []
    for p in sorted(glob.glob(str(raw("sismicidad", "*", "eventos_*.json")))):
        for e in leer_json(p):
            filas.append(
                {
                    "id": e.get("unid") or e.get("id"),
                    "fecha_hora_utc": (e.get("time") or "")[:19],
                    "lat": e.get("lat"),
                    "lon": e.get("lon"),
                    "profundidad_km": e.get("depth"),
                    "magnitud": e.get("mag"),
                    "tipo_magnitud": e.get("magtype"),
                    "region": e.get("flynn_region"),
                }
            )
    df = pd.DataFrame(filas).drop_duplicates("id")
    guardar(
        df.sort_values("fecha_hora_utc"),
        "08_riesgos",
        "terremotos",
        "Terremotos de magnitud ≥2 desde 2000 (Península, Baleares y Canarias, con márgenes).",
        "EMSC, servicio FDSN (integra el catálogo del IGN)",
        {
            "profundidad_km": "Profundidad (km)",
            "magnitud": "Magnitud",
            "region": "Región Flinn-Engdahl",
        },
    )


def ambiental():
    import geopandas as gpd

    zp = raw("natura2000", "PS.Natura2000_2025_gml.zip")
    if not zp.exists():
        print("  ! falta Natura 2000")
        return
    c = "09_ambiental"
    nat = gpd.read_file(f"/vsizip/{zp.as_posix()}/PS.Natura2000_p_2025.gml")
    nat = nat[["localId", "text", "legalFoundationDate", "geometry"]].rename(
        columns={
            "localId": "codigo",
            "text": "nombre",
            "legalFoundationDate": "fecha_designacion",
        }
    )
    nat = nat.to_crs(3035)
    nat["geometry"] = nat.geometry.make_valid()
    nat["area_km2"] = (nat.area / 1e6).round(3)
    guardar(
        pd.DataFrame(nat.drop(columns="geometry")),
        c,
        "natura2000_espacios",
        "Espacios de la Red Natura 2000 (LIC/ZEC y ZEPA).",
        "MITECO, Red Natura 2000 (2025)",
    )

    mun = municipios_gdf().to_crs(3035)
    mun["geometry"] = mun.geometry.make_valid()
    mun["area"] = mun.area
    # Intersección por pares municipio × espacio (usa el índice espacial) y después unión de
    # los trozos dentro de cada municipio, porque LIC y ZEPA se solapan y no hay que contar
    # dos veces la misma superficie. Antes se intersectaba contra la unión de toda la red
    # (un único polígono gigante) y tardaba más de 20 minutos.
    trozos = gpd.overlay(
        mun[["mun_code", "geometry"]],
        nat[["codigo", "geometry"]],
        how="intersection",
        keep_geom_type=True,
    )
    trozos = trozos.dissolve(by="mun_code")
    pct = pd.DataFrame({"sup": trozos.area}).join(mun.set_index("mun_code")["area"])
    n = gpd.sjoin(
        mun[["mun_code", "geometry"]],
        nat[["codigo", "geometry"]],
        predicate="intersects",
    )
    out = pd.DataFrame({"mun_code": mun["mun_code"]})
    out["superficie_natura_km2"] = (
        out["mun_code"].map(pct["sup"] / 1e6).fillna(0).round(3)
    )
    out["pct_superficie_natura"] = (
        out["mun_code"]
        .map(100 * pct["sup"] / pct["area"])
        .fillna(0)
        .clip(0, 100)
        .round(2)
    )
    out["n_espacios_natura"] = (
        out["mun_code"]
        .map(n.groupby("mun_code")["codigo"].nunique())
        .fillna(0)
        .astype(int)
    )
    out["espacios_natura"] = out["mun_code"].map(
        n.groupby("mun_code")["codigo"].apply(lambda s: ";".join(sorted(set(s))))
    )
    guardar(
        out,
        c,
        "natura2000_por_municipio",
        "Superficie de cada municipio dentro de la Red Natura 2000 (restricción ambiental).",
        "MITECO, Red Natura 2000 (2025) × límites municipales IGN",
        {
            "superficie_natura_km2": "km² del término dentro de Natura 2000",
            "pct_superficie_natura": "% del término dentro de Natura 2000",
            "n_espacios_natura": "Nº de espacios que tocan el municipio",
            "espacios_natura": "Códigos de esos espacios",
        },
    )


def main():
    telecom()
    logistica()
    riesgos()
    ambiental()


if __name__ == "__main__":
    main()
