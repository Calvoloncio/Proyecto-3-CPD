# Parche web: ver C1 y A3 en la página «Modelos y datos»

Añade a la web una sección **«Modelos entregados por el grupo»** con:

- una tarjeta por modelo entregado (`data/gold/modelos/<ID>/metricas.json`) con su resultado real frente a la línea base,
- la gráfica de **escenarios del precio de la luz hasta 2045** (A3),
- un **buscador de municipio** que muestra su alquiler en €/m² (C1), indicando si es dato real o estimado.

Si no existe ninguna entrega, la sección no aparece y la página queda como estaba.

Necesita haber copiado antes el kit anterior (`cpd-modelos-kit`) con `data/gold/modelos/A3` y `C1`.

## Ficheros nuevos (se copian tal cual)

| Fichero | Qué es |
|---|---|
| `proyecto_3_cpd/api/entregas.py` | 3 endpoints nuevos bajo `/api/modelos/...` |
| `frontend/src/componentes/EntregasModelos.tsx` | La sección de la web |
| `tests/test_api_entregas.py` | 6 tests de los endpoints |

## Cuatro líneas que añadir a mano (2 ficheros existentes)

**1. `proyecto_3_cpd/api/main.py`**

Cambia la línea de importación:

```python
from proyecto_3_cpd.api import capas
```
por
```python
from proyecto_3_cpd.api import capas, entregas
```

y añade, justo después del bloque `app.add_middleware(CORSMiddleware, ...)` (antes de `def respuesta`):

```python
app.include_router(entregas.router)
```

**2. `frontend/src/paginas/DatosModelos.tsx`**

Debajo de `import { COLOR_DIMENSION } from '../componentes/color'` añade:

```tsx
import EntregasModelos from '../componentes/EntregasModelos'
```

y justo encima de `<section className="tarjeta">` que contiene `<h2>Variables de la puntuación</h2>` añade:

```tsx
      <EntregasModelos />
```

## Probarlo (PowerShell, dos terminales)

```powershell
# Terminal 1, raíz del repo
uv run python -m uvicorn proyecto_3_cpd.api.main:app --reload --reload-dir proyecto_3_cpd

# Terminal 2
cd frontend
npm run dev
```

Abre `http://localhost:5173`, entra en **Modelos y datos** y baja hasta «Modelos entregados por el grupo».

Qué deberías ver:
- Tarjetas **C1** y **A3** con su MAE de test (C1: 0,58 €/m² frente a 0,85; A3: 29 €/MWh frente a 62).
- La banda de escenarios 2026-2045 (en 2030: ~34 bajo, ~79 medio y ~180 alto, en €/MWh).
- En el buscador, p. ej. «Madrid» → ~14,0 €/m², dato real; «Rociana del Condado» → ~4,3 €/m², estimado (±17 %).

Comprobación sin web: abre `http://127.0.0.1:8000/api/modelos/entregas` o `/docs`.

Tests: `uv run python -m pytest tests/test_api_entregas.py -v` (deben salir 6 passed).

## Deshacerlo

Los tres ficheros nuevos se borran sin más y las cuatro líneas se quitan. Si has hecho commit en una rama de pruebas, basta con no mezclarla.

## Lo que verifiqué y lo que no

- Verificado: los endpoints responden con tus datos (arrancando uvicorn y consultándolos), la suite completa del repo pasa (59 tests), `ruff` y `mypy --strict` pasan y TypeScript compila sin errores.
- **No verificado: cómo se ve la página.** No he podido abrir el navegador, así que el aspecto (colores, tamaño, que la banda de la gráfica quede bien) hay que mirarlo con tus ojos. Reutiliza las clases CSS que ya tiene la página, pero puede necesitar algún retoque.
- C1 está en €/m² y el simulador de la web usa `alquiler_mensual_eur` (€/mes). Este parche **muestra** C1, pero **no cambia** el cálculo del recomendador. Conectarlos es una decisión de producto (qué superficie típica usar).
