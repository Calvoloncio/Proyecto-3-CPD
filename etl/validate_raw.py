"""Valida los datos de data/raw/: cobertura, nulos, rangos y coherencia entre fuentes.

    python -m etl.validate_raw

Cada comprobación imprime OK / AVISO / ERROR. Usa Vielha e Mijaran (25243) como
municipio de control, ya que es el caso de prueba del proyecto.
"""

import csv
import io
import json
import statistics
import zipfile
from collections import Counter

from config.enums import Fuente
from config.settings import INE_PADRON_TABLAS, RAW_DIR, REE_ANIOS, REE_CCAA

CONTROL = "25243"  # Vielha e Mijaran
resultados = []


def check(fuente, ok, msg, aviso=False):
    estado = "OK" if ok else ("AVISO" if aviso else "ERROR")
    resultados.append((fuente, estado, msg))
    print(f"[{estado:5}] {fuente:11} {msg}")


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _code(v):
    return v[0] if isinstance(v, list) else v


def validar_municipios():
    path = RAW_DIR / Fuente.MUNICIPIOS.value / "municipios.geojson"
    if not path.exists():
        return check("municipios", False, "no descargado"), set()
    feats = _load(path)["features"]
    codes = [_code(f["properties"]["mun_code"]) for f in feats]
    unicos = set(codes)
    check(
        "municipios",
        8100 <= len(unicos) <= 8250,
        f"{len(feats)} polígonos, {len(unicos)} códigos únicos (España tiene ~8.130 municipios)",
    )
    sin_punto = [
        c
        for f, c in zip(feats, codes, strict=False)
        if not f["properties"].get("geo_point_2d")
    ]
    check("municipios", not sin_punto, f"{len(sin_punto)} sin centroide")
    fuera = [
        c
        for f, c in zip(feats, codes, strict=False)
        if (p := f["properties"].get("geo_point_2d"))
        and not (27 <= p["lat"] <= 44 and -18.5 <= p["lon"] <= 4.5)
    ]
    check("municipios", not fuera, f"{len(fuera)} centroides fuera de España")
    # 53xxx = territorios compartidos (ledanías, facerías...), 54xxx = plazas de soberanía:
    # no son municipios y se excluyen en la limpieza.
    no_municipio = {c for c in unicos if c[:2] in ("53", "54")}
    check(
        "municipios",
        True,
        f"{len(no_municipio)} códigos 53/54 (territorios no municipales) a excluir",
    )
    duplicados = [c for c, n in Counter(codes).items() if n > 1]
    check(
        "municipios",
        len(duplicados) < 20,
        f"{len(duplicados)} códigos con polígono partido (fusionar)",
        aviso=True,
    )
    unicos -= no_municipio
    provincias = {c[:2] for c in unicos}
    check(
        "municipios",
        len(provincias) == 52,
        f"{len(provincias)} provincias, {len(unicos)} municipios",
    )
    check("municipios", CONTROL in unicos, f"municipio de control {CONTROL} presente")
    return unicos


def validar_ine(codigos_municipios):
    files = sorted((RAW_DIR / Fuente.INE_PADRON.value).glob("padron_tabla_*.json"))
    check(
        "ine",
        len(files) == len(INE_PADRON_TABLAS),
        f"{len(files)}/{len(INE_PADRON_TABLAS)} tablas provinciales",
    )
    poblacion, anios = {}, Counter()
    for f in files:
        for s in _load(f):
            meta = {m["T3_Variable"]: m for m in s.get("MetaData", [])}
            if "Municipios" not in meta or meta.get("Sexo", {}).get("Codigo") != "0":
                continue
            datos = sorted(s["Data"], key=lambda d: d["Anyo"])
            poblacion[meta["Municipios"]["Codigo"]] = datos
            anios.update(d["Anyo"] for d in datos)
    check("ine", len(poblacion) > 8000, f"{len(poblacion)} municipios con población")
    if anios:
        check("ine", True, f"años disponibles {min(anios)}-{max(anios)}")
    if codigos_municipios:
        sin_pob = codigos_municipios - set(poblacion)
        check(
            "ine",
            len(sin_pob) < 20,
            f"{len(sin_pob)} municipios del mapa sin población en el INE: {sorted(sin_pob)[:10]}",
            aviso=True,
        )
    nulos = sum(1 for d in poblacion.values() for x in d if x["Valor"] is None)
    check("ine", nulos < 500, f"{nulos} valores nulos de población", aviso=True)
    if CONTROL in poblacion:
        ult = poblacion[CONTROL][-1]
        check(
            "ine",
            3000 < ult["Valor"] < 10000,
            f"Vielha e Mijaran: {ult['Valor']:.0f} hab. ({ult['Anyo']})",
        )
    total = sum(d[-1]["Valor"] or 0 for d in poblacion.values())
    check(
        "ine",
        45e6 < total < 52e6,
        f"suma de municipios = {total / 1e6:.1f} M hab. (España ~49 M)",
    )


def validar_ree():
    base = RAW_DIR / Fuente.REE.value
    if not base.exists():
        return check("ree", False, "no descargado")
    dem = list((base / "demanda").glob("*.json"))
    esperados = len(REE_ANIOS) * (len(REE_CCAA) + 1)
    check(
        "ree",
        len(dem) >= esperados * 0.9,
        f"{len(dem)}/{esperados} ficheros de demanda",
        aviso=True,
    )
    ren = list((base / "generacion").glob("*.json"))
    check(
        "ree",
        len(ren) >= esperados * 0.8,
        f"{len(ren)}/{esperados} ficheros de renovables",
        aviso=True,
    )
    precios = sorted((base / "precios").glob("*.json"))
    check(
        "ree",
        len(precios) >= len(REE_ANIOS) * 12 * 0.9,
        f"{len(precios)} meses de precio spot",
        aviso=True,
    )
    # Coherencia: la suma anual de demanda de Cataluña debería rondar 45-50 TWh
    f = base / "demanda" / "evolucion_2024_9.json"
    if f.exists():
        vals = _load(f)["data"]["included"][0]["attributes"]["values"]
        twh = sum(v["value"] for v in vals) / 1e6
        check("ree", 40 < twh < 55, f"demanda Cataluña 2024 = {twh:.1f} TWh")
    spot = []
    for p in precios:
        for inc in _load(p).get("included", []):
            if "spot" in inc["attributes"]["title"].lower():
                spot += [v["value"] for v in inc["attributes"]["values"]]
    if spot:
        check(
            "ree",
            -10 < statistics.mean(spot) < 300,
            f"precio spot medio {statistics.mean(spot):.1f} €/MWh ({len(spot)} horas)",
        )


def validar_openmeteo(codigos_municipios):
    base = RAW_DIR / Fuente.OPEN_METEO.value
    if not (base / "celdas.json").exists():
        return check("open_meteo", False, "no descargado")
    celdas = _load(base / "celdas.json")
    cubiertos = {m for c in celdas.values() for m in c["municipios"]}
    check(
        "open_meteo",
        not codigos_municipios or cubiertos >= codigos_municipios,
        f"{len(celdas)} celdas cubren {len(cubiertos)} municipios",
    )
    registros = [r for f in sorted(base.glob("*/lote_*.json")) for r in _load(f)]
    check(
        "open_meteo",
        len(registros) == len(celdas),
        f"{len(registros)}/{len(celdas)} celdas con datos (año 2024)",
        aviso=True,
    )
    for r in registros:
        tm = [t for t in r["daily"]["temperature_2m_mean"] if t is not None]
        if len(tm) < 300 or not -5 < statistics.mean(tm) < 30:
            check(
                "open_meteo",
                False,
                f"celda {r['celda']}: serie incompleta o fuera de rango",
            )
            break
    else:
        if registros:
            medias = [
                statistics.mean(
                    t for t in r["daily"]["temperature_2m_mean"] if t is not None
                )
                for r in registros
            ]
            check(
                "open_meteo",
                True,
                f"temperatura media anual por celda: {min(medias):.1f} a {max(medias):.1f} °C",
            )
    viel = next(
        (r for r in registros if CONTROL in celdas[r["celda"]]["municipios"]), None
    )
    if viel:
        tm = statistics.mean(viel["daily"]["temperature_2m_mean"])
        check(
            "open_meteo",
            True,
            f"celda de Vielha {viel['celda']} (elev. modelo {viel.get('elevation')} m): "
            f"Tmedia {tm:.1f} °C",
        )


def validar_peeringdb():
    base = RAW_DIR / Fuente.PEERINGDB.value
    ix, fac = _load(base / "ix_es.json"), _load(base / "fac_es.json")
    check("peeringdb", len(ix) >= 10, f"{len(ix)} puntos neutros (IXP)")
    con_coord = [f for f in fac if f.get("latitude") and f.get("longitude")]
    check(
        "peeringdb",
        len(con_coord) / max(len(fac), 1) > 0.9,
        f"{len(con_coord)}/{len(fac)} CPDs con coordenadas",
    )
    ciudades = Counter(f["city"] for f in fac).most_common(3)
    check("peeringdb", True, f"ciudades con más CPDs: {ciudades}")


def validar_osm():
    base = RAW_DIR / Fuente.OSM.value
    minimos = {
        "subestaciones": 1500,
        "centrales": 1000,
        "autopista_salidas": 3000,
        "aeropuertos": 30,
        "puertos": 20,
        "data_centers": 10,
        "embalses": 300,
        "ferrocarril_mercancias": 50,
    }
    for capa, minimo in minimos.items():
        f = base / f"{capa}.json"
        if not f.exists():
            check("osm", False, f"{capa}: no descargado")
            continue
        els = _load(f)
        con_coord = sum(1 for e in els if "lat" in e or "center" in e)
        check(
            "osm",
            len(els) >= minimo and con_coord == len(els),
            f"{capa}: {len(els)} elementos, {con_coord} con coordenadas",
            aviso=True,
        )
    f = base / "subestaciones.json"
    if f.exists():
        kv = Counter(e["tags"].get("voltage", "").split(";")[0] for e in _load(f))
        check("osm", True, f"subestaciones por tensión (V): {dict(kv.most_common(6))}")


def validar_aqueduct():
    f = RAW_DIR / Fuente.AQUEDUCT.value / "aqueduct40.zip"
    if not f.exists():
        return check("aqueduct", False, "no descargado")
    with zipfile.ZipFile(f) as z:
        nombres = z.namelist()
        corrupto = z.testzip()
    check("aqueduct", corrupto is None, f"ZIP íntegro, {len(nombres)} ficheros")
    csv_base = next(
        (n for n in nombres if n.endswith(".csv") and "baseline_annual" in n), None
    )
    check("aqueduct", csv_base is not None, f"CSV baseline anual: {csv_base}")
    if csv_base:
        with zipfile.ZipFile(f) as z, z.open(csv_base) as fh:
            filas = [
                r
                for r in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8"))
                if r["gid_0"] == "ESP"
            ]
        nodata = sum(1 for r in filas if float(r["bws_score"]) < 0)
        check(
            "aqueduct",
            len(filas) > 200,
            f"{len(filas)} unidades (subcuenca × CCAA) en España",
        )
        # -9999 = sin dato. Si no se filtra, hunde las medias y falsea el estrés hídrico.
        check(
            "aqueduct",
            True,
            f"{nodata} filas con bws_score = -9999 (sin dato) -> tratar como nulo",
            aviso=nodata > 0,
        )


def validar_ree_capacidad():
    base = RAW_DIR / Fuente.REE_CAPACIDAD.value
    csvs = sorted(base.glob("*GRT_demanda.csv")) if base.exists() else []
    if not csvs:
        return check("ree_capac", False, "no descargado")
    ultimo = csvs[-1]
    filas = ultimo.read_text(encoding="utf-8-sig").splitlines()
    nudos = [f for f in filas[2:] if f.split(";")[0].strip()]
    check(
        "ree_capac",
        len(nudos) > 500,
        f"{ultimo.name}: {len(nudos)} nudos ({len(csvs)} publicaciones guardadas)",
    )


def validar_elevacion(codigos_municipios):
    f = RAW_DIR / Fuente.ELEVACION.value / "elevacion_centroides.json"
    if not f.exists():
        return check("elevacion", False, "no descargado")
    d = _load(f)
    faltan = codigos_municipios - set(d)
    check(
        "elevacion",
        len(faltan) == 0,
        f"{len(d)} municipios con altitud, faltan {len(faltan)}",
        aviso=True,
    )
    elevs = [v["elevacion_m"] for v in d.values() if v["elevacion_m"] is not None]
    check(
        "elevacion",
        -10 <= min(elevs) and max(elevs) <= 3500,
        f"rango {min(elevs):.0f}-{max(elevs):.0f} m",
    )
    if CONTROL in d:
        check(
            "elevacion",
            800 <= d[CONTROL]["elevacion_m"] <= 2500,
            f"Vielha (centroide del término): {d[CONTROL]['elevacion_m']:.0f} m",
        )


def validar_sismicidad():
    base = RAW_DIR / Fuente.SISMICIDAD.value
    files = sorted(base.glob("*/eventos_*.json")) if base.exists() else []
    if not files:
        return check("sismicidad", False, "no descargado")
    total = sum(len(_load(f)) for f in files)
    check(
        "sismicidad", total > 10000, f"{len(files)} ficheros zona×año, {total} eventos"
    )
    vacios = [f"{f.parent.name}/{f.stem}" for f in files if not _load(f)]
    check("sismicidad", not vacios, f"ficheros sin eventos: {vacios[:5]}", aviso=True)


def validar_cables():
    f = RAW_DIR / Fuente.CABLES_SUBMARINOS.value / "landing_points.geojson"
    if not f.exists():
        return check("cables", False, "no descargado")
    feats = _load(f)["features"]
    es = [
        x
        for x in feats
        if (lon := x["geometry"]["coordinates"][0]) is not None
        and (-18.5 <= lon <= 4.5)
        and (27 <= x["geometry"]["coordinates"][1] <= 44)
    ]
    check(
        "cables",
        len(es) >= 10,
        f"{len(feats)} puntos de amarre global, ~{len(es)} en el área de España",
    )


def validar_sepe():
    files = sorted((RAW_DIR / Fuente.SEPE_PARO.value).glob("paro_municipios_*.csv"))
    check("sepe", len(files) >= 2, f"{len(files)} años: {[f.stem[-4:] for f in files]}")


def validar_eurostat():
    f = RAW_DIR / Fuente.EUROSTAT_PRECIOS.value / "nrg_pc_205.json"
    if not f.exists():
        return check("eurostat", False, "no descargado")
    d = _load(f)
    check(
        "eurostat",
        len(d.get("value", {})) > 100,
        f"nrg_pc_205: {len(d['value'])} valores, países {list(d['dimension']['geo']['category']['index'])}",
    )


def validar_natura():
    zips = sorted((RAW_DIR / Fuente.NATURA2000.value).glob("*.zip"))
    if not zips:
        return check("natura2000", False, "no descargado")
    with zipfile.ZipFile(zips[-1]) as z:
        corrupto = z.testzip()
        gml = [n for n in z.namelist() if n.lower().endswith(".gml")]
    check(
        "natura2000",
        corrupto is None and gml,
        f"{zips[-1].name} íntegro, GML: {gml[:4]}",
    )


def _ine_csv_municipios(path, columna_indicador=None):
    """Códigos de municipio (filas sin distrito ni sección) de un CSV masivo del INE."""
    # Los CSV masivos del INE vienen en UTF-8 con BOM. La 1.ª columna es siempre el
    # municipio, aunque su nombre cambie ("Municipios", "Municipios de 500 habitantes o más"...).
    codigos, indicadores = set(), Counter()
    truncado = False
    with open(path, encoding="utf-8-sig", newline="") as fh:
        r = csv.reader(fh, delimiter=";")
        cab = next(r)
        for fila in r:
            if len(fila) != len(cab):  # fila cortada: la descarga no terminó
                truncado = True
                continue
            d = dict(zip(cab, fila, strict=False))
            if d.get("Distritos") or d.get("Secciones"):
                continue
            mun = fila[0][:5]
            if mun.isdigit():
                codigos.add(mun)
                if columna_indicador:
                    indicadores[d.get(columna_indicador, "")] += 1
    if truncado:
        check(
            "ine",
            False,
            f"{path.name}: tiene filas incompletas (descarga truncada, relanzar)",
        )
    return codigos, indicadores


def validar_ine_extra(codigos_municipios):
    base = RAW_DIR / Fuente.INE_ADRH.value
    for f in sorted(base.glob("*.csv")) if base.exists() else []:
        col = (
            "Indicadores de renta media"
            if "renta" in f.name
            else "Indicadores demográficos"
        )
        cods, ind = _ine_csv_municipios(f, col)
        check(
            "ine_adrh",
            len(cods) > 7500,
            f"{f.name}: {len(cods)} municipios; indicadores: {list(ind)[:4]}",
        )
        check(
            "ine_adrh",
            len(codigos_municipios - cods) < 300,
            f"{len(codigos_municipios - cods)} municipios sin dato (el INE oculta los muy pequeños)",
            aviso=True,
        )
    files = sorted((RAW_DIR / Fuente.INE_CENSO.value).glob("*.csv"))
    cods = set().union(*(_ine_csv_municipios(f)[0] for f in files)) if files else set()
    check(
        "ine_censo",
        len(cods) > 7000,
        f"{len(files)} tablas de estudios, {len(cods)} municipios (>=50 hab.)",
    )


def validar_embalses():
    f = RAW_DIR / Fuente.EMBALSES.value / "BD-Embalses.zip"
    if not f.exists():
        return check("embalses", False, "no descargado")
    with zipfile.ZipFile(f) as z:
        check("embalses", z.testzip() is None, f"ZIP íntegro: {z.namelist()}")


def validar_nasa_power():
    base = RAW_DIR / Fuente.NASA_POWER.value
    files = sorted(base.glob("celda_*.json")) if base.exists() else []
    celdas = _load(RAW_DIR / Fuente.OPEN_METEO.value / "celdas.json")
    check(
        "nasa_power",
        len(files) == len(celdas),
        f"{len(files)}/{len(celdas)} celdas descargadas",
    )
    if files:
        p = _load(files[0])["parameter"]
        tmax = [v for v in p["T2M_MAX"].values() if v > -900]  # -999 = sin dato
        check(
            "nasa_power",
            len(tmax) > 12000 and max(tmax) < 50,
            f"{files[0].stem}: {len(tmax)} días, Tmáx histórica {max(tmax):.1f} °C",
        )


def main():
    codigos = validar_municipios() or set()
    validar_ine(codigos)
    validar_ree()
    validar_openmeteo(codigos)
    validar_peeringdb()
    validar_osm()
    validar_aqueduct()
    validar_ree_capacidad()
    validar_elevacion(codigos)
    validar_sismicidad()
    validar_cables()
    validar_sepe()
    validar_eurostat()
    validar_natura()
    validar_ine_extra(codigos)
    validar_embalses()
    validar_nasa_power()
    errores = sum(1 for r in resultados if r[1] == "ERROR")
    avisos = sum(1 for r in resultados if r[1] == "AVISO")
    print(
        f"\nResumen: {len(resultados)} comprobaciones, {errores} errores, {avisos} avisos"
    )


if __name__ == "__main__":
    main()
