"""00_maestro: tabla maestra de municipios (una fila por código INE) y sus polígonos."""

import pandas as pd

from config.settings import CLEAN_DIR, SILVER_DIR
from etl.clean import common
from etl.clean.common import (
    INE_A_REE,
    guardar,
    leer_json,
    municipios_gdf,
    raw,
    registrar_extra,
)

CARPETA = "00_maestro"


def main():
    import geopandas as gpd

    gdf_raw = gpd.read_file(raw("municipios", "municipios.geojson"))
    gdf_raw = gdf_raw[
        gdf_raw["mun_code"].str.match(r"^\d{5}$")
        & ~gdf_raw["mun_code"].str[:2].isin(["53", "54"])
    ]
    atributos = (
        gdf_raw.drop(columns="geometry")
        .drop_duplicates("mun_code")
        .set_index("mun_code")[
            ["mun_name", "prov_code", "prov_name", "acom_code", "acom_name"]
        ]
    )

    gdf = municipios_gdf()  # polígonos ya fusionados por mun_code
    # Superficie en una proyección de áreas iguales (ETRS89-LAEA)
    area = gdf.to_crs(3035).area / 1e6
    # Punto representativo: siempre dentro del polígono (el centroide puede caer fuera)
    rep = gdf.representative_point()

    df = pd.DataFrame(
        {
            "mun_code": gdf["mun_code"],
            "area_km2": area.round(3).to_numpy(),
            "lat": rep.y.round(5).to_numpy(),
            "lon": rep.x.round(5).to_numpy(),
        }
    )
    df = df.join(atributos, on="mun_code").rename(
        columns={"acom_code": "ccaa_code", "acom_name": "ccaa_name"}
    )
    df["ree_geo_id"] = df["ccaa_code"].map(INE_A_REE)

    # Altitud (Copernicus DEM vía Open-Meteo) del centroide
    elev = leer_json(raw("elevacion", "elevacion_centroides.json"))
    df["elevacion_m"] = df["mun_code"].map(
        {k: v["elevacion_m"] for k, v in elev.items()}
    )

    # Celda climática de 0,5° asignada a cada municipio
    celdas = leer_json(raw("open_meteo", "celdas.json"))
    m2c = {m: c for c, info in celdas.items() for m in info["municipios"]}
    df["celda_clima"] = df["mun_code"].map(m2c)

    cols = [
        "mun_code",
        "mun_name",
        "prov_code",
        "prov_name",
        "ccaa_code",
        "ccaa_name",
        "ree_geo_id",
        "lat",
        "lon",
        "area_km2",
        "elevacion_m",
        "celda_clima",
    ]
    df = df[cols].sort_values("mun_code")
    guardar(
        df,
        CARPETA,
        "municipios",
        "Tabla maestra: un registro por municipio. Clave de unión de todo el paquete.",
        "IGN vía Opendatasoft georef-spain-municipio (2022); altitud Copernicus DEM (Open-Meteo)",
        {
            "mun_code": "Código INE del municipio (5 dígitos, texto)",
            "mun_name": "Nombre del municipio",
            "prov_code": "Código INE de provincia (2 dígitos)",
            "prov_name": "Provincia",
            "ccaa_code": "Código INE de comunidad autónoma (2 dígitos)",
            "ccaa_name": "Comunidad autónoma",
            "ree_geo_id": "Id de la CCAA en Red Eléctrica (une con 03_energia)",
            "lat": "Latitud de un punto interior del término municipal (WGS84)",
            "lon": "Longitud de un punto interior del término municipal (WGS84)",
            "area_km2": "Superficie del término municipal (km²)",
            "elevacion_m": "Altitud del centroide (m)",
            "celda_clima": "Celda de 0,5° de 05_clima asignada al municipio (lat_lon del centro)",
        },
    )

    # Polígonos simplificados (~100 m) para mapas en Streamlit / Power BI: GeoParquet en Plata
    # y, si se exporta a CSV, también GeoJSON (los CSV no guardan geometrías).
    geo = gdf.merge(
        df[["mun_code", "mun_name", "prov_name", "ccaa_name"]], on="mun_code"
    )
    geo["geometry"] = geo.geometry.simplify(0.001, preserve_topology=True)
    dest = SILVER_DIR / CARPETA / "municipios_geo.parquet"
    geo.to_parquet(dest, index=False, compression="zstd")
    registrar_extra(
        f"{CARPETA}/municipios_geo.parquet",
        "Polígonos municipales simplificados (tolerancia ~100 m) para mapas (GeoParquet, EPSG:4326)",
        "IGN vía Opendatasoft",
        len(geo),
    )
    print(f"  -> {CARPETA}/municipios_geo.parquet ({dest.stat().st_size / 1e6:.1f} MB)")
    if common.EXPORTAR_CSV:
        gj = CLEAN_DIR / CARPETA / "municipios.geojson"
        gj.parent.mkdir(parents=True, exist_ok=True)
        geo.to_file(gj, driver="GeoJSON", COORDINATE_PRECISION=5)


if __name__ == "__main__":
    main()
