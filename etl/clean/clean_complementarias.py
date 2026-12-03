"""Fuentes complementarias para los filtros de la web (data/raw -> data/silver).

- 02_socioeconomico/alquiler_municipio     SERPAVI: precio del alquiler por municipio y año
- 02_socioeconomico/suelo_precio           precio del m² de suelo urbano por provincia y tramo
                                           de tamaño de municipio (trimestral)
- 06_telecomunicaciones/banda_ancha_municipio  % de viviendas cubiertas por fibra, 5G...
- 02_socioeconomico/movilidad_zonas        municipio INE -> zona municipio del Mitma
- 02_socioeconomico/movilidad_obligada     personas que van de una zona a otra a trabajar/estudiar
"""

import re

import pandas as pd

from etl.clean.common import guardar, municipios, normalizar, raw

# ------------------------------------------------------------------ alquiler (SERPAVI)
VARIABLE = {
    "BI_ALVHEPCO_T": "n_viviendas_alquiladas",
    "ALQM2_LV": "alquiler_eur_m2",
    "ALQM2MES_LV": "alquiler_eur_m2",
    "ALQTBID12": "alquiler_eur_mes",
    "SLVM2": "superficie_m2",
}
ESTADISTICO = {"M": "mediana", "25": "p25", "75": "p75"}
TIPOLOGIA = {"VC": "colectiva", "VU": "unifamiliar"}


def _nombre_serpavi(col):
    """'ALQTBID12_M_VC_24' -> ('alquiler_eur_mes_mediana_colectiva', 2024)."""
    m = re.match(r"^(BI_ALVHEPCO_T)(VC|VU)_(\d{2})$", col, re.I)
    if m:
        return f"n_viviendas_alquiladas_{TIPOLOGIA[m.group(2).upper()]}", 2000 + int(
            m.group(3)
        )
    m = re.match(r"^(.+?)_(M|25|75)_(VC|VU)_(\d{2})$", col, re.I)
    if m and m.group(1).upper() in VARIABLE:
        return (
            f"{VARIABLE[m.group(1).upper()]}_{ESTADISTICO[m.group(2).upper()]}_"
            f"{TIPOLOGIA[m.group(3).upper()]}",
            2000 + int(m.group(4)),
        )
    return None, None


def alquiler():
    p = raw("alquiler", "serpavi_2011_2024.xlsx")
    if not p.exists():
        print("  ! falta SERPAVI: se omite")
        return
    d = pd.read_excel(p, sheet_name="Municipios")
    d["mun_code"] = d["CUMUN"].astype(int).astype(str).str.zfill(5)
    largo = d.melt(
        id_vars="mun_code",
        value_vars=[c for c in d if _nombre_serpavi(c)[0]],
        var_name="col",
        value_name="valor",
    )
    nombres = {c: _nombre_serpavi(c) for c in largo["col"].unique()}
    largo["variable"] = largo["col"].map(lambda c: nombres[c][0])
    largo["anio"] = largo["col"].map(lambda c: nombres[c][1])
    largo["valor"] = pd.to_numeric(largo["valor"], errors="coerce")
    df = (
        largo.dropna(subset=["valor"])
        .pivot_table(
            index=["mun_code", "anio"],
            columns="variable",
            values="valor",
            aggfunc="first",
        )
        .reset_index()
    )
    df.columns.name = None
    desc = {
        "mun_code": "Código INE del municipio",
        "anio": "Año de los ingresos por alquiler",
    }
    for c in df.columns[2:]:
        desc[c] = (
            c.replace("_", " ")
            .replace("eur m2", "€/m² al mes")
            .replace("eur mes", "€/mes")
            + " (vivienda habitual, excluido alquiler a familiares)"
        )
    guardar(
        df,
        "02_socioeconomico",
        "alquiler_municipio",
        "Precio del alquiler de vivienda por municipio y año (2011-2024), según las declaraciones "
        "de IRPF. Los municipios con pocos contratos no se publican.",
        "MIVAU, Sistema Estatal de Referencia del Precio del Alquiler de Vivienda (SERPAVI)",
        desc,
    )


# ------------------------------------------------------------------- suelo urbano
TRAMOS = {
    "precio_m2_ccaa_provincias": "todos",
    "precio_m2_mun_menos_1000": "menos_1000",
    "precio_m2_mun_1000_5000": "1000_5000",
    "precio_m2_mun_5000_10000": "5000_10000",
    "precio_m2_mun_10000_50000": "10000_50000",
    "precio_m2_mun_mas_50000": "mas_50000",
}
# Nombres del boletín que no coinciden con el maestro tras normalizar
ALIAS_PROVINCIA = {
    "AVILA": "05",
    "ALAVA": "01",
    "GUIPUZCOA": "20",
    "VIZCAYA": "48",
    "CORUNA A": "15",
    "PALMAS LAS": "35",
    "BALEARS ILLES": "07",
    "ASTURIAS PRINCIPADO DE": "33",
    "CANTABRIA": "39",
    "MADRID COMUNIDAD DE": "28",
    "MURCIA REGION DE": "30",
    "NAVARRA COMUNIDAD FORAL DE": "31",
    "RIOJA LA": "26",
    "CASTELLON CASTELLO": "12",
    "VALENCIA VALENCIA": "46",
    "ALICANTE ALACANT": "03",
}
ALIAS_CCAA = {
    "ANDALUCIA": "01",
    "ARAGON": "02",
    "CANARIAS": "05",
    "CASTILLA Y LEON": "07",
    "CASTILLA LA MANCHA": "08",
    "CATALUNA": "09",
    "COMUNIDAD VALENCIANA": "10",
    "COMUNITAT VALENCIANA": "10",
    "EXTREMADURA": "11",
    "GALICIA": "12",
    "PAIS VASCO": "16",
}


def _clave(nombre):
    """Nombre normalizado y con un solo espacio entre palabras."""
    return " ".join(normalizar(nombre).split())


def _codigo_region(nombre, provincias):
    n = _clave(nombre)
    if n == "TOTAL NACIONAL":
        return "nacional", "00"
    if n in ALIAS_PROVINCIA:
        return "provincia", ALIAS_PROVINCIA[n]
    if n in provincias:
        return "provincia", provincias[n]
    if n in ALIAS_CCAA:
        return "ccaa", ALIAS_CCAA[n]
    return None, None


def _leer_boletin(path, tramo, provincias):
    d = pd.read_excel(path, header=None)
    anio_fila, trim_fila, ini = d.iloc[10], d.iloc[12], 13
    columnas = []  # (índice de columna, año, trimestre)
    anio = None
    for j in range(2, d.shape[1]):
        cab = str(anio_fila[j])
        if cab.startswith("Variaci"):
            break
        m = re.search(r"(\d{4})", cab)
        if m:
            anio = int(m.group(1))
        t = re.match(r"(\d)", str(trim_fila[j]))
        if anio and t:
            columnas.append((j, anio, int(t.group(1))))
    filas = []
    for i in range(ini, d.shape[0]):
        nombre = d.iat[i, 1]
        if not isinstance(nombre, str) or not nombre.strip():
            continue
        nombre = nombre.strip()
        regiones = (
            [("provincia", "51", "Ceuta"), ("provincia", "52", "Melilla")]
            if _clave(nombre) == "CEUTA Y MELILLA"
            else [(*_codigo_region(nombre, provincias), nombre)]
        )
        for nivel, cod, nom in regiones:
            if nivel is None:
                raise ValueError(
                    f"región sin código en el boletín de suelo: {nombre!r}"
                )
            for j, a, t in columnas:
                filas.append((nivel, cod, nom, tramo, a, t, d.iat[i, j]))
    df = pd.DataFrame(
        filas,
        columns=[
            "nivel",
            "codigo",
            "region",
            "tramo_municipio",
            "anio",
            "trimestre",
            "precio_eur_m2",
        ],
    )
    df["precio_eur_m2"] = pd.to_numeric(df["precio_eur_m2"], errors="coerce")
    return df


def suelo():
    paths = (
        sorted(raw("suelo").glob("precio_m2_*.xls")) if raw("suelo").exists() else []
    )
    if not paths:
        print("  ! falta la estadística de suelo: se omite")
        return
    m = municipios()
    provincias = {
        _clave(n): c
        for n, c in m[["prov_name", "prov_code"]]
        .drop_duplicates()
        .itertuples(index=False)
    }
    partes = []
    for p in paths:
        clave = re.sub(r"_\d+$", "", p.stem)
        partes.append(_leer_boletin(p, TRAMOS[clave], provincias))
    df = pd.concat(partes, ignore_index=True)
    # Una provincia uniprovincial aparece como CCAA y como provincia en la misma tabla: una sola fila
    df = df.drop_duplicates(["nivel", "codigo", "tramo_municipio", "anio", "trimestre"])
    df = df.dropna(subset=["precio_eur_m2"])
    guardar(
        df,
        "02_socioeconomico",
        "suelo_precio",
        "Precio medio del m² de suelo urbano transaccionado, por provincia (o CCAA) y tramo de tamaño "
        "del municipio, trimestral 2004-2026. Para un municipio se usa su provincia y su tramo.",
        "MIVAU, Estadística de precios de suelo urbano (boletín estadístico, tablas 4 a 4.5)",
        {
            "nivel": "nacional / ccaa / provincia",
            "codigo": "prov_code o ccaa_code del INE ('00' = España)",
            "tramo_municipio": "todos / menos_1000 / 1000_5000 / 5000_10000 / 10000_50000 / mas_50000 habitantes",
            "trimestre": "Trimestre (1-4)",
            "precio_eur_m2": "Precio medio (€/m²); vacío si hubo pocas transacciones",
        },
    )


# ------------------------------------------------------------------- banda ancha
def banda_ancha():
    p = raw("banda_ancha", "cobertura_2021_2025.xlsx")
    if not p.exists():
        print("  ! falta la cobertura de banda ancha: se omite")
        return
    d = pd.read_excel(p, sheet_name="Municipio_%viviendas", dtype={"CMUN": str})
    filas = []
    for c in d.columns:
        m = re.match(
            r"^(.*?)\s*\((?:junio|diciembre)?\s*(\d{4})\)\s*$",
            str(c).replace("\n", " "),
            re.I,
        )
        if not m:
            continue
        tec = normalizar(m.group(1)).lower()
        tec = (
            tec.replace("cob ", "cobertura_")
            .replace(" condiciones maxima demanda", "")
            .replace(" descarga", "")
        )
        tec = re.sub(r"_+", "_", tec.replace(" ", "_")).strip("_")
        filas.append(
            pd.DataFrame(
                {
                    "mun_code": d["CMUN"].str.zfill(5),
                    "anio": int(m.group(2)),
                    "tecnologia": tec,
                    "pct": 100 * pd.to_numeric(d[c], errors="coerce"),
                }
            )
        )
    largo = pd.concat(filas)
    df = largo.pivot_table(
        index=["mun_code", "anio"], columns="tecnologia", values="pct", aggfunc="first"
    ).reset_index()
    df.columns.name = None
    df = df.rename(columns={c: f"pct_{c}" for c in df.columns[2:]})
    df[df.columns[2:]] = df[df.columns[2:]].clip(0, 100).round(2)
    guardar(
        df,
        "06_telecomunicaciones",
        "banda_ancha_municipio",
        "Cobertura de banda ancha por municipio (% de viviendas) y tecnología, a junio de 2021-2025.",
        "Ministerio para la Transformación Digital, Informe de cobertura de banda ancha",
        {
            "mun_code": "Código INE del municipio",
            "anio": "Año (datos a 30 de junio)",
            "pct_ftth": "% de viviendas con fibra hasta el hogar (FTTH)",
            "pct_cobertura_1gbps": "% de viviendas con 1 Gbps de bajada en hora punta",
            "pct_5g": "% de viviendas con cobertura 5G",
        },
    )


# ------------------------------------------------------------------- movilidad (Mitma)
def movilidad():
    rel = raw("movilidad", "relacion_ine_zonificacion.csv")
    meses = (
        sorted(raw("movilidad").glob("*_Movilidad_obligada_distritos.csv.gz"))
        if rel.exists()
        else []
    )
    if not meses:
        print("  ! falta la movilidad del Mitma: se omite")
        return
    z = pd.read_csv(rel, sep="|", dtype=str)
    # Las zonas sin municipio INE son del extranjero (Portugal, Francia): no son municipios
    # Si un municipio cae en dos zonas, se asigna a la que contiene más secciones censales suyas.
    zonas = (
        z.dropna(subset=["municipio_ine"])
        .groupby(["municipio_ine", "municipio_mitma"])
        .size()
        .rename("n")
        .reset_index()
        .sort_values("n", ascending=False)
        .drop_duplicates("municipio_ine")[["municipio_ine", "municipio_mitma"]]
        .rename(columns={"municipio_ine": "mun_code"})
    )
    guardar(
        zonas.sort_values("mun_code"),
        "02_socioeconomico",
        "movilidad_zonas",
        "Correspondencia entre municipio INE y 'zona municipio' del estudio de movilidad del Mitma. "
        "Los municipios pequeños se agrupan en una zona (sufijo _AM).",
        "Mitma, estudio de movilidad con big data (zonificación)",
        {
            "mun_code": "Código INE del municipio",
            "municipio_mitma": "Zona municipio del Mitma",
        },
    )

    distrito_a_mun = z.drop_duplicates("distrito_mitma").set_index("distrito_mitma")[
        "municipio_mitma"
    ]
    partes = []
    for p in meses:
        d = pd.read_csv(p, sep="|", dtype=str)
        # Las filas con edad y sexo son el desglose de las filas sin ellos: solo los totales
        d = d[d["edad"].isna() & d["sexo"].isna()]
        d["personas"] = pd.to_numeric(d["personas"], errors="coerce")
        d["origen_mitma"] = d["origen"].map(distrito_a_mun)
        d["destino_mitma"] = d["destino"].map(distrito_a_mun)
        sin = d["origen_mitma"].isna() | d["destino_mitma"].isna()
        if sin.any():
            print(
                f"  ! {sin.mean():.2%} de filas con zonas fuera de la zonificación (extranjero): se descartan"
            )
        # recurrencia = días del periodo de estudio en que la persona repite el viaje; se conserva
        # para poder quedarse con los desplazamientos habituales (p. ej. >= 8 días)
        g = (
            d[~sin]
            .groupby(
                ["mes", "origen_mitma", "destino_mitma", "recurrencia"], as_index=False
            )["personas"]
            .sum()
        )
        partes.append(g)
    df = pd.concat(partes, ignore_index=True)
    df["fecha"] = pd.to_datetime(df.pop("mes"), format="%Y%m")
    df["personas"] = df["personas"].round(1)
    guardar(
        df[["fecha", "origen_mitma", "destino_mitma", "recurrencia", "personas"]],
        "02_socioeconomico",
        "movilidad_obligada",
        "Personas que se desplazan habitualmente desde su zona de residencia (origen) a otra zona por "
        "trabajo o estudio (destino), por mes. Agregado de distritos a zonas municipio del Mitma.",
        "Mitma, estudio de movilidad con big data, movilidad obligada (CC BY 4.0)",
        {
            "fecha": "Mes del estudio",
            "origen_mitma": "Zona municipio de residencia",
            "destino_mitma": "Zona municipio de trabajo/estudio",
            "recurrencia": "Días en que se repite el viaje (1-2, 3-4, 5-7, 8-10, 11-13, 14)",
            "personas": "Personas (estimación expandida a la población; tiene decimales)",
        },
    )


def main():
    alquiler()
    suelo()
    banda_ancha()
    movilidad()


if __name__ == "__main__":
    main()
