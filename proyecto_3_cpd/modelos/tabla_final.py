"""Une las entregas de todos los modelos en una tabla por municipio.

Lee data/gold/modelos/<id>/por_municipio.parquet (o predicciones.parquet si ya
tiene mun_code) y las pega a la identificación del municipio. El resultado
(data/gold/tabla_final.parquet) es lo que filtra la web.

    python -m proyecto_3_cpd.modelos.tabla_final
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from proyecto_3_cpd.modelos import entrega

IDENT = ["mun_code", "mun_name", "prov_code", "prov_name", "ccaa_name"]


def _fichero_municipal(carpeta: Path) -> pd.DataFrame | None:
    for nombre in ("por_municipio.parquet", "predicciones.parquet"):
        f = carpeta / nombre
        if f.exists():
            df = pd.read_parquet(f)
            if "mun_code" in df.columns:
                return df
    return None


def construir_tabla_final(guardar: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (tabla, informe). El informe lista cada modelo y su cobertura."""
    base = pd.read_parquet(entrega.GOLD_DIR / "municipios.parquet", columns=IDENT)
    base["mun_code"] = base["mun_code"].astype(str)
    tabla = base.copy()
    filas: list[dict[str, object]] = []
    # Las carpetas que empiezan por «_» (p. ej. _comparar) no son entregas
    carpetas = sorted(
        p
        for p in entrega.MODELOS_DIR.glob("*")
        if p.is_dir() and not p.name.startswith("_")
    )
    for carpeta in carpetas:
        df = _fichero_municipal(carpeta)
        if df is None:
            filas.append(
                {"modelo": carpeta.name, "estado": "sin fichero por municipio"}
            )
            continue
        repetidas = (set(df.columns) - {"mun_code"}) & set(tabla.columns)
        if repetidas:
            raise ValueError(
                f"{carpeta.name}: columnas ya existentes {sorted(repetidas)}. "
                "Cada columna la entrega un solo modelo."
            )
        tabla = tabla.merge(df, on="mun_code", how="left")
        cols = [c for c in df.columns if c != "mun_code"]
        metr = carpeta / "metricas.json"
        entrenado = (
            json.loads(metr.read_text(encoding="utf-8")).get("fecha_entrenamiento", "?")
            if metr.exists()
            else "sin metricas.json"
        )
        filas.append(
            {
                "modelo": carpeta.name,
                "estado": "ok",
                "columnas": ", ".join(cols),
                "cobertura_pct": round(
                    float(tabla[cols].notna().all(axis=1).mean() * 100), 1
                ),
                "entrenado": entrenado,
            }
        )
    if guardar:
        tabla.to_parquet(
            entrega.GOLD_DIR / "tabla_final.parquet", compression="zstd", index=False
        )
    return tabla, pd.DataFrame(filas)


if __name__ == "__main__":
    t, informe = construir_tabla_final()
    print(informe.to_string(index=False))
    print(f"\nTabla final: {t.shape[0]} municipios x {t.shape[1]} columnas")
