# E1 · Random Forest PU (parecido con los sitios donde ya hay CPD)

```bash
python -m proyecto_3_cpd.modelos.e1_pu   # ~2 min; escribe data/gold/modelos/E1/
```

Código: `proyecto_3_cpd/modelos/e1_pu.py`. Sigue el [contrato de los modelos](modelos_contrato.md):
reparto 60/20/20 por provincias, `random_state = 42`, línea base ingenua y entrega con
`entrega.guardar_entrega()`. En la web sale en **Modelos y datos → Modelos entregados por el
grupo** (tarjeta, gráfico SHAP, control por tamaño y consulta por municipio). API:
`GET /api/modelos/E1/resumen` y `GET /api/modelos/E1/{mun_code}`.

## Pregunta

¿Cuánto se parece cada municipio a los sitios donde ya se han instalado centros de datos?
Es una visión complementaria a la nota multicriterio: esa nota dice qué sitio es bueno según
criterios técnicos; esta dice dónde ha decidido instalarse el mercado.

## Datos y método

- **Etiquetas.** Los 106 CPD conocidos (PeeringDB y OpenStreetMap) se asignan al municipio cuyo
  polígono los contiene (los 3 sin coordenadas, por el nombre de su ciudad): 105 CPD en
  **49 municipios positivos**. Los otros 8.082 son **sin etiqueta**, no negativos: que hoy no
  haya un CPD no significa que el sitio no sirva. Por eso se usa aprendizaje PU.
- **PU bagging** (Mordelet y Vert, 2014): en cada ronda, un Random Forest (200 árboles) con todos
  los positivos frente a una muestra aleatoria de municipios sin etiqueta; se puntúan los que no
  entraron en la muestra y la nota es la media de 100 rondas.
- **40 variables** de energía, agua, riesgos, clima, telecomunicaciones, logística, talento y
  costes. Se **excluyen a propósito** las que contienen la respuesta: distancia y nº de CPD
  existentes, distancia a un punto neutro (los IXP están dentro de los CPD) y las coordenadas
  (el modelo aprendería «estar cerca de Madrid»).

## Validación (60/20/20 por provincias)

- **Validación:** se comparan 6 combinaciones (tamaño mínimo de hoja 1/2/5 × 1 o 3 municipios
  sin etiqueta por positivo) y se elige la de mayor ROC-AUC.
- **Test:** se mira una sola vez, con el modelo elegido entrenado en train + val.
- **Métricas:** ROC-AUC de positivos frente a sin etiqueta (una cota inferior del AUC real) y %
  de municipios con CPD que quedan en el 5 % y el 10 % mejor del ranking.
- **Línea base ingenua:** ordenar por población.

Los valores exactos están en `data/gold/modelos/E1/metricas.json`. En la primera entrega
(2026-12-09): test con 1.637 municipios y 10 positivos, **ROC-AUC 0,976** (población 0,964) y
**90 %** de los CPD en el top 10 % (población 80 %). Con solo 10 positivos en test, las
métricas tienen mucha varianza.

**Control por tamaño.** Casi todos los CPD están en ciudades grandes, así que la población sola
ya acierta mucho. `control_tamano` repite el AUC solo entre municipios de más de 10.000,
20.000 y 50.000 habitantes: ahí la población gana al modelo, es decir, el modelo aprende sobre
todo el tamaño.

**SHAP.** Lo que más pesa: población, densidad, trabajadores que llegan a la zona, precio del
suelo, cercanía a una autopista y a un aeropuerto, alquiler, subestaciones cercanas y fibra.
Todo en el sentido esperado.

## Conclusiones (para la defensa)

1. El modelo reconoce bien dónde están los CPD sin ver la provincia, pero **apenas mejora a
   ordenar por población**: los CPD actuales son sobre todo colocation en áreas metropolitanas,
   y eso va unido al tamaño de la ciudad.
2. **La nota multicriterio y E1 miden cosas distintas.** La nota multicriterio premia también lo
   que buscan los CPD nuevos y grandes (suelo barato, clima frío, capacidad de red, poco estrés
   hídrico), que no suele estar en el centro de las ciudades. La web busca sitios para CPD
   futuros, no copiar dónde están los de hoy.
3. **Usos:** detectar municipios que se parecen a los sitios con CPD pero aún no tienen ninguno, y
   servir de contraste a la nota multicriterio.
4. **Limitaciones:** solo 49 positivos; las etiquetas dependen de lo que PeeringDB y OSM tengan
   registrado (faltan CPD privados y campus en construcción); un modelo PU aprende dónde *están*
   los CPD, no dónde *deberían* estar.
