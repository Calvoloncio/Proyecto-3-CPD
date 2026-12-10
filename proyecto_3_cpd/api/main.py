"""API de la plataforma de viabilidad de CPD.

Arrancar en desarrollo:  uv run fastapi dev proyecto_3_cpd/api/main.py
La web (frontend/dist) se sirve desde la misma app si está compilada.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from proyecto_3_cpd.api import capas, entregas
from proyecto_3_cpd.api.esquemas import Json, PeticionEvaluar, PeticionFicha
from proyecto_3_cpd.core import costes, datos, puntuacion, recomendador
from proyecto_3_cpd.core.tipos_cpd import PERFILES, Dimension, Refrigeracion
from proyecto_3_cpd.modelos import series

app = FastAPI(
    title="Plataforma de viabilidad de CPD",
    description="Recomendador de municipios para instalar un centro de datos.",
    version="0.1.0",
)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(entregas.router)


def respuesta(obj: Json) -> Json:
    """limpiar() para un diccionario de respuesta."""
    limpio: Json = limpiar(obj)
    return limpio


def limpiar(obj: Any) -> Any:
    """Convierte tipos de numpy/pandas a JSON (NaN e infinito pasan a None)."""
    if isinstance(obj, dict):
        return {str(k): limpiar(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [limpiar(v) for v in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, pd.Timestamp):
        return obj.isoformat()
    return obj


def _perfil_o_404(peticion: PeticionEvaluar | PeticionFicha) -> Any:
    try:
        return peticion.perfil()
    except (KeyError, ValueError) as e:
        raise HTTPException(422, f"Tipo de CPD o parámetro no válido: {e}") from e


# --- Información general ----------


@app.get("/api/salud")
def salud() -> Json:
    return {"ok": True, "municipios": len(datos.municipios())}


@app.get("/api/tipos-cpd")
def tipos_cpd() -> Json:
    return {
        "tipos": [p.a_dict() for p in PERFILES.values()],
        "refrigeraciones": [
            {
                "clave": r.value,
                "pue_min": costes.PUE_RANGO[r][0],
                "pue_max": costes.PUE_RANGO[r][1],
                "wue_l_kwh": costes.WUE_L_KWH[r],
            }
            for r in Refrigeracion
        ],
        "dimensiones": [d.value for d in Dimension],
    }


@app.get("/api/territorios")
def territorios() -> Json:
    """Comunidades y provincias para los filtros."""
    m = datos.municipios()
    ccaa = (
        m[["ccaa_code", "ccaa_name"]].drop_duplicates().sort_values("ccaa_name")
    ).to_dict("records")
    prov = (
        m[["prov_code", "prov_name", "ccaa_code"]]
        .drop_duplicates()
        .sort_values("prov_name")
    ).to_dict("records")
    return {"ccaa": ccaa, "provincias": prov}


@app.get("/api/variables")
def variables() -> Json:
    """Variables que forman la puntuación, con su dimensión y descripción."""
    dic = datos.diccionario()
    return {
        "variables": [
            {
                "columna": v.columna,
                "dimension": v.dimension.value,
                "etiqueta": v.etiqueta,
                "mas_es_mejor": v.mas_es_mejor,
                "descripcion": dic.get(v.columna, ""),
            }
            for v in puntuacion.VARIABLES
        ]
    }


# --- Recomendador ----------


COLUMNAS_RANKING = [
    "ranking",
    "mun_code",
    "mun_name",
    "prov_name",
    "ccaa_name",
    "lat",
    "lon",
    "puntuacion",
    "pue",
    "potencia_red_mw",
    "capex_eur",
    "opex_mensual_eur",
    "retorno_anios",
    "van_eur",
    "cobertura_red",
    "n_filtros",
    "n_cumplidos",
    "cumple_todo",
    *[d.value for d in Dimension],
]


@app.post("/api/evaluar")
def evaluar(peticion: PeticionEvaluar) -> Json:
    """Puntúa todos los municipios del ámbito y devuelve el ranking.

    `mapa` lleva tres listas paralelas (código, nota, cumple) de todos los
    municipios evaluados: es lo mínimo para pintar el mapa de coropletas.
    """
    perfil = _perfil_o_404(peticion)
    res = recomendador.evaluar(
        perfil, peticion.filtros_core(), peticion.escenario_core()
    )
    n_cumplen = int(res["cumple_todo"].sum())
    cumple_cols = [
        c for c in res.columns if c.startswith("cumple_") and c != "cumple_todo"
    ]
    top = res.head(peticion.limite)
    ranking = [
        {
            **{c: r[c] for c in COLUMNAS_RANKING},
            "filtros": {c.removeprefix("cumple_"): bool(r[c]) for c in cumple_cols},
        }
        for _, r in top.iterrows()
    ]
    return respuesta(
        {
            "perfil": perfil.a_dict(),
            "resumen": {
                "evaluados": len(res),
                "cumplen_todo": n_cumplen,
                "modo": "cumplen" if n_cumplen else "mas_cercanos",
                "filtros_activos": [c.removeprefix("cumple_") for c in cumple_cols],
                "puntuacion_media": round(float(res["puntuacion"].mean()), 1),
                "puntuacion_max": round(float(res["puntuacion"].max()), 1),
            },
            "ranking": ranking,
            "mapa": {
                "mun_code": res["mun_code"].tolist(),
                "puntuacion": res["puntuacion"].round(1).tolist(),
                "cumple": res["cumple_todo"].astype(int).tolist(),
            },
        }
    )


@app.post("/api/ficha")
def ficha(peticion: PeticionFicha) -> Json:
    perfil = _perfil_o_404(peticion)
    try:
        f = recomendador.ficha(
            peticion.mun_code,
            perfil,
            peticion.escenario_core(),
            aporte_modelos=peticion.aporte_modelos,
        )
    except KeyError as e:
        raise HTTPException(404, f"Municipio {peticion.mun_code} no existe") from e
    return respuesta(f)


@app.post("/api/comparar")
def comparar(peticiones: list[PeticionFicha]) -> Json:
    """Varias fichas de golpe (máx. 4) para el comparador."""
    if not 1 <= len(peticiones) <= 4:
        raise HTTPException(422, "Se comparan entre 1 y 4 municipios")
    return {"fichas": [ficha(p) for p in peticiones]}


@app.get("/api/buscar")
def buscar(q: str, n: int = 10) -> Json:
    """Buscador de municipios por nombre (sin distinguir acentos)."""
    m = datos.municipios()
    norm = _normalizar(q)
    if len(norm) < 2:
        return {"resultados": []}
    nombres = m["mun_name"].map(_normalizar)
    empieza = nombres.str.startswith(norm)
    contiene = nombres.str.contains(norm, regex=False)
    sel = m[empieza | contiene].assign(_e=empieza[empieza | contiene])
    sel = sel.sort_values(["_e", "poblacion"], ascending=[False, False]).head(n)
    return {
        "resultados": limpiar(
            sel[
                ["mun_code", "mun_name", "prov_name", "lat", "lon", "poblacion"]
            ].to_dict("records")
        )
    }


def _normalizar(texto: str) -> str:
    import unicodedata

    t = unicodedata.normalize("NFD", texto.lower().strip())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


# --- Mapa ----------


@app.get("/api/geo/municipios")
def geo_municipios() -> Response:
    return Response(
        capas.geojson_municipios(),
        media_type="application/geo+json",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/geo/municipios/{prov_code}")
def geo_municipios_provincia(prov_code: str) -> Response:
    contenido = capas.geojson_municipios_provincia(prov_code)
    if contenido is None:
        raise HTTPException(404, f"Provincia desconocida: {prov_code}")
    return Response(
        contenido,
        media_type="application/geo+json",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/geo/sin-municipio")
def geo_sin_municipio() -> Response:
    return Response(
        capas.geojson_sin_municipio(),
        media_type="application/geo+json",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/geo/provincias")
def geo_provincias() -> Response:
    return Response(
        capas.geojson_provincias(),
        media_type="application/geo+json",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/ciudades")
def ciudades(poblacion_min: int = 20_000) -> Json:
    """Municipios grandes para rotular el mapa (nombre, posición y población)."""
    m = datos.municipios()
    m = m[m["poblacion"] >= poblacion_min].sort_values("poblacion", ascending=False)
    return respuesta(
        {
            "ciudades": m[["mun_code", "mun_name", "lat", "lon", "poblacion"]].to_dict(
                "records"
            )
        }
    )


@app.get("/api/capas")
def lista_capas() -> Json:
    return {
        "capas": [{"nombre": k, "titulo": v["titulo"]} for k, v in capas.CAPAS.items()]
    }


@app.get("/api/capas/{nombre}")
def capa(nombre: str) -> Json:
    if nombre not in capas.CAPAS:
        raise HTTPException(404, f"No existe la capa {nombre}")
    return capas.capa(nombre)


@app.get("/api/movilidad/{mun_code}")
def movilidad(mun_code: str) -> Json:
    try:
        return capas.movilidad(mun_code)
    except KeyError as e:
        raise HTTPException(404, f"Municipio {mun_code} no existe") from e


# --- Series temporales y datos ----------


@app.get("/api/series/precio")
def serie_precio() -> Json:
    """Precio mayorista mensual de la electricidad (OMIE), €/MWh."""
    d = datos.tabla_plata("03_energia/precio_spot_mensual").sort_values("fecha")
    return respuesta(
        {
            "fecha": d["fecha"].astype(str).str[:7].tolist(),
            "medio": d["precio_medio_eur_mwh"].round(2).tolist(),
            "min": d["precio_min_eur_mwh"].round(2).tolist(),
            "max": d["precio_max_eur_mwh"].round(2).tolist(),
        }
    )


@app.get("/api/series/demanda")
def serie_demanda(ccaa: str | None = None) -> Json:
    """Demanda eléctrica mensual (MWh), total de España o de una comunidad."""
    try:
        s = series.serie_demanda(ccaa)
    except KeyError as e:
        raise HTTPException(404, f"Sin datos de demanda para {ccaa}") from e
    return respuesta(
        {
            "ccaa": ccaa or series.ESPANA,
            "comunidades": series.comunidades(),
            "fecha": [f.strftime("%Y-%m") for f in s.index],
            "demanda_mwh": s.round(0).tolist(),
        }
    )


@app.get("/api/previsiones/demanda")
def prevision_demanda(ccaa: str = series.ESPANA) -> Json:
    """Demanda a 10 años (Holt-Winters) con intervalo del 95 % y backtest."""
    if ccaa not in series.comunidades():
        raise HTTPException(404, f"Sin datos de demanda para {ccaa}")
    return respuesta(series.prevision_demanda(ccaa))


@app.get("/api/modelos")
def modelos_entrenados() -> Json:
    """Métricas guardadas de los modelos del plan (A1, A3...) ya entrenados."""
    from proyecto_3_cpd.modelos import resultados

    return respuesta(resultados.resultados())


@app.get("/api/previsiones/precio-escenarios")
def escenarios_precio() -> Json:
    """Escenarios de precio a 20 años (modelo A3), si están entrenados."""
    esc = series.escenarios_precio()
    if esc is None:
        raise HTTPException(404, "Modelo A3 sin entrenar")
    return respuesta(esc)


@app.get("/api/previsiones/precio")
def prevision_precio() -> Json:
    """Precio mayorista a 3 años (SARIMA) con intervalo del 95 % y backtest."""
    return respuesta(series.prevision_precio())


@app.get("/api/datos/catalogo")
def catalogo() -> Json:
    """Catálogo de la capa Oro y de las tablas de Plata (filas, columnas, nulos)."""
    ruta = datos.GOLD_DIR / "_catalogo.json"
    oro = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    plata = []
    for p in sorted(datos.SILVER_DIR.glob("*/*.parquet")):
        import pyarrow.parquet as pq

        meta = pq.ParquetFile(p).metadata
        plata.append(
            {
                "carpeta": p.parent.name,
                "tabla": p.stem,
                "filas": meta.num_rows,
                "columnas": meta.num_columns,
                "mb": round(p.stat().st_size / 1e6, 2),
            }
        )
    m = datos.municipios()
    nulos = (m.isna().mean() * 100).round(1)
    return respuesta(
        {
            "oro": oro,
            "plata": plata,
            "calidad_municipios": {
                "filas": len(m),
                "columnas": m.shape[1],
                "pct_nulos": nulos[nulos > 0].sort_values(ascending=False).to_dict(),
            },
        }
    )


# --- Web compilada ----------

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{ruta:path}", include_in_schema=False)
    def web(ruta: str) -> FileResponse:
        if ruta.startswith("api/"):
            # Una ruta de API inexistente es un 404, no la página de React
            raise HTTPException(404, f"No existe /{ruta}")
        fichero = DIST / ruta
        if ruta and fichero.is_file():
            return FileResponse(fichero)
        return FileResponse(DIST / "index.html")  # rutas de React (SPA)
