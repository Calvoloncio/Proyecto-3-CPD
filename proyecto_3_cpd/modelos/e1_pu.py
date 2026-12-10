"""E1 · Random Forest PU: parecido de cada municipio con los sitios donde ya hay CPD.

PU = positivos y sin etiqueta (Positive-Unlabeled).

- Positivos: los municipios donde hay al menos uno de los 106 CPD conocidos
  (PeeringDB y OpenStreetMap, capa Plata). Son unos 50.
- Sin etiqueta: el resto. No son negativos: que hoy no haya un CPD no quiere
  decir que el sitio no sirva. Por eso no se entrena un clasificador normal.
- Método: PU bagging (Mordelet y Vert, 2014). En cada ronda se entrena un
  Random Forest con todos los positivos frente a una muestra aleatoria de
  municipios sin etiqueta y se puntúan los que no entraron en la muestra. La
  nota es la media de muchas rondas.
- Variables: las del territorio. Se quitan las que contienen la respuesta
  (distancia y nº de CPD existentes, distancia a un punto neutro: los IXP están
  dentro de los CPD) y las coordenadas, para que no aprenda «estar en Madrid».

Validación según el contrato del grupo (docs/modelos_contrato.md):
- Reparto 60/20/20 por provincias (`entrega.split_grupos_60_20_20`).
- Validación: se eligen los hiperparámetros (tamaño de hoja y nº de muestras
  sin etiqueta por positivo) por ROC-AUC.
- Test: se mira una sola vez, con el modelo elegido entrenado en train + val.
- Línea base ingenua: ordenar los municipios por población.
- Métricas: ROC-AUC (positivos frente a sin etiqueta: cota inferior del AUC real)
  y % de municipios con CPD que quedan en el 5 % y el 10 % mejor del ranking.

Explicación: valores SHAP (TreeExplainer) de los bosques del modelo final.

    python -m proyecto_3_cpd.modelos.e1_pu

Escribe data/gold/modelos/E1/ con `entrega.guardar_entrega()`.
"""

from __future__ import annotations

import time
import unicodedata
from typing import Any

import numpy as np
import pandas as pd

from proyecto_3_cpd.core import datos
from proyecto_3_cpd.modelos import entrega

ID = "E1"
SEMILLA = entrega.SEMILLA
RONDAS = 100  # rondas de bagging del modelo final y del de test
RONDAS_VALIDACION = 30  # rondas al comparar hiperparámetros (más rápido)
PLIEGUES_POSITIVOS = 5  # para dar a los positivos una nota sin haberse visto
ARBOLES = 200
TOP = (0.05, 0.10)  # fracciones del ranking para medir cuántos CPD quedan arriba
# Hiperparámetros que se comparan en validación
REJILLA = [
    {"min_samples_leaf": hoja, "ratio_sin_etiqueta": ratio}
    for hoja in (1, 2, 5)
    for ratio in (1, 3)
]

VARIABLES = [
    # Energía
    "capacidad_max_nudo_25km_mw",
    "capacidad_max_nudo_50km_mw",
    "dist_subestacion_132kv_km",
    "dist_subestacion_220kv_km",
    "dist_subestacion_400kv_km",
    "n_subestaciones_220kv_25km",
    "n_subestaciones_400kv_25km",
    "dist_nudo_ree_km",
    "n_centrales_renovables_25km",
    "pct_renovable_ccaa",
    # Agua y riesgos
    "estres_hidrico_score",
    "estres_hidrico_tendencial_2050_score",
    "riesgo_sequia_score",
    "riesgo_inundacion_fluvial_score",
    "n_terremotos_m4_50km",
    "pct_superficie_natura",
    # Clima
    "temp_media_corr_c_normal",
    "temp_max_abs_corr_c_normal",
    "humedad_media_pct_normal",
    "dias_max_35c_normal",
    "dias_media_bajo_18c_normal",
    # Telecomunicaciones
    "pct_ftth",
    "pct_cobertura_1gbps",
    "pct_5g",
    "dist_amarre_cable_km",
    # Logística
    "dist_salida_autopista_km",
    "dist_aeropuerto_km",
    "dist_puerto_km",
    "dist_ferrocarril_mercancias_km",
    # Talento y demografía
    "poblacion",
    "densidad_hab_km2",
    "pct_estudios_superiores",
    "renta_neta_media_persona",
    "ocupados_cualificados_30km",
    "ocupados_cualificados_60km",
    "pct_ocupados_industria",
    "trabajadores_habituales_zona",
    # Costes
    "precio_suelo_eur_m2",
    "coste_agua_eur_m3",
    "alquiler_mensual_eur",
]
EN_LOG = {
    "poblacion",
    "densidad_hab_km2",
    "ocupados_cualificados_30km",
    "ocupados_cualificados_60km",
    "trabajadores_habituales_zona",
    "capacidad_max_nudo_25km_mw",
    "capacidad_max_nudo_50km_mw",
}
ETIQUETAS = {
    "capacidad_max_nudo_25km_mw": "Capacidad de red libre a 25 km",
    "capacidad_max_nudo_50km_mw": "Capacidad de red libre a 50 km",
    "dist_subestacion_132kv_km": "Distancia a subestación de 132 kV",
    "dist_subestacion_220kv_km": "Distancia a subestación de 220 kV",
    "dist_subestacion_400kv_km": "Distancia a subestación de 400 kV",
    "n_subestaciones_220kv_25km": "Subestaciones de 220 kV a 25 km",
    "n_subestaciones_400kv_25km": "Subestaciones de 400 kV a 25 km",
    "dist_nudo_ree_km": "Distancia al nudo de REE",
    "n_centrales_renovables_25km": "Centrales renovables a 25 km",
    "pct_renovable_ccaa": "% renovable de la comunidad",
    "estres_hidrico_score": "Estrés hídrico",
    "estres_hidrico_tendencial_2050_score": "Estrés hídrico en 2050",
    "riesgo_sequia_score": "Riesgo de sequía",
    "riesgo_inundacion_fluvial_score": "Riesgo de inundación",
    "n_terremotos_m4_50km": "Terremotos M4+ a 50 km",
    "pct_superficie_natura": "% de Red Natura 2000",
    "temp_media_corr_c_normal": "Temperatura media",
    "temp_max_abs_corr_c_normal": "Temperatura máxima",
    "humedad_media_pct_normal": "Humedad media",
    "dias_max_35c_normal": "Días de más de 35 °C",
    "dias_media_bajo_18c_normal": "Días aptos para free cooling",
    "pct_ftth": "Cobertura de fibra (FTTH)",
    "pct_cobertura_1gbps": "Cobertura de 1 Gbps",
    "pct_5g": "Cobertura 5G",
    "dist_amarre_cable_km": "Distancia a cable submarino",
    "dist_salida_autopista_km": "Distancia a autopista",
    "dist_aeropuerto_km": "Distancia a aeropuerto",
    "dist_puerto_km": "Distancia a puerto",
    "dist_ferrocarril_mercancias_km": "Distancia a ferrocarril de mercancías",
    "poblacion": "Población",
    "densidad_hab_km2": "Densidad de población",
    "pct_estudios_superiores": "% con estudios superiores",
    "renta_neta_media_persona": "Renta media",
    "ocupados_cualificados_30km": "Trabajadores cualificados a 30 km",
    "ocupados_cualificados_60km": "Trabajadores cualificados a 60 km",
    "pct_ocupados_industria": "% de ocupados en industria",
    "trabajadores_habituales_zona": "Trabajadores que llegan a la zona",
    "precio_suelo_eur_m2": "Precio del suelo",
    "coste_agua_eur_m3": "Coste del agua",
    "alquiler_mensual_eur": "Alquiler de vivienda",
}
# Contienen la respuesta: se excluyen a propósito (se documenta en metricas.json)
EXCLUIDAS = {
    "dist_cpd_existente_km": "Distancia a un CPD existente: es la propia etiqueta",
    "n_cpd_existente_50km": "Nº de CPD cercanos: es la propia etiqueta",
    "dist_ixp_km": "Los puntos neutros (IXP) están dentro de los CPD",
    "lat": "Coordenadas: el modelo aprendería «estar cerca de Madrid»",
    "lon": "Coordenadas: el modelo aprendería «estar cerca de Madrid»",
}


# --------------------------------------------------------------------------- datos
def _normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFD", str(texto).lower().strip())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def etiquetas(m: pd.DataFrame) -> pd.Series:
    """Nº de CPD existentes en cada municipio (0 = sin etiqueta).

    Cada CPD se asigna al municipio cuyo polígono lo contiene. Los pocos que no
    tienen coordenadas se asignan por el nombre de su ciudad si coincide con un
    único municipio.
    """
    import geopandas as gpd

    cpd = datos.tabla_plata("06_telecomunicaciones/centros_datos_existentes")
    geo = gpd.read_parquet(datos.GOLD_DIR / "municipios_geo.parquet")
    con = cpd.dropna(subset=["lat", "lon"])
    puntos = gpd.GeoDataFrame(
        con, geometry=gpd.points_from_xy(con["lon"], con["lat"]), crs=4326
    )
    unidos = gpd.sjoin(
        puntos, geo[["mun_code", "geometry"]].to_crs(4326), predicate="within"
    )
    codigos = list(unidos["mun_code"].astype(str))

    nombres = m["mun_name"].map(_normalizar)
    unicos = nombres[~nombres.duplicated(keep=False)]
    por_nombre = pd.Series(unicos.index, index=unicos.to_numpy())
    for ciudad in cpd.loc[cpd["lat"].isna(), "ciudad"].dropna():
        cod = por_nombre.get(_normalizar(ciudad))
        if cod is not None:
            codigos.append(str(cod))

    n = pd.Series(codigos).value_counts()
    return n.reindex(m.index, fill_value=0).astype(int)


def matriz(m: pd.DataFrame) -> pd.DataFrame:
    """Variables del modelo (las de recuento muy asimétrico, en logaritmo)."""
    x = pd.DataFrame(index=m.index)
    for c in VARIABLES:
        v = pd.to_numeric(m[c], errors="coerce").astype("float64")
        x[c] = np.log1p(v.clip(lower=0)) if c in EN_LOG else v
    return x


# --------------------------------------------------------------------------- modelo
def _bosque(semilla: int, min_samples_leaf: int) -> Any:
    from sklearn.ensemble import RandomForestClassifier

    return RandomForestClassifier(
        n_estimators=ARBOLES,
        min_samples_leaf=min_samples_leaf,
        max_features="sqrt",
        n_jobs=-1,
        random_state=semilla,
    )


def pu_bagging(
    x: pd.DataFrame,
    positivo: np.ndarray,
    rondas: int,
    x_prueba: pd.DataFrame | None = None,
    semilla: int = SEMILLA,
    min_samples_leaf: int = 2,
    ratio_sin_etiqueta: int = 1,
) -> tuple[np.ndarray, np.ndarray | None, list[Any]]:
    """PU bagging.

    Devuelve:
    - nota fuera de bolsa de cada fila de x (media de las rondas en las que la
      fila no se usó para entrenar; los positivos, que siempre se usan, dan NaN),
    - nota media de las filas de x_prueba (si se pasa),
    - los bosques entrenados.
    """
    rng = np.random.default_rng(semilla)
    idx_p = np.flatnonzero(positivo)
    idx_u = np.flatnonzero(~positivo)
    k = min(len(idx_u), ratio_sin_etiqueta * len(idx_p))
    suma = np.zeros(len(x))
    veces = np.zeros(len(x))
    suma_prueba = np.zeros(len(x_prueba)) if x_prueba is not None else None
    # Huecos poco frecuentes (<3 %): mediana de entrenamiento, también en prueba
    mediana = x.median()
    xv = x.fillna(mediana).to_numpy()
    xp = x_prueba.fillna(mediana).to_numpy() if x_prueba is not None else None
    bosques = []
    for r in range(rondas):
        muestra = rng.choice(idx_u, size=k, replace=False)
        filas = np.concatenate([idx_p, muestra])
        y = np.concatenate([np.ones(len(idx_p)), np.zeros(k)])
        # Con más sin etiqueta que positivos se equilibra el peso de las clases
        peso = np.where(y == 1, k / len(idx_p), 1.0)
        bosque = _bosque(semilla + r, min_samples_leaf).fit(
            xv[filas], y, sample_weight=peso
        )
        bosques.append(bosque)
        fuera = np.setdiff1d(idx_u, muestra)
        suma[fuera] += bosque.predict_proba(xv[fuera])[:, 1]
        veces[fuera] += 1
        if xp is not None and suma_prueba is not None:
            suma_prueba += bosque.predict_proba(xp)[:, 1]
    oob = np.full(len(x), np.nan)
    hay = veces > 0
    oob[hay] = suma[hay] / veces[hay]
    prueba = suma_prueba / rondas if suma_prueba is not None else None
    return oob, prueba, bosques


# --------------------------------------------------------------------------- métricas
def auc(nota: np.ndarray, positivo: np.ndarray) -> float:
    """ROC-AUC de positivos frente a sin etiqueta (Mann-Whitney, con empates)."""
    rangos = pd.Series(nota).rank(method="average").to_numpy()
    n_p, n_u = int(positivo.sum()), int((~positivo).sum())
    return float((rangos[positivo].sum() - n_p * (n_p + 1) / 2) / (n_p * n_u))


def en_top(nota: np.ndarray, positivo: np.ndarray, fraccion: float) -> float:
    """% de positivos que quedan en la fracción mejor del ranking."""
    k = max(1, int(round(len(nota) * fraccion)))
    mejores = np.argsort(-nota, kind="stable")[:k]
    return float(positivo[mejores].sum() / positivo.sum() * 100)


def metricas_pu(nota: np.ndarray, positivo: np.ndarray) -> dict[str, float]:
    return {
        "n": int(len(nota)),
        "positivos": int(positivo.sum()),
        "roc_auc": round(auc(nota, positivo), 4),
        **{
            f"pct_cpd_en_top_{int(f * 100)}": round(en_top(nota, positivo, f), 1)
            for f in TOP
        },
    }


def control_tamano(
    nota: np.ndarray, poblacion: np.ndarray, positivo: np.ndarray
) -> list[dict[str, Any]]:
    """AUC solo entre municipios grandes: ¿aporta el modelo algo más que el tamaño?"""
    filas = []
    for umbral in (10_000, 20_000, 50_000):
        sel = poblacion >= umbral
        p = positivo[sel]
        if 0 < p.sum() < len(p):
            filas.append(
                {
                    "poblacion_minima": umbral,
                    "municipios": int(sel.sum()),
                    "positivos": int(p.sum()),
                    "roc_auc_modelo": round(auc(nota[sel], p), 3),
                    "roc_auc_poblacion": round(auc(poblacion[sel], p), 3),
                }
            )
    return filas


def nota_positivos_fuera_de_muestra(
    x: pd.DataFrame, positivo: np.ndarray, provincia: pd.Series, params: dict[str, int]
) -> np.ndarray:
    """Nota de los positivos con modelos que no han visto su provincia.

    En el modelo final los positivos siempre se entrenan, así que su nota
    estaría inflada. Se usa una validación cruzada por provincias.
    """
    from sklearn.model_selection import GroupKFold

    nota = np.full(len(x), np.nan)
    for i, (ent, prueba) in enumerate(
        GroupKFold(n_splits=PLIEGUES_POSITIVOS).split(x, positivo, groups=provincia)
    ):
        _, pred, _ = pu_bagging(
            x.iloc[ent],
            positivo[ent],
            RONDAS_VALIDACION,
            x_prueba=x.iloc[prueba],
            semilla=SEMILLA + 1000 * (i + 1),
            min_samples_leaf=params["min_samples_leaf"],
            ratio_sin_etiqueta=params["ratio_sin_etiqueta"],
        )
        assert pred is not None
        nota[prueba] = pred
    return nota


# --------------------------------------------------------------------------- SHAP
def shap_medio(bosques: list[Any], x: pd.DataFrame, max_bosques: int = 20) -> Any:
    """Valores SHAP (clase positiva) promediados sobre varios bosques del bagging."""
    import shap

    xv = x.fillna(x.median())
    total = np.zeros(xv.shape)
    usados = bosques[:max_bosques]
    for b in usados:
        arr = np.asarray(shap.TreeExplainer(b).shap_values(xv, check_additivity=False))
        # Según la versión: (n, variables, clases) o [clase0, clase1]
        if arr.ndim == 3:
            arr = arr[..., 1] if arr.shape[-1] == 2 else arr[1]
        total += arr
    return total / len(usados)


# --------------------------------------------------------------------------- principal
def entrenar() -> tuple[pd.DataFrame, dict[str, Any]]:
    from proyecto_3_cpd.core import recomendador
    from proyecto_3_cpd.core.tipos_cpd import obtener_perfil

    t0 = time.time()
    m = datos.municipios()
    n_cpd = etiquetas(m)
    positivo = (n_cpd > 0).to_numpy()
    x = matriz(m)
    poblacion = m["poblacion"].fillna(0).to_numpy()
    print(
        f"  {positivo.sum()} municipios con CPD ({n_cpd.sum()} CPD) y "
        f"{(~positivo).sum()} sin etiqueta; {x.shape[1]} variables"
    )

    # 1) Reparto 60/20/20 por provincias
    ent, val, test = entrega.split_grupos_60_20_20(m["prov_code"])
    print(
        f"  60/20/20: {len(ent)}/{len(val)}/{len(test)} municipios; positivos "
        f"{positivo[ent].sum()}/{positivo[val].sum()}/{positivo[test].sum()}"
    )

    # 2) Validación: elegir hiperparámetros por ROC-AUC
    comparacion = []
    for params in REJILLA:
        _, pred, _ = pu_bagging(
            x.iloc[ent],
            positivo[ent],
            RONDAS_VALIDACION,
            x_prueba=x.iloc[val],
            min_samples_leaf=params["min_samples_leaf"],
            ratio_sin_etiqueta=params["ratio_sin_etiqueta"],
        )
        assert pred is not None
        comparacion.append({**params, **metricas_pu(pred, positivo[val])})
    elegido = max(comparacion, key=lambda c: c["roc_auc"])
    params = {
        "min_samples_leaf": int(elegido["min_samples_leaf"]),
        "ratio_sin_etiqueta": int(elegido["ratio_sin_etiqueta"]),
    }
    print(
        f"  validación: elegido {params} (AUC {elegido['roc_auc']}), "
        f"{time.time() - t0:.0f} s"
    )

    # 3) Test (una sola vez): modelo elegido entrenado con train + val
    ent_val = np.concatenate([ent, val])
    _, pred_test, _ = pu_bagging(
        x.iloc[ent_val],
        positivo[ent_val],
        RONDAS,
        x_prueba=x.iloc[test],
        min_samples_leaf=params["min_samples_leaf"],
        ratio_sin_etiqueta=params["ratio_sin_etiqueta"],
    )
    assert pred_test is not None
    p_test = positivo[test]
    multicriterio = (
        recomendador.evaluar(obtener_perfil("colocation"))["puntuacion"]
        .reindex(m.index)
        .to_numpy()
    )
    print(f"  test: {time.time() - t0:.0f} s")

    # 4) Modelo final con todos los municipios (nota que se publica)
    oob, _, bosques = pu_bagging(
        x,
        positivo,
        RONDAS,
        min_samples_leaf=params["min_samples_leaf"],
        ratio_sin_etiqueta=params["ratio_sin_etiqueta"],
    )
    nota_pos = nota_positivos_fuera_de_muestra(x, positivo, m["prov_code"], params)
    nota = np.where(positivo, nota_pos, oob)
    print(f"  modelo final: {time.time() - t0:.0f} s")

    valores_shap = shap_medio(bosques, x)
    imp = pd.Series(np.abs(valores_shap).mean(axis=0), index=x.columns)
    sentido = {}
    for j, c in enumerate(x.columns):
        v = x[c].fillna(x[c].median()).to_numpy()
        s = valores_shap[:, j]
        r = np.corrcoef(v, s)[0, 1] if np.std(v) > 0 and np.std(s) > 0 else 0.0
        sentido[str(c)] = round(float(np.nan_to_num(r)), 2)
    print(f"  SHAP: {time.time() - t0:.0f} s")

    shap_df = pd.DataFrame(valores_shap, index=x.index, columns=x.columns)
    razones = []
    for mun, fila in shap_df.iterrows():
        mejores = fila.sort_values(ascending=False).head(3)
        razones.append(
            {
                "mun_code": str(mun),
                **{f"razon_{i + 1}": str(c) for i, c in enumerate(mejores.index)},
                **{f"shap_{i + 1}": round(float(v), 4) for i, v in enumerate(mejores)},
            }
        )

    salida = pd.DataFrame(
        {
            "mun_code": m.index.astype(str),
            "prob_cpd_pu": np.round(nota, 4),
            "n_cpd_existentes": n_cpd.to_numpy(),
        }
    )
    salida["puesto_pu"] = salida["prob_cpd_pu"].rank(ascending=False, method="min")
    salida["puesto_pu"] = salida["puesto_pu"].astype(int)
    salida = salida.merge(pd.DataFrame(razones), on="mun_code")

    metricas = {
        "nombre": "Parecido con los sitios con CPD (Random Forest PU)",
        "filtro_web": ["contraste de la nota de viabilidad"],
        "objetivo": "Municipio con al menos un CPD (PU: positivos y sin etiqueta)",
        "tipo_validacion": "60/20/20 por provincia (split_grupos_60_20_20)",
        "n": {
            "train": len(ent),
            "val": len(val),
            "test": len(test),
            "positivos": int(positivo.sum()),
            "cpd": int(n_cpd.sum()),
        },
        "variables": list(x.columns),
        "etiquetas": ETIQUETAS,
        "variables_excluidas": EXCLUIDAS,
        "linea_base": {
            "nombre": "ordenar por población",
            "val": metricas_pu(poblacion[val], positivo[val]),
            "test": metricas_pu(poblacion[test], p_test),
        },
        "modelo": {
            "nombre": (
                f"PU bagging + Random Forest ({ARBOLES} árboles, hoja "
                f"{params['min_samples_leaf']}, {params['ratio_sin_etiqueta']} sin "
                "etiqueta por positivo)"
            ),
            "hiperparametros": params,
            "val": {k: v for k, v in elegido.items() if k not in params},
            "test": metricas_pu(pred_test, p_test),
        },
        "comparacion_validacion": comparacion,
        "referencia_multicriterio_test": metricas_pu(multicriterio[test], p_test),
        "control_tamano": control_tamano(nota, poblacion, positivo),
        "importancia_shap": {
            str(c): {"media_abs": round(float(v), 4), "sentido": sentido[str(c)]}
            for c, v in imp.sort_values(ascending=False).items()
        },
        "notas": [
            "Los sin etiqueta no son negativos: el AUC es una cota inferior.",
            f"Test con solo {int(p_test.sum())} municipios con CPD: métricas con mucha "
            "varianza.",
            "Ordenar por población acierta casi igual: los CPD actuales están en "
            "ciudades grandes (ver control_tamano).",
            "La nota multicriterio usa la cercanía a CPD y a IXP: en la comparación "
            "parte con ventaja.",
            "Los municipios con CPD reciben la nota de una validación cruzada por "
            "provincias (no se ven a sí mismos).",
        ],
        "segundos": round(time.time() - t0, 1),
    }
    return salida, metricas


def main() -> None:
    print(f"{ID} · Random Forest PU:")
    pred, metricas = entrenar()
    destino = entrega.guardar_entrega(ID, pred, metricas)
    t, b = metricas["modelo"]["test"], metricas["linea_base"]["test"]
    print(
        f"  test: ROC-AUC {t['roc_auc']} (población {b['roc_auc']}); CPD en el "
        f"top 10 %: {t['pct_cpd_en_top_10']} % (población {b['pct_cpd_en_top_10']} %)"
    )
    print(f"  -> {destino}")


if __name__ == "__main__":
    main()
