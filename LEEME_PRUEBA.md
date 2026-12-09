# Kit de modelos · Proyecto 3 CPD

Todo lo necesario para que el grupo entrene y entregue modelos con el mismo formato (reparto **60/20/20**),
más dos modelos de ejemplo que ya funcionan con vuestros datos.

## Qué trae

| Fichero | Para qué |
|---|---|
| `proyecto_3_cpd/modelos/entrega.py` | Split 60/20/20 (temporal y por provincia), métricas y `guardar_entrega()` que valida el contrato |
| `proyecto_3_cpd/modelos/tabla_final.py` | Une las entregas de todos los modelos en `data/gold/tabla_final.parquet` |
| `tests/test_entrega.py` | 19 tests de lo anterior |
| `notebooks/_plantilla_modelo.ipynb` | Plantilla en blanco para cada compañero |
| `notebooks/C1_alquiler.ipynb` | Ejemplo **por provincia** (imputar el alquiler de 5.515 municipios) |
| `notebooks/A3_precio_luz_escenarios.ipynb` | Ejemplo **temporal** (escenarios de precio de la luz a 2045) |
| `data/gold/modelos/C1/`, `A3/` | Entregas ya generadas por los ejemplos |
| `docs/modelos_contrato.md` | Reglas y columnas que entrega cada modelo (para pasar al grupo) |
| `gitignore_anadir.txt` | Líneas para añadir a `.gitignore` (ver el aviso de abajo) |

## Cómo probarlo (5 minutos)

Desde la **raíz del repo**, con `data/gold` y `data/silver` ya generados:

```bash
# 1. Descomprime este zip SOBRE la raíz del repo (se mezclan carpetas; no pisa nada existente)

# 2. Dependencias para notebooks (una vez)
uv add --dev ipykernel nbstripout
uv run nbstripout --install          # los notebooks se suben sin salidas, evita conflictos

# 3. Tests
uv run pytest tests/test_entrega.py -v          # deben salir 19 passed

# 4. Tabla final con las dos entregas de ejemplo
uv run python -m proyecto_3_cpd.modelos.tabla_final
#    -> 8131 municipios x 11 columnas, cobertura 100 % de A3 y C1

# 5. Reejecutar un ejemplo entero (C1 tarda ~15 s)
#    Abre notebooks/C1_alquiler.ipynb en VS Code o Jupyter, kernel = .venv, "Ejecutar todo".
```

Los notebooks no necesitan librerías nuevas: usan solo lo que ya está en `pyproject.toml`
(pandas, scikit-learn, statsmodels, matplotlib).

## Qué ha salido en los ejemplos (con vuestros datos)

**C1 · alquiler** (60/20/20 por provincia: 24 / 14 / 14 provincias)

| | MAE test (€/m²) | R² test |
|---|---:|---:|
| Línea base: mediana provincial (lo que hace hoy la app) | 0,85 | 0,22 |
| HistGradientBoosting (elegido en validación) | **0,58** | **0,63** |

**A3 · precio luz** (60/20/20 temporal: 79 / 26 / 27 meses)

| | MAE test (€/MWh) |
|---|---:|
| Ingenuo estacional | 62,5 |
| Media últimos 3 años | 78,2 |
| ETS amortiguado (elegido en validación) | 29,1 |
| SARIMA (motor de los escenarios) | 22,7 |

Escenarios 2026-2045: bajo ~35 · medio ~78 · alto ~175 €/MWh.

## Cosas que hay que saber

1. **Aviso importante: el `.gitignore` actual ignora todo `data/*`**, así que las entregas
   (`data/gold/modelos/<ID>/`) **no se subirían a git** y los compañeros no verían lo de los demás.
   Añade al final de `.gitignore` el contenido de `gitignore_anadir.txt`. Comprobado: con esas líneas se suben solo
   las entregas; `municipios.parquet`, Plata y `tabla_final.parquet` siguen ignorados.
2. **Datos de C1:** hay 2.616 municipios con €/m² de vivienda colectiva (el plan hablaba de ~3.500; esa cifra
   cuenta también unifamiliar y €/mes). Los imputados salen más baratos que los reales (media 3,9 frente a 5,5 €/m²):
   es esperable en pueblos pequeños, pero el test no lo mide, porque el modelo se evalúa sobre municipios con dato.
3. **A3, la validación engaña:** el 20 % de validación (ago-2021 a sep-2023) contiene la crisis del gas y todos los
   modelos fallan ahí (R² negativo). En test, que es más tranquilo, sí funcionan. Hay que decirlo en la defensa.
4. **A3, bug que se evitó (y que afecta a `series.py`):** con `SARIMAX(trend="c")` la constante es un intercepto,
   no la media. Con los coeficientes que salen (AR 0,91 y 0,77) la media implícita es ~4 €/MWh y el precio previsto
   se hunde. El ejemplo centra la serie en su media. `proyecto_3_cpd/modelos/series.py` (línea 82) usa `trend="c"`:
   con él, la previsión del precio sale **50 €/MWh a 12 meses, 29 a 24 y 19 a 36** (comprobado con vuestros datos),
   cuando el precio de 2025 estaba en torno a 80-95. Si la web muestra esa previsión, conviene revisarla.
5. **El precio mayorista es nacional**: A3 da el mismo valor a todos los municipios. Lo que diferencia sitios vendrá de A4 y B3.
6. Los modelos son sklearn puro (sin LightGBM/CatBoost) para no tocar dependencias. Si alguien los quiere:
   `uv add lightgbm` en su rama, y avisa porque cambia `uv.lock`.

## Lo que NO he hecho

- No he probado en Windows ni con vuestro `.venv`; lo he ejecutado con Python 3.12 en Linux contra vuestros
  parquets. Las versiones de pandas/scikit-learn/statsmodels pueden diferir un poco de las vuestras (`uv.lock`).
- Los otros 20 modelos no están hechos, solo el marco común y estos dos ejemplos.
- El motor de filtros y las fórmulas de CAPEX/OPEX ya existen en `core/recomendador.py` y `core/costes.py`;
  no los he tocado. Falta conectarlos con `tabla_final.parquet`.
