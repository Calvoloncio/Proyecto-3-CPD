// Modelos entregados por el grupo (data/gold/modelos): métricas reales, escenarios de A3 y alquiler de C1.
// Componente independiente: se enchufa en la página «Modelos y datos» con una sola línea.
import { useEffect, useMemo, useState } from 'react'
import { Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, fmt } from '../api'
import { useIdioma, useTraducciones } from '../idioma'
import { COLOR } from './color'

const TT = { background: '#0f172a', border: '1px solid #1e293b', borderRadius: 8 }

interface Metricas {
  mae?: number
  n?: number
  r2?: number
  mape_pct?: number
  // Modelos de clasificación (E1)
  roc_auc?: number
  pct_cpd_en_top_10?: number
}
interface Resumen {
  id: string
  nombre: string
  tipo_validacion: string
  fecha_entrenamiento: string
  linea_base: { nombre: string; test: Metricas | Record<string, Metricas> }
  modelo: { nombre: string; test: Metricas; resultado?: ResultadoD6 }
  modelo_escenarios?: { nombre: string; test: Metricas }
  notas?: string[]
}
// D6 (Montecarlo): no hay test, se resume la distribución del VAN
interface ResultadoD6 {
  prob_van_positivo_media: number
  pct_municipios_prob_80: number
  van_p50_mediana_meur: number
  anios_retorno_mediana: number
}
interface Escenarios {
  historico: { anio: number[]; valor: number[] }
  escenarios: { anio: number[]; p10: number[]; p50: number[]; p90: number[] }
}
interface Alquiler {
  mun_code: string
  alquiler_eur_m2: number
  es_real: boolean
  error_log_sd: number | null
}

// B1: puntos de % de llenado de los embalses · B3: °C de la proyección del clima
const UNIDAD: Record<string, string> = { C1: '€/m²', A3: '€/MWh', A4: '€/MWh', B1: 'pp', B3: '°C' }

// Los textos de metricas.json están en español; en inglés se traducen aquí. Si un
// texto cambia y no está en la tabla, se muestra tal cual.
const EN_ENTREGA: Record<string, string> = {
  'Demanda eléctrica mensual por comunidad autónoma': 'Monthly electricity demand per region',
  'Origen móvil: elegir en 2022-2024, test 2025': 'Rolling origin: chosen on 2022-2024, tested on 2025',
  'El mejor de 5 por comunidad (SARIMAX, ETS, GBM, SARIMA, ingenuo)': 'Best of 5 per region (SARIMAX, ETS, GBM, SARIMA, naive)',
  'ingenuo estacional (mismo mes del año anterior)': 'seasonal naive (same month last year)',
  'Precio de la electricidad a largo plazo, por escenarios': 'Long-term electricity price scenarios',
  'Origen móvil 2018-2024, precio medio del año siguiente': 'Rolling origin 2018-2024, mean price of the following year',
  'SARIMA(1,0,0)(1,0,0)12 con constante sobre log(precio)': 'SARIMA(1,0,0)(1,0,0)12 with constant on log(price)',
  'repetir el último año / media de los 3 últimos': 'repeat last year / mean of the last 3',
  'Precio industrial real de la electricidad': 'Actual industrial electricity price',
  '60/20/20 temporal por semestres (split_temporal_60_20_20)': '60/20/20 time split by half-year (split_temporal_60_20_20)',
  'Regresión: a + b1 · spot + b2 · spot del semestre anterior': 'Regression: a + b1 · spot + b2 · previous half-year spot',
  'mejor de: repetir el último precio / factor fijo': 'best of: repeat last price / fixed factor',
  'Sequía y embalses: reservas por cuenca + SPI-12 + Aqueduct': 'Drought and reservoirs: storage per basin + SPI-12 + Aqueduct',
  '60/20/20 temporal por meses (split_temporal_60_20_20), previsiones a 12 meses con origen móvil':
    '60/20/20 time split by month (split_temporal_60_20_20), 12-month rolling-origin forecasts',
  'SARIMA u Holt-Winters, elegido por cuenca en validación': 'SARIMA or Holt-Winters, chosen per basin on validation',
  'Repetir los últimos 12 meses (ingenuo estacional)': 'Repeat the last 12 months (seasonal naive)',
  'PUE futuro: proyección del clima + modelo físico horario': 'Future PUE: climate projection + hourly physical model',
  '60/20/20 temporal por años (split_temporal_60_20_20)': '60/20/20 time split by year (split_temporal_60_20_20)',
  'Tendencia lineal (MCO) con todos los años del clima + PUE físico horario':
    'Linear trend (OLS) on all climate years + hourly physical PUE',
  'Media de los años de entrenamiento': 'Mean of the training years',
  'Imputación del alquiler municipal': 'Municipal rent imputation',
  '60/20/20 por provincia (split_grupos_60_20_20)': '60/20/20 by province (split_grupos_60_20_20)',
  'HistGB prof=3 lr=0.1': 'HistGB depth=3 lr=0.1',
  'mediana provincial (sin el propio municipio)': 'provincial median (excluding the municipality itself)',
  'Montecarlo del VAN': 'NPV Monte Carlo',
  'Backtest no aplicable; análisis de sensibilidad por percentiles': 'No backtest possible; sensitivity analysis by percentiles',
  'Montecarlo de costes del perfil hyperscale': 'Cost Monte Carlo for the hyperscale profile',
  'VAN determinista existente (mismos costes sin muestreo)': 'Existing deterministic NPV (same costs, no sampling)',
  'Parecido con los sitios con CPD (Random Forest PU)': 'Similarity to data centre sites (Random Forest PU)',
  'PU bagging + Random Forest (200 árboles, hoja 5, 3 sin etiqueta por positivo)':
    'PU bagging + Random Forest (200 trees, leaf 5, 3 unlabelled per positive)',
  'ordenar por población': 'rank by population',
  'Distancia a un CPD existente: es la propia etiqueta': 'Distance to an existing data centre: it is the label itself',
  'Nº de CPD cercanos: es la propia etiqueta': 'Number of nearby data centres: it is the label itself',
  'Los puntos neutros (IXP) están dentro de los CPD': 'Internet exchanges (IXP) are housed inside data centres',
  'Coordenadas: el modelo aprendería «estar cerca de Madrid»': 'Coordinates: the model would learn “being near Madrid”',
}

function useTexto() {
  const { idioma } = useIdioma()
  return (s: string | null | undefined) => (s ? (idioma === 'en' ? EN_ENTREGA[s] ?? s : s) : '—')
}

async function obtener<T>(url: string): Promise<T> {
  const r = await fetch(url)
  if (!r.ok) {
    let detalle = r.statusText
    try {
      detalle = (await r.json()).detail ?? detalle
    } catch {
      /* sin JSON */
    }
    throw new Error(String(detalle))
  }
  return r.json() as Promise<T>
}

// La línea base de test puede ser un único bloque de métricas (C1) o varios (A3: ingenuo y media 3 años).
function maeBase(test: Resumen['linea_base']['test']): number | undefined {
  if (typeof (test as Metricas).mae === 'number') return (test as Metricas).mae
  const maes = Object.values(test as Record<string, Metricas>).map((m) => m.mae).filter((v): v is number => typeof v === 'number')
  return maes.length ? Math.min(...maes) : undefined
}

function Tarjeta({ m }: { m: Resumen }) {
  const { t } = useIdioma()
  const tx = useTexto()
  const u = UNIDAD[m.id] ?? ''
  const base = maeBase(m.linea_base.test)
  const mae = m.modelo.test.mae
  const mejora = base && mae != null ? (1 - mae / base) * 100 : undefined
  // Clasificación (E1): ROC-AUC en vez de MAE
  const auc = m.modelo.test.roc_auc
  const cab = (
    <header>
      <h3>{m.id} · {tx(m.nombre)}</h3>
      <span className="estado entrenado">{t('Entregado', 'Delivered')}</span>
    </header>
  )
  // Simulación (D6): sin test, resumen de la distribución del VAN
  const d6 = m.modelo.resultado
  if (d6) {
    return (
      <article className="modelo entrenado">
        {cab}
        <dl>
          <dt>{t('Modelo', 'Model')}</dt><dd>{tx(m.modelo.nombre)}</dd>
          <dt>{t('Validación', 'Validation')}</dt><dd>{tx(m.tipo_validacion)}</dd>
          <dt>{t('Resultado', 'Result')}</dt>
          <dd className="metrica-modelo">
            {t('P(VAN > 0) media', 'Mean P(NPV > 0)')} {fmt.pct(d6.prob_van_positivo_media * 100, 1)} ·{' '}
            {t('VAN mediano', 'Median NPV')} {fmt.n(d6.van_p50_mediana_meur, 0)} M€ · {t('retorno', 'payback')}{' '}
            {fmt.n(d6.anios_retorno_mediana, 1)} {t('años', 'years')}
          </dd>
        </dl>
      </article>
    )
  }
  if (auc != null) {
    const b = m.linea_base.test as Metricas
    return (
      <article className="modelo entrenado">
        {cab}
        <dl>
          <dt>{t('Modelo', 'Model')}</dt><dd>{tx(m.modelo.nombre)}</dd>
          <dt>{t('Validación', 'Validation')}</dt><dd>{tx(m.tipo_validacion)}</dd>
          <dt>{t('Resultado', 'Result')}</dt>
          <dd className="metrica-modelo">
            ROC-AUC test {fmt.n(auc, 3)}
            {b.roc_auc != null && ` (${tx(m.linea_base.nombre)}: ${fmt.n(b.roc_auc, 3)})`}
            {m.modelo.test.pct_cpd_en_top_10 != null &&
              ` · ${fmt.pct(m.modelo.test.pct_cpd_en_top_10, 0)} ${t('de los CPD en el top 10 %', 'of data centres in the top 10 %')}`}
          </dd>
        </dl>
      </article>
    )
  }
  return (
    <article className="modelo entrenado">
      {cab}
      <dl>
        <dt>{t('Modelo', 'Model')}</dt><dd>{tx(m.modelo.nombre)}</dd>
        <dt>{t('Validación', 'Validation')}</dt><dd>{tx(m.tipo_validacion)}</dd>
        <dt>{t('Resultado', 'Result')}</dt>
        <dd className="metrica-modelo">
          {mae == null && m.modelo.test.mape_pct != null ? (
            // Modelos que se miden en % (A1): MAPE en lugar de MAE
            <>
              MAPE test {fmt.n(m.modelo.test.mape_pct, 2)} %
              {(m.linea_base.test as Metricas).mape_pct != null &&
                ` (${t('línea base', 'baseline')} ${fmt.n((m.linea_base.test as Metricas).mape_pct, 2)} %)`}
            </>
          ) : (
            <>
              MAE test {fmt.n(mae, 2)} {u}
              {base != null && ` (${t('línea base', 'baseline')} ${fmt.n(base, 2)})`}
              {mejora != null && ` · ${fmt.n(mejora, 0)} % ${t('menos error', 'less error')}`}
            </>
          )}
        </dd>
        {m.modelo_escenarios && (
          <>
            <dt>{t('Escenarios', 'Scenarios')}</dt>
            <dd>{tx(m.modelo_escenarios.nombre)} · MAE test {fmt.n(m.modelo_escenarios.test.mae, 2)} {u}</dd>
          </>
        )}
      </dl>
    </article>
  )
}

function GraficaEscenarios({ d }: { d: Escenarios }) {
  const { t } = useIdioma()
  const datos = useMemo(() => {
    const h = d.historico.anio.map((a, i) => ({ anio: a, historico: d.historico.valor[i] }))
    const e = d.escenarios.anio.map((a, i) => ({
      anio: a,
      p50: d.escenarios.p50[i],
      base: d.escenarios.p10[i],
      banda: d.escenarios.p90[i] - d.escenarios.p10[i],
      p10: d.escenarios.p10[i],
      p90: d.escenarios.p90[i],
    }))
    return [...h, ...e]
  }, [d])
  return (
    <ResponsiveContainer width="100%" height={300}>
      <ComposedChart data={datos}>
        <CartesianGrid stroke="rgba(255,255,255,.06)" />
        <XAxis dataKey="anio" tick={{ fill: '#64748b', fontSize: 11 }} />
        <YAxis tick={{ fill: '#64748b', fontSize: 11 }} unit=" €" />
        <Tooltip
          contentStyle={TT}
          formatter={(v, nombre) => (nombre === 'banda' || nombre === 'base' ? [] : [`${fmt.n(Number(v), 0)} €/MWh`, String(nombre)])}
        />
        <Area dataKey="base" stackId="b" stroke="none" fill="transparent" legendType="none" />
        <Area dataKey="banda" stackId="b" stroke="none" fill="#38bdf8" fillOpacity={0.2} name="banda" />
        <Line dataKey="historico" name={t('Histórico (media anual)', 'History (annual mean)')} stroke="#e2e8f0" dot={false} strokeWidth={2} />
        <Line dataKey="p50" name={t('Escenario medio', 'Central scenario')} stroke="#38bdf8" dot={false} strokeWidth={2} />
        <Line dataKey="p10" name={t('Escenario bajo', 'Low scenario')} stroke="#38bdf8" strokeDasharray="4 4" dot={false} />
        <Line dataKey="p90" name={t('Escenario alto', 'High scenario')} stroke="#38bdf8" strokeDasharray="4 4" dot={false} />
      </ComposedChart>
    </ResponsiveContainer>
  )
}

function AlquilerMunicipio() {
  const { t } = useIdioma()
  const [q, setQ] = useState('')
  const [res, setRes] = useState<Awaited<ReturnType<typeof api.buscar>>['resultados']>([])
  const [sel, setSel] = useState<{ nombre: string; prov: string } | null>(null)
  const [alq, setAlq] = useState<Alquiler | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (q.length < 2) return setRes([])
    const t = setTimeout(() => api.buscar(q).then((r) => setRes(r.resultados)), 180)
    return () => clearTimeout(t)
  }, [q])

  const elegir = (cod: string, nombre: string, prov: string) => {
    setQ('')
    setRes([])
    setError(null)
    setSel({ nombre, prov })
    obtener<Alquiler>(`/api/modelos/C1/${cod}`).then(setAlq).catch((e: Error) => {
      setAlq(null)
      setError(e.message)
    })
  }

  return (
    <div>
      <div className="buscador">
        <input placeholder={t('Buscar municipio…', 'Search municipality…')} value={q} onChange={(e) => setQ(e.target.value)} />
        {res.length > 0 && (
          <ul>
            {res.map((r) => (
              <li key={r.mun_code} onClick={() => elegir(r.mun_code, r.mun_name, r.prov_name)}>
                <b>{r.mun_name}</b> <span>{r.prov_name}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      {sel && alq && (
        <p style={{ marginTop: 14 }}>
          <b>{sel.nombre}</b> ({sel.prov}): <b>{fmt.n(alq.alquiler_eur_m2, 2)} €/m²</b>
          {' · '}
          {alq.es_real
            ? t('dato real', 'actual data')
            : `${t('estimado por el modelo (error típico', 'estimated by the model (typical error')} ±${fmt.n((alq.error_log_sd ?? 0) * 100, 0)} %)`}
        </p>
      )}
      {error && <p className="ayuda" style={{ marginTop: 14 }}>{error}</p>}
    </div>
  )
}

interface PuResumen {
  importancia_shap: { variable: string; etiqueta: string; media_abs: number; sentido: number }[]
  control_tamano: {
    poblacion_minima: number
    municipios: number
    positivos: number
    roc_auc_modelo: number
    roc_auc_poblacion: number
  }[]
  variables_excluidas: Record<string, string>
}
interface PuMunicipio {
  prob_cpd_pu: number
  puesto: number
  de: number
  n_cpd_existentes: number
  razones: { variable: string; etiqueta: string; shap: number }[]
}

// E1 · Random Forest PU: qué variables pesan (SHAP), control por tamaño y consulta por municipio
function PuModelo() {
  const { t } = useIdioma()
  const tx = useTexto()
  const tr = useTraducciones()
  const [r, setR] = useState<PuResumen | null>(null)
  const [q, setQ] = useState('')
  const [res, setRes] = useState<Awaited<ReturnType<typeof api.buscar>>['resultados']>([])
  const [sel, setSel] = useState<{ nombre: string; prov: string } | null>(null)
  const [mun, setMun] = useState<PuMunicipio | null>(null)

  useEffect(() => {
    obtener<PuResumen>('/api/modelos/E1/resumen').then(setR).catch(() => setR(null))
  }, [])
  useEffect(() => {
    if (q.length < 2) return setRes([])
    const t = setTimeout(() => api.buscar(q).then((x) => setRes(x.resultados)), 180)
    return () => clearTimeout(t)
  }, [q])

  const shap = useMemo(
    () => (r?.importancia_shap ?? []).slice(0, 15).map((d) => ({ ...d, etiqueta: tr.variable(d.variable, d.etiqueta) })),
    [r, tr],
  )
  if (!r) return null

  const elegir = (cod: string, nombre: string, prov: string) => {
    setQ('')
    setRes([])
    setSel({ nombre, prov })
    obtener<PuMunicipio>(`/api/modelos/E1/${cod}`).then(setMun).catch(() => setMun(null))
  }

  return (
    <div className="rejilla-2">
      <section className="tarjeta">
        <h2>{t('Parecido con los sitios con CPD (E1): qué pesa', 'Similarity to data centre sites (E1): what matters')}</h2>
        <p className="ayuda">
          {t(
            'Media del valor SHAP absoluto. Verde: un valor alto acerca a los municipios donde ya hay CPD; rojo: lo aleja.',
            'Mean absolute SHAP value. Green: a high value brings a municipality closer to places with data centres; red: it pushes it away.',
          )}
        </p>
        <ResponsiveContainer width="100%" height={420}>
          <BarChart data={shap} layout="vertical" margin={{ left: 10 }}>
            <CartesianGrid stroke="rgba(255,255,255,.06)" horizontal={false} />
            <XAxis type="number" tick={{ fill: '#64748b', fontSize: 11 }} />
            <YAxis type="category" dataKey="etiqueta" tick={{ fill: '#cbd5e1', fontSize: 10 }} width={200} />
            <Tooltip contentStyle={TT} formatter={(v) => fmt.n(Number(v), 4)} />
            <Bar dataKey="media_abs" radius={[0, 4, 4, 0]}>
              {shap.map((d) => (
                <Cell key={d.variable} fill={d.sentido >= 0 ? COLOR.bien : COLOR.mal} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </section>
      <section className="tarjeta">
        <h2>{t('E1: ¿aporta algo más que el tamaño?', 'E1: does it add anything beyond size?')}</h2>
        <p className="ayuda">
          {t(
            'Casi todos los CPD están en ciudades grandes, así que ordenar por población ya acierta mucho. Entre municipios grandes se ve si el resto de variables ayuda.',
            'Almost all data centres are in large cities, so ranking by population already gets a lot right. Among large municipalities you can see whether the other variables help.',
          )}
        </p>
        <table className="tabla tabla-compacta">
          <thead>
            <tr>
              <th>{t('Población mínima', 'Minimum population')}</th>
              <th>{t('Municipios', 'Municipalities')}</th>
              <th>{t('Con CPD', 'With DC')}</th>
              <th>{t('AUC modelo', 'Model AUC')}</th>
              <th>{t('AUC población', 'Population AUC')}</th>
            </tr>
          </thead>
          <tbody>
            {r.control_tamano.map((f) => (
              <tr key={f.poblacion_minima}>
                <td>{fmt.n(f.poblacion_minima)} {t('hab.', 'inhab.')}</td>
                <td>{fmt.n(f.municipios)}</td>
                <td>{f.positivos}</td>
                <td>{fmt.n(f.roc_auc_modelo, 3)}</td>
                <td>{fmt.n(f.roc_auc_poblacion, 3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <h3 className="sub">{t('Variables excluidas a propósito', 'Variables left out on purpose')}</h3>
        <ul className="ayuda">
          {Object.entries(r.variables_excluidas).map(([col, motivo]) => (
            <li key={col}><code>{col}</code>: {tx(motivo)}</li>
          ))}
        </ul>
        <h3 className="sub">{t('Consultar un municipio', 'Look up a municipality')}</h3>
        <div className="buscador">
          <input placeholder={t('Buscar municipio…', 'Search municipality…')} value={q} onChange={(e) => setQ(e.target.value)} />
          {res.length > 0 && (
            <ul>
              {res.map((x) => (
                <li key={x.mun_code} onClick={() => elegir(x.mun_code, x.mun_name, x.prov_name)}>
                  <b>{x.mun_name}</b> <span>{x.prov_name}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
        {sel && mun && (
          <p style={{ marginTop: 14 }}>
            <b>{sel.nombre}</b> ({sel.prov}): {t('parecido', 'similarity')} <b>{fmt.n(mun.prob_cpd_pu * 100, 1)} / 100</b>,{' '}
            {t('puesto', 'rank')} {fmt.n(mun.puesto)} {t('de', 'of')} {fmt.n(mun.de)} · {t('CPD que ya hay', 'existing data centres')}:{' '}
            {mun.n_cpd_existentes}
            <br />
            {t('Lo que más sube la nota', 'What raises the score most')}:{' '}
            {mun.razones.filter((x) => x.shap > 0).map((x) => tr.variable(x.variable, x.etiqueta)).join(', ') || '—'}
          </p>
        )}
      </section>
    </div>
  )
}

export default function EntregasModelos() {
  const { t } = useIdioma()
  const [modelos, setModelos] = useState<Resumen[] | null>(null)
  const [esc, setEsc] = useState<Escenarios | null>(null)

  useEffect(() => {
    obtener<{ modelos: Resumen[] }>('/api/modelos/entregas').then((r) => setModelos(r.modelos)).catch(() => setModelos([]))
    obtener<Escenarios>('/api/modelos/A3/escenarios').then(setEsc).catch(() => setEsc(null))
  }, [])

  if (modelos === null || modelos.length === 0) return null
  const ids = new Set(modelos.map((m) => m.id))

  return (
    <>
      <h2 className="titulo-seccion">{t('Modelos del grupo', 'Group models')}</h2>
      <p className="ayuda">
        {t(
          'Entregados y validados en data/gold/modelos. El motor de la web aún usa sus modelos base: estos se integran en una sola pasada al final.',
          'Delivered and validated in data/gold/modelos. The web engine still uses its base models: these will be integrated in one pass at the end.',
        )}
      </p>
      <div className="modelos">
        {modelos.map((m) => (
          <Tarjeta key={m.id} m={m} />
        ))}
      </div>
      {esc && ids.has('A3') && (
        <section className="tarjeta">
          <h2>{t('Precio de la luz: escenarios hasta 2045 (A3)', 'Electricity price: scenarios to 2045 (A3)')}</h2>
          <p className="ayuda">
            {t(
              'Banda entre el escenario bajo (percentil 10) y el alto (percentil 90). Revierte a la media 2015–2025, inflada por la crisis de 2022; a este plazo es un supuesto, no una predicción.',
              'Band between the low (10th percentile) and high (90th percentile) scenarios. It reverts to the 2015–2025 mean, inflated by the 2022 crisis; at this horizon it is an assumption, not a forecast.',
            )}
          </p>
          <GraficaEscenarios d={esc} />
        </section>
      )}
      {ids.has('C1') && (
        <section className="tarjeta">
          <h2>{t('Alquiler por municipio (C1)', 'Rent per municipality (C1)')}</h2>
          <p className="ayuda">
            {t(
              'Dato real del Mitma si existe; si no, estimación del modelo a partir de renta, población, clima y alquiler de la provincia.',
              'Actual Mitma data where it exists; otherwise the model estimate from income, population, climate and provincial rent.',
            )}
          </p>
          <AlquilerMunicipio />
        </section>
      )}
      {ids.has('E1') && <PuModelo />}
    </>
  )
}
