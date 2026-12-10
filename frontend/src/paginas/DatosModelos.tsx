// Modelos y datos: arquitectura, fichas de modelos, variables, catálogo y calidad.
import { useEffect, useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, DIMENSIONES, fmt } from '../api'
import type { PrevisionDemanda, PrevisionPrecio, ResultadosModelos } from '../api'
import RevisionModelos from '../componentes/RevisionModelos'
import { COLOR_DIMENSION } from '../componentes/color'
import EntregasModelos from '../componentes/EntregasModelos'
import { useIdioma, useTraducciones } from '../idioma'

const TT = { background: '#0f172a', border: '1px solid #1e293b', borderRadius: 8 }

type Catalogo = Awaited<ReturnType<typeof api.catalogo>>
type Variables = Awaited<ReturnType<typeof api.variables>>['variables']

const CARPETAS: Record<string, [string, string]> = {
  '00_maestro': ['Maestro de municipios', 'Municipality master'],
  '01_demografia': ['Demografía', 'Demographics'],
  '02_socioeconomico': ['Socioeconomía', 'Socio-economics'],
  '03_energia': ['Energía', 'Energy'],
  '04_agua': ['Agua', 'Water'],
  '05_clima': ['Clima', 'Climate'],
  '06_telecomunicaciones': ['Telecomunicaciones', 'Telecoms'],
  '07_logistica': ['Logística', 'Logistics'],
  '08_riesgos': ['Riesgos', 'Risks'],
  '09_ambiental': ['Medio ambiente', 'Environment'],
}

interface Modelo {
  nombre: string
  estado: 'produccion' | 'entrenado' | 'pendiente'
  tipo: string
  objetivo: string
  entrada: string
  validacion: string
  metrica?: string
}

export default function DatosModelos() {
  const [cat, setCat] = useState<Catalogo | null>(null)
  const [vars, setVars] = useState<Variables>([])
  const [demanda, setDemanda] = useState<PrevisionDemanda | null>(null)
  const [precio, setPrecio] = useState<PrevisionPrecio | null>(null)
  const [entrenados, setEntrenados] = useState<ResultadosModelos | null>(null)
  const { t } = useIdioma()
  const tr = useTraducciones()

  useEffect(() => {
    api.catalogo().then(setCat)
    api.variables().then((v) => setVars(v.variables))
    api.previsionDemanda('España').then(setDemanda)
    api.previsionPrecio().then(setPrecio)
    api.modelos().then(setEntrenados).catch(() => setEntrenados({}))
  }, [])
  const a1 = entrenados?.A1
  const a3 = entrenados?.A3

  const totalPlata = useMemo(
    () => cat?.plata.reduce((a, t) => ({ filas: a.filas + t.filas, mb: a.mb + t.mb }), { filas: 0, mb: 0 }),
    [cat],
  )
  const nulos = useMemo(
    () =>
      Object.entries(cat?.calidad_municipios.pct_nulos ?? {})
        .slice(0, 15)
        .map(([col, pct]) => ({ col, pct })),
    [cat],
  )

  const modelos: Modelo[] = [
    {
      nombre: t('Puntuación de viabilidad', 'Viability score'),
      estado: 'produccion',
      tipo: t('Multicriterio ponderado (percentiles + pesos por tipo de CPD)', 'Weighted multi-criteria (percentiles + weights per data centre type)'),
      objetivo: t('Nota 0–100 de cada municipio para cada tipo de CPD', '0–100 score for each municipality and data centre type'),
      entrada: `${vars.length || 27} ${t('variables en 8 dimensiones', 'variables in 8 dimensions')}`,
      validacion: t('Comprobación con los 106 CPD que ya existen (ver tarjeta del Random Forest)', 'Checked against the 106 existing data centres (see the Random Forest card)'),
    },
    {
      nombre: t('Modelo económico', 'Economic model'),
      estado: 'produccion',
      tipo: t('Ecuaciones de costes: PUE, CAPEX, OPEX, VAN, TIR', 'Cost equations: PUE, CAPEX, OPEX, NPV, IRR'),
      objetivo: t('Inversión, gasto mensual y retorno por municipio', 'Investment, monthly cost and payback per municipality'),
      entrada: t('Clima, precio del suelo, agua y luz (Eurostat)', 'Climate, land, water and electricity prices (Eurostat)'),
      validacion: t('Retornos de 7–10 años, en línea con el sector', '7–10 year paybacks, in line with the sector'),
    },
    a1
      ? {
          nombre: `A1 · ${t('Demanda eléctrica', 'Electricity demand')}`,
          estado: 'entrenado',
          tipo: t(
            'Ingenuo, ETS, SARIMA, SARIMAX con grados-día y GBM: se elige el mejor por comunidad',
            'Naive, ETS, SARIMA, SARIMAX with degree days and GBM: the best one per region is chosen',
          ),
          objetivo: t('Demanda mensual por comunidad hasta 2035', 'Monthly demand per region up to 2035'),
          entrada: t('REE 2015–2025 y temperatura NASA POWER ponderada por población', 'REE 2015–2025 and population-weighted NASA POWER temperature'),
          validacion: t(
            `Origen móvil: elección con 2022–2024, test en ${a1.test.anio}`,
            `Rolling origin: chosen on 2022–2024, tested on ${a1.test.anio}`,
          ),
          metrica: `MAPE ${a1.test.anio} ${fmt.n(a1.test.mape_medio_ganadores, 2)} % (${t('ingenuo', 'naive')} ${fmt.n(a1.test.mape_medio_ingenuo, 2)} %)`,
        }
      : {
          nombre: t('Demanda eléctrica', 'Electricity demand'),
          estado: 'entrenado',
          tipo: tr.modelo(demanda?.modelo) ?? 'ETS Holt-Winters',
          objetivo: t('Demanda mensual por comunidad a 10 años', 'Monthly demand per region, 10 years ahead'),
          entrada: t('REE, demanda mensual por CCAA 2015–2025', 'REE, monthly demand per region 2015–2025'),
          validacion: t('Backtest 24 meses frente a modelo ingenuo estacional', '24-month backtest against a seasonal naive model'),
          metrica: demanda
            ? `MAPE ${fmt.n(demanda.backtest.mape_modelo, 2)} % (${t('ingenuo', 'naive')} ${fmt.n(demanda.backtest.mape_ingenuo, 2)} %)`
            : undefined,
        },
    {
      nombre: t('Precio de la luz', 'Electricity price'),
      estado: 'entrenado',
      tipo: tr.modelo(precio?.modelo) ?? 'SARIMA',
      objetivo: t('Precio mayorista mensual a 3 años', 'Monthly wholesale price, 3 years ahead'),
      entrada: t('OMIE, precio medio mensual 2015–2025', 'OMIE, monthly average price 2015–2025'),
      validacion: t('Backtest de origen móvil (3 años)', 'Rolling-origin backtest (3 years)'),
      metrica: precio
        ? `MAE ${fmt.n(precio.backtest.mae_modelo, 1)} €/MWh (${t('ingenuo', 'naive')} ${fmt.n(precio.backtest.mae_ingenuo, 1)})`
        : undefined,
    },
    ...(a3
      ? [
          {
            nombre: `A3 · ${t('Escenarios de precio a 20 años', '20-year price scenarios')}`,
            estado: 'entrenado' as const,
            tipo: t('SARIMA + 10.000 trayectorias con bootstrap por bloques de 12 meses', 'SARIMA + 10,000 paths with 12-month block bootstrap'),
            objetivo: t('Precio medio anual hasta 2045: escenarios P10 / P50 / P90', 'Annual mean price up to 2045: P10 / P50 / P90 scenarios'),
            entrada: t('Precio spot de REE 2015–2025 (serie 600)', 'REE spot price 2015–2025 (series 600)'),
            validacion: t('Origen móvil 2019–2025 a 1 y 2 años, y cobertura del intervalo', 'Rolling origin 2019–2025 at 1 and 2 years, plus interval coverage'),
            metrica: a3.backtest['1_año']
              ? `MAE ${fmt.n(a3.backtest['1_año'].mae_eur_mwh.sarima_mediana, 1)} €/MWh (${t('ingenuo', 'naive')} ${fmt.n(a3.backtest['1_año'].mae_eur_mwh.ingenuo_ultimo_anio, 1)})`
              : undefined,
          },
        ]
      : []),
    {
      nombre: 'Random Forest PU',
      estado: 'pendiente',
      tipo: t('Positive-Unlabeled learning con Random Forest + SHAP', 'Positive-Unlabelled learning with Random Forest + SHAP'),
      objetivo: t('Probabilidad de que un municipio «se parezca» a donde ya hay CPD', 'Probability that a municipality “looks like” places that already host data centres'),
      entrada: t('106 CPD existentes como positivos, el resto sin etiqueta', '106 existing data centres as positives, the rest unlabelled'),
      validacion: t('Validación cruzada agrupada por provincia', 'Cross-validation grouped by province'),
    },
    {
      nombre: t('Imputación del alquiler', 'Rent imputation'),
      estado: 'pendiente',
      tipo: t('Random Forest de regresión', 'Random Forest regression'),
      objetivo: t('Alquiler de los municipios sin dato del Mitma', 'Rent for municipalities without Mitma data'),
      entrada: t('Renta, población, densidad, provincia', 'Income, population, density, province'),
      validacion: t('K-fold, MAE en €/mes', 'K-fold, MAE in €/month'),
    },
  ]

  return (
    <div className="pagina pagina-lectura">
      <header className="cab-lectura">
        <span className="antetitulo">{t('Transparencia', 'Transparency')}</span>
        <h1>{t('Modelos y datos', 'Models and data')}</h1>
        <p>
          {t(
            'De dónde sale cada número: la arquitectura del data lake, los modelos con su validación y la calidad de los datos.',
            'Where every number comes from: the data lake architecture, the models and their validation, and data quality.',
          )}
        </p>
      </header>

      <section className="tarjeta">
        <h2>{t('Arquitectura', 'Architecture')}</h2>
        <div className="flujo">
          {[
            [t('Fuentes', 'Sources'), t('~25 organismos', '~25 agencies'), 'INE, REE, AEMET, CNMC, MITECO, Mitma, OSM, PeeringDB…'],
            [t('Bronce', 'Bronze'), 'data/raw', t('Ficheros originales, nunca se modifican', 'Original files, never modified')],
            [t('Plata', 'Silver'), `${cat?.plata.length ?? '…'} ${t('tablas', 'tables')}`, `${fmt.n(totalPlata?.filas)} ${t('filas limpias, parquet zstd', 'clean rows, zstd parquet')}`],
            [t('Oro', 'Gold'), `${fmt.n(cat?.calidad_municipios.filas)} × ${cat?.calidad_municipios.columnas ?? '…'}`, t('Una fila por municipio, lista para el modelo', 'One row per municipality, ready for the model')],
            ['API', 'FastAPI', t('Puntuación, costes y previsiones al momento', 'Scores, costs and forecasts on demand')],
            ['Web', 'React + deck.gl', t('Mapa, simulador y fórmulas', 'Map, simulator and formulas')],
          ].map(([titulo, s, d], i) => (
            <div key={i} className="flujo-paso" style={{ animationDelay: `${i * 90}ms` }}>
              <b>{titulo}</b>
              <em>{s}</em>
              <span>{d}</span>
            </div>
          ))}
        </div>
      </section>

      <h2 className="titulo-seccion">{t('Modelos', 'Models')}</h2>
      <div className="modelos">
        {modelos.map((m) => (
          <article key={m.nombre} className={`modelo ${m.estado}`}>
            <header>
              <h3>{m.nombre}</h3>
              <span className={`estado ${m.estado}`}>
                {m.estado === 'produccion' ? t('En uso', 'In use') : m.estado === 'entrenado' ? t('Entrenado', 'Trained') : t('Pendiente', 'Pending')}
              </span>
            </header>
            <dl>
              <dt>{t('Tipo', 'Type')}</dt><dd>{m.tipo}</dd>
              <dt>{t('Objetivo', 'Target')}</dt><dd>{m.objetivo}</dd>
              <dt>{t('Datos', 'Data')}</dt><dd>{m.entrada}</dd>
              <dt>{t('Validación', 'Validation')}</dt><dd>{m.validacion}</dd>
              {m.metrica && (<><dt>{t('Resultado', 'Result')}</dt><dd className="metrica-modelo">{m.metrica}</dd></>)}
            </dl>
          </article>
        ))}
      </div>

      <h2 className="titulo-seccion">{t('Revisión de modelos entrenados', 'Trained model review')}</h2>
      <RevisionModelos r={entrenados} />

      <EntregasModelos />
      <section className="tarjeta">
        <h2>{t('Variables de la puntuación', 'Score variables')}</h2>
        <div className="variables">
          {DIMENSIONES.map((d) => (
            <div key={d} className="dimension">
              <h4 style={{ color: COLOR_DIMENSION[d] }}>{tr.dimension(d)}</h4>
              <ul>
                {vars.filter((v) => v.dimension === d).map((v) => (
                  <li key={v.columna} title={v.descripcion || v.columna}>
                    <span>{tr.variable(v.columna, v.etiqueta)}</span>
                    <em>{v.mas_es_mejor ? t('↑ mejor', '↑ better') : t('↓ mejor', '↓ better')}</em>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <div className="rejilla-2">
        <section className="tarjeta">
          <h2>{t('Catálogo de la capa Plata', 'Silver layer catalogue')}</h2>
          {cat ? (
            <table className="tabla tabla-compacta">
              <thead>
                <tr>
                  <th>{t('Tema', 'Topic')}</th><th>{t('Tabla', 'Table')}</th><th>{t('Filas', 'Rows')}</th><th>Col.</th><th>MB</th>
                </tr>
              </thead>
              <tbody>
                {cat.plata.map((x) => (
                  <tr key={x.carpeta + x.tabla}>
                    <td>{CARPETAS[x.carpeta] ? t(...CARPETAS[x.carpeta]) : x.carpeta}</td>
                    <td><code>{x.tabla}</code></td>
                    <td>{fmt.n(x.filas)}</td>
                    <td>{x.columnas}</td>
                    <td>{fmt.n(x.mb, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="esqueleto" style={{ height: 400 }} />
          )}
        </section>
        <section className="tarjeta">
          <h2>{t('Calidad: datos que faltan', 'Quality: missing data')}</h2>
          <p className="ayuda">
            {t(
              'Porcentaje de municipios sin dato en cada columna de la tabla Oro (las 15 con más huecos). En la puntuación, un dato que falta cuenta como neutro (percentil 50).',
              'Share of municipalities with no value in each Gold table column (the 15 with most gaps). In the score, a missing value counts as neutral (50th percentile).',
            )}
          </p>
          <ResponsiveContainer width="100%" height={430}>
            <BarChart data={nulos} layout="vertical" margin={{ left: 10 }}>
              <CartesianGrid stroke="rgba(255,255,255,.06)" horizontal={false} />
              <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fill: '#64748b', fontSize: 11 }} />
              <YAxis type="category" dataKey="col" tick={{ fill: '#cbd5e1', fontSize: 10 }} width={190} />
              <Tooltip contentStyle={TT} formatter={(v) => fmt.pct(Number(v), 1)} />
              <Bar dataKey="pct" fill="#f472b6" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </section>
      </div>
    </div>
  )
}
