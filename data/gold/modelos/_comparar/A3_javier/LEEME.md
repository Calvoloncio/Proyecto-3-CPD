# A3 de Javier (conservado para comparar, NO está en uso)

Entrega original del PR #4 (`feature/kit-modelos`), movida aquí desde `data/gold/modelos/A3/`
al unir `main` con `modelos/bloque-a`. No se ha borrado nada.

**El A3 en uso es el de `data/gold/modelos/A3/`** (`proyecto_3_cpd/modelos/a3_precio.py`).

## Por qué no se usa este

- Se entrenó con la serie de precios antigua, que desde junio de 2021 mezclaba la tarifa
  regulada (PVPC) con el precio mayorista. Por eso el precio medio 2015-2025 sale en ~98 €/MWh,
  cuando el mayorista real es 70,5 €/MWh.
- Sus escenarios 2026-2045 quedan altos: central 78,2 y alto 168,7 €/MWh. Con los datos
  corregidos, el mismo método da 63,5 y 110,3 (+23 % y +53 % por culpa de los datos).
- Su notebook (`A3_precio_luz_escenarios.ipynb`) se borró de `main` en el commit
  «Solucion de errores», así que no se puede volver a generar desde el repo.

## Comparación con los mismos datos corregidos

| Prueba | Javier | En uso | Diferencia |
|---|---|---|---|
| Test 60/20/20 (27 meses) | 24,0 €/MWh | 23,3 €/MWh | En uso, 3 % menos de error |
| 1 año vista (2018-2024) | 17,4 | 14,6 | En uso, 16 % menos de error |
| 2 años vista | 38,9 | 40,0 | Javier, 3 % menos de error |
| Años reales dentro de la banda P10-P90 | 71 % / 50 % | 71 % / 50 % | Igual |

El método es el mismo (SARIMA(1,0,0)(1,0,0)12 sobre el logaritmo del precio). Con datos corregidos
los dos dan casi lo mismo. Javier no hizo nada mal: la diferencia está en los datos.

Explicación completa: el apartado «A3 duplicado» del documento del grupo.
