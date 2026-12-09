"""03_energia: Red Eléctrica (demanda, generación, renovables, CO2, precio), capacidad de
acceso por nudo, subestaciones y centrales de OSM, y precios europeos (Eurostat)."""

import csv
import glob
import itertools
import re
from pathlib import Path

import pandas as pd

from config.settings import REE_CCAA, REE_PENINSULAR_ID
from etl.clean.common import guardar, leer_json, normalizar, puntos_osm, raw

CARPETA = "03_energia"
NOMBRES_REE = {**REE_CCAA, REE_PENINSULAR_ID: "Peninsular"}
F_REE = "Red Eléctrica, REData (apidatos.ree.es)"


def _valores_ree(path):
    """Fichero de REData -> filas (geo_id, serie, tipo, fecha, valor, porcentaje)."""
    d = leer_json(path)
    geo_id = d.get("geo_id") if isinstance(d, dict) and "geo_id" in d else None
    datos = d["data"] if geo_id is not None else d
    for inc in datos.get("included", []):
        a = inc["attributes"]
        for v in a.get("values", []):
            yield (
                geo_id,
                a["title"],
                a.get("type"),
                v["datetime"][:10],
                v.get("value"),
                v.get("percentage"),
            )


def _tabla(patron):
    filas = [
        f
        for p in sorted(glob.glob(str(raw("ree", *patron.split("/")))))
        for f in _valores_ree(p)
    ]
    df = pd.DataFrame(
        filas, columns=["ree_geo_id", "serie", "tipo", "fecha", "valor", "porcentaje"]
    )
    df["ccaa"] = df["ree_geo_id"].map(NOMBRES_REE)
    return df


def ree():
    dem = _tabla("demanda/evolucion_*.json")
    dem = dem.drop_duplicates(["ree_geo_id", "fecha"])[
        ["ree_geo_id", "ccaa", "fecha", "valor"]
    ]
    guardar(
        dem.rename(columns={"valor": "demanda_mwh"}).sort_values(
            ["ree_geo_id", "fecha"]
        ),
        CARPETA,
        "demanda_electrica_ccaa_mensual",
        "Demanda eléctrica mensual por CCAA (serie para el forecasting a 10 años).",
        F_REE,
        {
            "ree_geo_id": "Id de la CCAA en REE (ver 00_maestro)",
            "ccaa": "Comunidad autónoma o sistema",
            "fecha": "Mes",
            "demanda_mwh": "Demanda eléctrica (MWh)",
        },
    )

    gen = _tabla("generacion/estructura-generacion_*.json")
    gen = gen.drop_duplicates(["ree_geo_id", "fecha", "serie"])
    gen = gen.rename(
        columns={
            "serie": "tecnologia",
            "tipo": "renovable",
            "valor": "generacion_mwh",
            "porcentaje": "cuota",
        }
    )
    gen["renovable"] = gen["renovable"].map(
        {"Renovable": "si", "No-Renovable": "no", "total": "total"}
    )
    guardar(
        gen[
            [
                "ree_geo_id",
                "ccaa",
                "fecha",
                "tecnologia",
                "renovable",
                "generacion_mwh",
                "cuota",
            ]
        ].sort_values(["ree_geo_id", "fecha", "tecnologia"]),
        CARPETA,
        "generacion_ccaa_mensual",
        "Generación eléctrica mensual por tecnología y CCAA ('Generación total' = suma).",
        F_REE,
        {
            "tecnologia": "Tecnología (eólica, solar, ciclo combinado...)",
            "renovable": "si / no / total",
            "generacion_mwh": "Energía generada (MWh)",
            "cuota": "Fracción sobre la generación total del mes (0-1)",
        },
    )

    # % renovable anual por CCAA = renovable / total del año
    anual = gen.assign(anio=gen["fecha"].str[:4].astype(int))
    tot = (
        anual[anual["tecnologia"] == "Generación total"]
        .groupby(["ree_geo_id", "ccaa", "anio"])["generacion_mwh"]
        .sum()
    )
    ren = (
        anual[anual["renovable"] == "si"]
        .groupby(["ree_geo_id", "ccaa", "anio"])["generacion_mwh"]
        .sum()
    )
    pct = pd.DataFrame(
        {"generacion_total_mwh": tot, "generacion_renovable_mwh": ren}
    ).reset_index()
    pct["pct_renovable"] = (
        100 * pct["generacion_renovable_mwh"] / pct["generacion_total_mwh"]
    ).round(2)
    guardar(
        pct,
        CARPETA,
        "renovables_ccaa_anual",
        "Generación total y renovable anual por CCAA y % renovable.",
        F_REE,
        {
            "anio": "Año",
            "generacion_total_mwh": "Generación total (MWh)",
            "generacion_renovable_mwh": "Generación renovable (MWh)",
            "pct_renovable": "% de la generación que es renovable",
        },
    )

    co2 = _tabla("emisiones/co2_*.json").drop_duplicates(["fecha", "serie"])
    co2 = co2.pivot_table(
        index="fecha", columns="serie", values="valor", aggfunc="first"
    ).reset_index()
    co2.columns.name = None
    co2 = co2.rename(
        columns={
            "Total tCO2 eq.": "emisiones_total_tco2",
            "tCO2 eq./MWh": "factor_emision_tco2_mwh",
        }
    )
    otras = [
        c
        for c in co2.columns
        if c not in ("fecha", "emisiones_total_tco2", "factor_emision_tco2_mwh")
    ]
    co2 = co2.rename(
        columns={
            c: "emisiones_" + normalizar(c).lower().replace(" ", "_") + "_tco2"
            for c in otras
        }
    )
    guardar(
        co2,
        CARPETA,
        "emisiones_co2_nacional_mensual",
        "Emisiones de CO2 de la generación eléctrica y factor de emisión (nacional, mensual). "
        "Huella del CPD = consumo (MWh) × factor.",
        F_REE,
        {
            "fecha": "Mes",
            "emisiones_total_tco2": "Emisiones totales (t CO2 eq.)",
            "factor_emision_tco2_mwh": "Factor de emisión del mix (t CO2 eq. por MWh)",
        },
    )

    precios_spot()


# Id de la serie "Precio mercado spot" en REData. La misma respuesta trae también
# el PVPC (id 1001, tarifa regulada de hogares con peajes) desde junio de 2021.
ID_SPOT_REE = "600"


def precios_spot():
    """Precio horario del mercado diario (spot) y su resumen mensual."""
    # REE da la hora local con su desfase ("2024-10-27T02:00:00.000+02:00"). Se guarda en UTC:
    # en el cambio de hora de octubre las 02:00 aparecen dos veces (+02:00 y +01:00) y, con la
    # hora local sin zona, una de las dos se perdía al quitar duplicados.
    # Solo se lee la serie spot: antes se mezclaban spot y PVPC y, al quitar duplicados,
    # desde junio de 2021 quedaba el PVPC (unas 5 veces más caro en 2024).
    filas = []
    for p in sorted(glob.glob(str(raw("ree", "precios", "spot_*.json")))):
        for inc in leer_json(p).get("included", []):
            if str(inc.get("id")) != ID_SPOT_REE:
                continue
            for v in inc["attributes"]["values"]:
                filas.append((v["datetime"], v["value"]))
    spot = pd.DataFrame(filas, columns=["fecha_hora_utc", "precio_eur_mwh"])
    spot["fecha_hora_utc"] = pd.to_datetime(spot["fecha_hora_utc"], utc=True)
    spot = spot.drop_duplicates("fecha_hora_utc").sort_values("fecha_hora_utc")
    spot["fecha_hora_local"] = (
        spot["fecha_hora_utc"].dt.tz_convert("Europe/Madrid").dt.tz_localize(None)
    )
    guardar(
        spot[["fecha_hora_utc", "fecha_hora_local", "precio_eur_mwh"]],
        CARPETA,
        "precio_spot_horario",
        "Precio horario del mercado diario (spot) en España.",
        F_REE,
        {
            "fecha_hora_utc": "Inicio de la hora (UTC)",
            "fecha_hora_local": "Inicio de la hora, hora peninsular (en octubre una hora se repite)",
            "precio_eur_mwh": "Precio (€/MWh)",
        },
    )
    mes = spot["fecha_hora_local"].dt.strftime("%Y-%m-01")
    mens = spot.assign(fecha=mes).groupby("fecha")["precio_eur_mwh"]
    guardar(
        mens.agg(
            precio_medio_eur_mwh="mean",
            precio_min_eur_mwh="min",
            precio_max_eur_mwh="max",
        )
        .round(2)
        .reset_index(),
        CARPETA,
        "precio_spot_mensual",
        "Resumen mensual del precio spot.",
        F_REE,
        {
            "fecha": "Mes",
            "precio_medio_eur_mwh": "Precio medio (€/MWh)",
            "precio_min_eur_mwh": "Mínimo horario",
            "precio_max_eur_mwh": "Máximo horario",
        },
    )


# ------------------------------------------------------------ capacidad de acceso
def _cabecera_plana(filas):
    """Las 4 filas de cabecera del CSV de REE -> nombres de columna únicos."""
    n = max(len(f) for f in filas)
    nombres, ultimo = [], [""] * 4
    for i in range(n):
        partes = []
        for nivel, fila in enumerate(filas):
            v = fila[i].strip().replace("\n", " ") if i < len(fila) else ""
            if v:
                ultimo[nivel] = v
                for k in range(nivel + 1, 4):
                    ultimo[k] = ""
            partes.append(ultimo[nivel])
        nombres.append(" | ".join(p for p in partes if p))
    vistos = {}
    for i, nm in enumerate(nombres):
        vistos[nm] = vistos.get(nm, 0) + 1
        if vistos[nm] > 1:
            nombres[i] = f"{nm} ({vistos[nm]})"
    return nombres


def _num(v):
    v = (v or "").strip()
    try:
        return float(v.replace(".", "").replace(",", "."))
    except ValueError:
        return None


RUIDO_OSM = (
    r"\b(SUBESTACION|SUBESTACIO|ESTACION|SET|STR|ST|SE|DE|DEL|LA|LAS|LOS|EL|LES|ELS|REE|"
    r"ELECTRICA|TRANSFORMADORA|REPARTO|KV)\b"
)
# Comunidad autónoma tal como la escribe REE -> código INE (para el casado con municipios)
CCAA_REE = {
    "ANDALUCIA": "01",
    "ARAGON": "02",
    "PRINCIPADO DE ASTURIAS": "03",
    "ISLAS BALEARES": "04",
    "CANARIAS": "05",
    "CANTABRIA": "06",
    "CASTILLA Y LEON": "07",
    "CASTILLA LA MANCHA": "08",
    "CATALUNA": "09",
    "COMUNIDAD VALENCIANA": "10",
    "EXTREMADURA": "11",
    "GALICIA": "12",
    "COMUNIDAD DE MADRID": "13",
    "REGION DE MURCIA": "14",
    "COMUNIDAD FORAL DE NAVARRA": "15",
    "PAIS VASCO": "16",
    "LA RIOJA": "17",
    "CEUTA": "18",
    "MELILLA": "19",
}


def _limpiar(texto, ruido=None):
    t = normalizar(texto)
    if ruido:
        t = re.sub(ruido, " ", t)
    return " ".join(t.split())


def _geolocalizar_nudos(cap, subestaciones):
    """Coordenadas aproximadas de cada nudo de REE, que solo trae nombre y tensión.

    Por orden de confianza:
    1. nombre_osm:         nombre igual al de una subestación de OSM (misma tensión si la hay).
    2. nombre_osm_parecido: nombre de OSM muy parecido (difflib >= 0.88) o que lo contiene, con la
                           misma tensión (p. ej. "GATICA" ~ "GATIKA").
    3. municipio_homonimo: muchos nudos se llaman como su municipio ("LOUSAME 220"): se usa el
                           punto interior del municipio con ese nombre en la misma CCAA.
    """
    import difflib

    from etl.clean.common import municipios

    nombre = cap["nudo"].map(
        lambda s: re.sub(r"\s*\(.*?\)", "", re.sub(r"\s*\d+(?:[.,]\d+)?\s*$", "", s))
    )
    clave = nombre.map(lambda s: _limpiar(s, RUIDO_OSM))
    # Sufijos de isla/zona que REE añade ("BUENAVISTA GC", "ARICO2"): se prueban también sin ellos
    clave_corta = clave.map(
        lambda s: re.sub(r"(\s(GC|TF|LZ|FV|LP|IB)|\d+)$", "", s).strip()
    )

    sub = subestaciones.dropna(subset=["nombre"]).copy()
    sub["clave"] = sub["nombre"].map(lambda s: _limpiar(s, RUIDO_OSM))
    por_nombre = sub.groupby("clave")

    mun = municipios()
    mun = mun.assign(
        clave=mun["mun_name"].map(lambda s: _limpiar(re.split(r"[/,]", s)[0]))
    )
    mun_por_ccaa = {
        k: g.set_index("clave")[["lat", "lon"]] for k, g in mun.groupby("ccaa_code")
    }

    lat, lon, metodo = [], [], []
    for i, r in cap.iterrows():
        tension = r["tension_kv"]
        hallado = None
        for k in dict.fromkeys([clave[i], clave_corta[i]]):
            if k and k in por_nombre.groups:
                cand = por_nombre.get_group(k)
                misma = cand[cand["tension_max_kv"] == tension]
                cand = misma if not misma.empty else cand
                hallado = (cand["lat"].mean(), cand["lon"].mean(), "nombre_osm")
                break
        if hallado is None and len(clave_corta[i]) >= 4:
            misma_t = sub[sub["tension_max_kv"] == tension]
            k = clave_corta[i]
            cerca = difflib.get_close_matches(
                k, misma_t["clave"].unique(), n=1, cutoff=0.88
            )
            contiene = [
                c
                for c in misma_t["clave"].unique()
                if len(k) >= 6 and (k in c.split() or f" {k} " in f" {c} ")
            ]
            elegido = (
                cerca[0] if cerca else (contiene[0] if len(contiene) == 1 else None)
            )
            if elegido:
                c = misma_t[misma_t["clave"] == elegido]
                hallado = (c["lat"].mean(), c["lon"].mean(), "nombre_osm_parecido")
        if hallado is None:
            tabla = mun_por_ccaa.get(CCAA_REE.get(_limpiar(r["ccaa"])))
            if tabla is not None:
                for k in dict.fromkeys([_limpiar(nombre[i]), clave_corta[i]]):
                    if k in tabla.index:
                        fila = tabla.loc[[k]].iloc[0]
                        hallado = (fila["lat"], fila["lon"], "municipio_homonimo")
                        break
        lat.append(hallado[0] if hallado else None)
        lon.append(hallado[1] if hallado else None)
        metodo.append(hallado[2] if hallado else "sin_casar")
    return lat, lon, metodo


def capacidad_acceso(subestaciones):
    paths = sorted(glob.glob(str(raw("ree_capacidad", "*GRT_demanda.csv"))))
    if not paths:
        print("  ! falta la capacidad de acceso de REE: se omite")
        return None
    path = paths[-1]
    fecha = re.match(r"(\d{4})_(\d{2})_(\d{2})", Path(path).name)
    fecha = "-".join(fecha.groups()) if fecha else ""
    filas = list(csv.reader(open(path, encoding="utf-8-sig"), delimiter=";"))
    datos = [f for f in filas[4:] if f and f[0].strip()]

    completo = pd.DataFrame(
        [f + [""] * (len(filas[0]) - len(f)) for f in datos],
        columns=_cabecera_plana(filas[:4]),
    )
    completo.insert(0, "fecha_publicacion", fecha)
    guardar(
        completo,
        CARPETA,
        "capacidad_acceso_nudos_completo",
        "Tabla completa de capacidad de acceso de demanda de REE (todas las columnas; "
        "cabecera de 4 niveles aplanada con ' | ').",
        "Red Eléctrica, capacidad de acceso de demanda (Circular CNMC 1/2024)",
    )

    def col(f, i):
        return _num(f[i]) if i < len(f) else None

    res = []
    for f in datos:
        nombre = f[0].strip()
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*$", nombre)
        res.append(
            {
                "nudo": nombre,
                "cod_subestacion": f[1].strip(),
                "ccaa": f[2].strip(),
                "tension_kv": float(m.group(1).replace(",", ".")) if m else None,
                "capacidad_nodal_demanda_mw": col(f, 13),
                "margen_no_ocupado_demanda_mw": col(f, 15),
                "capacidad_otorgada_demanda_rdt_mw": col(f, 26),
                "solicitudes_en_curso_demanda_rdt_mw": col(f, 37),
                # Un CPD es demanda "no CEP": columnas 87 (transporte) y 92/95 (distribución)
                "disponible_demanda_rdt_mw": col(f, 87),
                "disponible_demanda_rdd_mw": max(
                    [x for x in (col(f, 92), col(f, 95)) if x is not None], default=None
                ),
                "nudo_concurso": (f[100].strip() if len(f) > 100 else ""),
            }
        )
    cap = pd.DataFrame(res)
    cap.insert(0, "fecha_publicacion", fecha)

    cap["lat"], cap["lon"], cap["geolocalizacion"] = _geolocalizar_nudos(
        cap, subestaciones
    )
    print(
        "  geolocalización de nudos REE:",
        cap["geolocalizacion"].value_counts(normalize=True).round(2).to_dict(),
    )
    guardar(
        cap,
        CARPETA,
        "capacidad_acceso_nudos",
        "Capacidad de acceso de demanda por nudo de la red de transporte (MW), con las columnas "
        "relevantes para un CPD y coordenadas aproximadas (cruce por nombre con OSM; revisar "
        "los 'sin_casar').",
        "Red Eléctrica, capacidad de acceso de demanda (Circular CNMC 1/2024) + OSM",
        {
            "fecha_publicacion": "Fecha del fichero publicado por REE",
            "nudo": "Nombre y tensión del nudo",
            "cod_subestacion": "Código de subestación de REE",
            "tension_kv": "Tensión del nudo (kV)",
            "capacidad_nodal_demanda_mw": "Capacidad de acceso nodal, criterio estático de demanda (MW)",
            "margen_no_ocupado_demanda_mw": "Margen no ocupado, criterio estático de demanda (MW)",
            "capacidad_otorgada_demanda_rdt_mw": "Capacidad ya otorgada a demanda en transporte (MW)",
            "solicitudes_en_curso_demanda_rdt_mw": "Solicitudes de demanda en curso (MW)",
            "disponible_demanda_rdt_mw": "Capacidad disponible para nueva demanda no CEP en transporte (MW)",
            "disponible_demanda_rdd_mw": "Capacidad disponible para nueva demanda conectada a distribución (MW)",
            "nudo_concurso": "Si el nudo va a concurso de capacidad",
            "lat": "Latitud aproximada (subestación OSM homónima)",
            "lon": "Longitud aproximada",
            "geolocalizacion": "nombre_osm (exacto) / nombre_osm_parecido / municipio_homonimo (aprox.) / sin_casar",
        },
    )
    return cap


# ------------------------------------------------------------------ OSM
def _kv(v):
    nums = [int(x) for x in re.findall(r"\d+", str(v or "")) if int(x) >= 1000]
    return max(nums) / 1000 if nums else None


def _mw(v):
    m = re.search(r"([\d.,]+)\s*(k|M|G)?W", str(v or ""))
    if not m:
        return None
    x = float(m.group(1).replace(",", "."))
    return x * {"k": 1e-3, "M": 1, "G": 1e3, None: 1e-6}[m.group(2)]


def osm():
    s = puntos_osm("subestaciones")
    sub = pd.DataFrame(
        {
            "osm_id": s["osm_id"],
            "lat": s["lat"],
            "lon": s["lon"],
            "nombre": s.get("name"),
            "operador": s.get("operator"),
            "tension_max_kv": s["voltage"].map(_kv),
            "tensiones": s.get("voltage"),
            "tipo": s.get("substation"),
        }
    )
    guardar(
        sub,
        CARPETA,
        "subestaciones",
        "Subestaciones eléctricas de ≥45 kV mapeadas en OpenStreetMap.",
        "OpenStreetMap (ODbL)",
        {
            "osm_id": "Id OSM (tipo/id)",
            "nombre": "Nombre",
            "operador": "Operador (REE, i-DE...)",
            "tension_max_kv": "Tensión máxima (kV)",
            "tensiones": "Todas las tensiones (V, separadas por ;)",
            "tipo": "transmission / distribution / ...",
        },
    )
    c = puntos_osm("centrales")
    cen = pd.DataFrame(
        {
            "osm_id": c["osm_id"],
            "lat": c["lat"],
            "lon": c["lon"],
            "nombre": c.get("name"),
            "fuente": c.get("plant:source"),
            "potencia_mw": c.get(
                "plant:output:electricity", pd.Series(index=c.index)
            ).map(_mw),
            "operador": c.get("operator"),
        }
    )
    guardar(
        cen,
        CARPETA,
        "centrales_electricas",
        "Centrales de generación mapeadas en OpenStreetMap.",
        "OpenStreetMap (ODbL)",
        {
            "fuente": "Fuente primaria (solar, wind, hydro, gas...)",
            "potencia_mw": "Potencia eléctrica (MW), si consta",
        },
    )
    return sub


def eurostat():
    partes = []
    for p in sorted(glob.glob(str(raw("eurostat_precios", "*.json")))):
        d = leer_json(p)
        dims = d["id"]
        cats = [
            sorted(d["dimension"][k]["category"]["index"].items(), key=lambda x: x[1])
            for k in dims
        ]
        etiquetas = {k: d["dimension"][k]["category"].get("label", {}) for k in dims}
        valores = d["value"]
        filas = []
        for i, combo in enumerate(
            itertools.product(*[[c for c, _ in cs] for cs in cats])
        ):
            v = valores.get(str(i))
            if v is not None:
                filas.append(dict(zip(dims, combo, strict=False), valor=v))
        df = pd.DataFrame(filas)
        df.insert(
            0, "tabla", d.get("extension", {}).get("id", Path(p).stem) or Path(p).stem
        )
        if "nrg_cons" in df:
            df["consumo_banda"] = df["nrg_cons"].map(etiquetas["nrg_cons"])
        if "nrg_prc" in df:
            df["componente"] = df["nrg_prc"].map(etiquetas["nrg_prc"])
        partes.append(df)
    df = pd.concat(partes, ignore_index=True).rename(
        columns={"geo": "pais", "time": "periodo", "valor": "precio_eur_kwh"}
    )
    guardar(
        df,
        CARPETA,
        "precio_electricidad_no_domestica_europa",
        "Precio de la electricidad para consumidores no domésticos: España frente a PT, FR, DE, IE, "
        "NL, IT y UE (nrg_pc_205 = total semestral; nrg_pc_205_c = componentes anuales).",
        "Eurostat (nrg_pc_205, nrg_pc_205_c)",
        {
            "tabla": "Tabla de Eurostat",
            "pais": "Código de país",
            "periodo": "Semestre (AAAA-S1/S2) o año",
            "nrg_cons": "Banda de consumo anual (código)",
            "consumo_banda": "Banda de consumo anual",
            "tax": "X_TAX sin impuestos / X_VAT sin IVA / I_TAX con todo",
            "currency": "Moneda",
            "nrg_prc": "Componente del precio (código)",
            "componente": "Componente del precio",
            "precio_eur_kwh": "Precio (moneda indicada por kWh)",
        },
    )


def main():
    ree()
    sub = osm()
    capacidad_acceso(sub)
    eurostat()


if __name__ == "__main__":
    main()
