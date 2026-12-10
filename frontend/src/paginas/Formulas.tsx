// Fórmulas del modelo, con gráficos interactivos calculados con las mismas ecuaciones.
import { useEffect, useMemo, useState } from 'react'
import katex from 'katex'
import 'katex/dist/katex.min.css'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, DIMENSIONES, fmt } from '../api'
import type { Ficha } from '../api'
import { useEstado } from '../estado'
import { useIdioma, useTraducciones } from '../idioma'
import type { Dimension } from '../api'
import { COLOR_DIMENSION } from '../componentes/color'
import { Deslizador } from '../componentes/Controles'

const TT = { background: '#0f172a', border: '1px solid #1e293b', borderRadius: 8 }
const EXTRA_TIER: Record<number, number> = { 1: 0, 2: 0.01, 3: 0.03, 4: 0.06 }
const COLOR_REFRI: Record<string, string> = { aire: '#f87171', evaporativa: '#60a5fa', adiabatica: '#fbbf24', inmersion: '#2dd4bf' }

function Tex({ f, bloque = true }: { f: string; bloque?: boolean }) {
  const html = useMemo(() => katex.renderToString(f, { displayMode: bloque, throwOnError: false }), [f, bloque])
  return <span className={bloque ? 'tex-bloque' : ''} dangerouslySetInnerHTML={{ __html: html }} />
}

function Bloque({ n, titulo, children }: { n: number; titulo: string; children: React.ReactNode }) {
  return (
    <section className="formula" id={`f${n}`}>
      <div className="formula-num">{String(n).padStart(2, '0')}</div>
      <div className="formula-cuerpo">
        <h2>{titulo}</h2>
        {children}
      </div>
    </section>
  )
}

export default function Formulas() {
  const { tipos } = useEstado()
  const [dias35, setDias35] = useState(10)
  const [tier, setTier] = useState(3)
  const [ejemplo, setEjemplo] = useState<Ficha | null>(null)
  const [tasa, setTasa] = useState(8)
  const { t } = useIdioma()
  const tr = useTraducciones()

  useEffect(() => {
    api.ficha({ tipo: 'hyperscale', cambios: {}, escenario: { factor_precio_luz: 1, incremento_temp_c: 0, usar_modelos: false }, mun_code: '15031' }).then(setEjemplo)
  }, [])

  const datosPue = useMemo(() => {
    if (!tipos) return []
    return Array.from({ length: 38 }, (_, i) => {
      const dias = i * 10
      const fila: Record<string, number> = { dias }
      for (const r of tipos.refrigeraciones) {
        const f = Math.min(1, dias / 365)
        fila[r.clave] = r.pue_min + (r.pue_max - r.pue_min) * (1 - f) + 0.002 * dias35 + EXTRA_TIER[tier]
      }
      return fila
    })
  }, [tipos, dias35, tier])

  const datosPesos = useMemo(
    () => tipos?.tipos.map((p) => ({ nombre: tr.tipoNombre(p), ...Object.fromEntries(DIMENSIONES.map((d) => [d, Math.round(p.pesos[d] * 100)])) })) ?? [],
    [tipos, tr],
  )

  const van = useMemo(() => {
    if (!ejemplo) return null
    const { capex_eur: capex, flujo_anual_eur: flujo } = ejemplo.costes
    const n = ejemplo.perfil.vida_util_anios
    const v = (r: number) => (r === 0 ? -capex + flujo * n : -capex + (flujo * (1 - Math.pow(1 + r, -n))) / r)
    const curva = Array.from({ length: 41 }, (_, i) => ({ r: i * 0.5, van: v(i * 0.005) / 1e6 }))
    return { curva, actual: v(tasa / 100) / 1e6, tir: ejemplo.costes.tir, capex, flujo, n }
  }, [ejemplo, tasa])

  return (
    <div className="pagina pagina-lectura">
      <header className="cab-lectura">
        <span className="antetitulo">{t('Modelo de viabilidad', 'Viability model')}</span>
        <h1>{t('Las fórmulas, una a una', 'The formulas, one by one')}</h1>
        <p>
          {t(
          'Todo el cálculo es transparente: la puntuación es un modelo multicriterio con pesos por tipo de CPD y la economía sale de un modelo de costes con supuestos públicos. Mueve los controles para ver cómo responde cada ecuación.',
          'The whole calculation is transparent: the score is a multi-criteria model with weights per data centre type, and the economics come from a cost model with public assumptions. Move the controls to see how each equation responds.',
        )}
        </p>
        <nav className="indice">
          {[
            t('Normalización', 'Normalisation'),
            t('Puntuación', 'Score'),
            t('Red eléctrica', 'Power grid'),
            'PUE',
            t('Energía, agua y CO₂', 'Energy, water and CO₂'),
            t('CAPEX y OPEX', 'CAPEX and OPEX'),
            t('VAN, TIR y retorno', 'NPV, IRR and payback'),
            t('Recomendación', 'Recommendation'),
          ].map((x, i) => (
            <a key={x} href={`#f${i + 1}`}>{x}</a>
          ))}
        </nav>
      </header>

      <Bloque n={1} titulo={t('Normalización por percentiles', 'Percentile normalisation')}>
        <p>
{t(
          'Cada variable (distancia a una subestación, días frescos, estrés hídrico…) tiene unidades distintas. Se pasa a un percentil de 0 a 100 sobre los 8.131 municipios, orientado para que más sea siempre mejor:',
          'Each variable (distance to a substation, cool days, water stress…) has different units. It is turned into a 0–100 percentile across the 8,131 municipalities, oriented so that more is always better:',
        )}
        </p>
        <Tex f={String.raw`p_{i,v} = 100 \cdot \frac{\operatorname{rango}(x_{i,v})}{N} \quad\text{${t('y si menos es mejor:', 'and if less is better:')}}\quad p_{i,v} \leftarrow 100 - p_{i,v}`} />
        <p>
{t(
          'Los valores que faltan se dejan en 50 (neutro): un municipio no gana ni pierde puntos por un dato que no tenemos. Los percentiles se calculan sobre toda España, así la nota no cambia al filtrar por provincia.',
          'Missing values are set to 50 (neutral): a municipality neither gains nor loses points for data we do not have. Percentiles are computed over all of Spain, so the score does not change when filtering by province.',
        )}
        </p>
      </Bloque>

      <Bloque n={2} titulo={t('Puntuación por dimensiones', 'Score by dimension')}>
        <p>
          {t(
          'Las variables se agrupan en 8 dimensiones y la nota final es una media ponderada con pesos que dependen del tipo de CPD:',
          'Variables are grouped into 8 dimensions and the final score is a weighted mean with weights that depend on the data centre type:',
        )}
        </p>
        <Tex f={String.raw`D_{i,d} = \frac{1}{|V_d|}\sum_{v \in V_d} p_{i,v} \qquad S_i = \sum_{d=1}^{8} w_{d}^{(\text{tipo})}\, D_{i,d}, \qquad \sum_d w_d = 1`} />
        <p>
          {t(
          'Un edge prima la conectividad y el talento; un campus de IA casi solo mira la energía y el clima:',
          'An edge site favours connectivity and talent; an AI campus looks almost only at energy and climate:',
        )}
        </p>
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={datosPesos} layout="vertical" margin={{ left: 30 }}>
            <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fill: '#64748b', fontSize: 11 }} />
            <YAxis type="category" dataKey="nombre" tick={{ fill: '#cbd5e1', fontSize: 12 }} width={120} />
            <Tooltip contentStyle={TT} formatter={(v, n) => [`${v} %`, tr.dimension(n as Dimension)]} />
            <Legend formatter={(v) => tr.dimension(v as Dimension)} wrapperStyle={{ fontSize: 12 }} />
            {DIMENSIONES.map((d) => (
              <Bar key={d} dataKey={d} stackId="a" fill={COLOR_DIMENSION[d]} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </Bloque>

      <Bloque n={3} titulo={t('Capacidad de la red eléctrica', 'Power grid capacity')}>
        <p>
{t(
          'Lo que más limita un CPD grande es conseguir potencia. La energía combina la cercanía a la red (percentiles) y si el nudo con más capacidad libre a 50 km puede dar la potencia que pide el CPD:',
          'The main constraint for a large data centre is getting power. The energy dimension combines proximity to the grid (percentiles) and whether the node with most free capacity within 50 km can supply what the data centre needs:',
        )}
        </p>
        <Tex f={String.raw`P_{\text{red}} = P_{TI}\cdot \text{PUE} \qquad c_i = \min\!\left(1,\ \frac{C^{\text{libre}}_{i,50\,km}}{P_{\text{red}}}\right) \qquad D_{i,\text{energía}} = 0{,}5\,\bar p_{i} + 50\, c_i`} />
        <p>
          {t('La capacidad libre viene de los mapas de capacidad de acceso de REE (937 nudos). Si', 'Free capacity comes from REE access-capacity maps (937 nodes). If')}{' '}
          <Tex bloque={false} f={String.raw`c_i < 1`} />,{' '}
          {t('el filtro «capacidad de red» lo marca como no apto: haría falta una línea nueva.', 'the “grid capacity” filter marks it as unsuitable: a new line would be needed.')}
        </p>
      </Bloque>

      <Bloque n={4} titulo={t('PUE según el clima y la refrigeración', 'PUE by climate and cooling')}>
        <p>
{t(
          'El PUE (energía total / energía TI) baja cuantos más días se puede enfriar con aire exterior (temperatura media < 18 °C) y sube con los días de calor extremo:',
          'PUE (total energy / IT energy) falls with more days of outside-air cooling (mean temperature < 18 °C) and rises with extreme-heat days:',
        )}
        </p>
        <Tex f={String.raw`\text{PUE} = \text{PUE}_{\min} + (\text{PUE}_{\max}-\text{PUE}_{\min})\,(1 - f_{\text{libre}}) + 0{,}002\cdot d_{>35^\circ C} + e_{\text{tier}}, \qquad f_{\text{libre}} = \frac{d_{<18^\circ C}}{365}`} />
        <div className="controles-grafico">
          <Deslizador etiqueta={t('Días por encima de 35 °C', 'Days above 35 °C')} valor={dias35} min={0} max={60} paso={1} formato={(v) => fmt.n(v)} onChange={setDias35} />
          <div className="fila-botones">
            {[1, 2, 3, 4].map((n) => (
              <button key={n} className={tier === n ? 'activo' : ''} onClick={() => setTier(n)}>Tier {n}</button>
            ))}
          </div>
        </div>
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={datosPue}>
            <CartesianGrid stroke="rgba(255,255,255,.06)" />
            <XAxis dataKey="dias" tick={{ fill: '#64748b', fontSize: 11 }} label={{ value: t('días al año con media < 18 °C', 'days per year with mean < 18 °C'), position: 'insideBottom', offset: -2, fill: '#64748b', fontSize: 11 }} />
            <YAxis domain={[1, 'auto']} tick={{ fill: '#64748b', fontSize: 11 }} tickFormatter={(v) => fmt.n(v, 2)} />
            <Tooltip contentStyle={TT} formatter={(v) => fmt.n(Number(v), 3)} labelFormatter={(l) => `${l} ${t('días frescos', 'cool days')}`} />
            <Legend wrapperStyle={{ fontSize: 12 }} formatter={(v) => tr.refrigeracion(String(v))} />
            {tipos?.refrigeraciones.map((r) => (
              <Line key={r.clave} dataKey={r.clave} stroke={COLOR_REFRI[r.clave]} strokeWidth={2.2} dot={false} isAnimationActive={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
        <p className="ayuda">
{t(
          'Escenario climático: cada °C de calentamiento resta ~12 días frescos y suma ~4 días por encima de 35 °C.',
          'Climate scenario: each °C of warming removes ~12 cool days and adds ~4 days above 35 °C.',
        )}
        </p>
      </Bloque>

      <Bloque n={5} titulo={t('Energía, agua y CO₂', 'Energy, water and CO₂')}>
        <Tex f={String.raw`E_{\text{${t('año', 'yr')}}} = P_{TI}\cdot 8760\,h \cdot \text{${t('ocupación', 'occupancy')}}\cdot \text{PUE}\quad[\text{MWh}]`} />
        <Tex f={String.raw`\text{${t('Agua', 'Water')}} = E_{TI}\cdot \text{WUE}\quad[\text{m}^3] \qquad \text{CO}_2 = E_{\text{${t('año', 'yr')}}}\cdot \phi_{\text{${t('red', 'grid')}}}\cdot(1-\%_{\text{${t('renovable', 'renewable')}}})\quad[\text{t}]`} />
        <p>
          {t(
            'WUE (litros por kWh de TI): aire 0,2 · evaporativa 1,8 · adiabática 0,6 · inmersión 0,05. El factor de emisión',
            'WUE (litres per IT kWh): air 0.2 · evaporative 1.8 · adiabatic 0.6 · immersion 0.05. The emission factor',
          )}
          <Tex bloque={false} f={String.raw`\ \phi_{\text{red}}`} />{' '}
          {t('es la media de los últimos 12 meses de la red española (REE).', 'is the average of the last 12 months of the Spanish grid (REE).')}
        </p>
      </Bloque>

      <Bloque n={6} titulo={t('Inversión (CAPEX) y gasto (OPEX)', 'Investment (CAPEX) and running cost (OPEX)')}>
        <Tex f={String.raw`\text{CAPEX} = P_{TI}\cdot k_{\text{MW}} + S_{\text{parcela}}\cdot p_{\text{suelo}}`} />
        <Tex f={String.raw`\text{OPEX} = \big(E_{\text{año}}\cdot p_{\text{luz}} + \text{Agua}\cdot p_{\text{agua}} + n_{\text{empleos}}\cdot 55\,000 + 0{,}025\cdot \text{CAPEX}_{\text{equipos}}\big)\cdot 1{,}05`} />
        <Tex f={String.raw`\text{Ingresos} = P_{TI}\cdot 1000 \cdot p_{\text{kW·mes}}\cdot 12\cdot \text{ocupación} + 0{,}9\cdot E_{\text{año}}\cdot p_{\text{luz}}`} />
        <p>
{t(
          'El precio de la luz es el de Eurostat para empresas según la banda de consumo; el del suelo y el agua, los del municipio (o su provincia). Los colocation repercuten casi toda la energía al cliente (el 0,9).',
          'The electricity price is Eurostat’s non-household price for the consumption band; land and water prices are those of the municipality (or its province). Colocation providers pass almost all energy on to the customer (the 0.9).',
        )}
        </p>
      </Bloque>

      <Bloque n={7} titulo={t('VAN, TIR y periodo de retorno', 'NPV, IRR and payback period')}>
        <Tex f={String.raw`\text{VAN} = -\text{CAPEX} + \sum_{t=1}^{n}\frac{F}{(1+r)^t} = -\text{CAPEX} + F\,\frac{1-(1+r)^{-n}}{r} \qquad \text{VAN}(\text{TIR}) = 0 \qquad \text{Retorno} = \frac{\text{CAPEX}}{F}`} />
        {van && ejemplo && (
          <>
            <p>
              {t('Ejemplo real: hyperscale de 50 MW en', 'Real example: 50 MW hyperscale in')} {ejemplo.municipio.mun_name}. CAPEX{' '}
              {fmt.eur(van.capex)}, {t('caja anual', 'annual cash')} {fmt.eur(van.flujo)}, {van.n} {t('años', 'years')}.{' '}
              {t('La TIR es donde la curva corta el cero.', 'The IRR is where the curve crosses zero.')}
            </p>
            <Deslizador etiqueta={t('Tasa de descuento r', 'Discount rate r')} valor={tasa} min={0} max={20} paso={0.5} formato={(v) => fmt.pct(v, 1)} onChange={setTasa} />
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={van.curva}>
                <CartesianGrid stroke="rgba(255,255,255,.06)" />
                <XAxis dataKey="r" type="number" domain={[0, 20]} tickFormatter={(v) => `${v}%`} tick={{ fill: '#64748b', fontSize: 11 }} />
                <YAxis tickFormatter={(v) => `${fmt.n(v)} M€`} tick={{ fill: '#64748b', fontSize: 11 }} width={70} />
                <Tooltip contentStyle={TT} formatter={(v) => `${fmt.n(Number(v), 1)} M€`} labelFormatter={(l) => `r = ${l} %`} />
                <ReferenceLine y={0} stroke="#94a3b8" />
                <Line dataKey="van" stroke="#2dd4bf" strokeWidth={2.5} dot={false} isAnimationActive={false} />
                <ReferenceDot x={tasa} y={van.actual} r={6} fill="#fbbf24" stroke="#fff" />
                {van.tir != null && <ReferenceDot x={van.tir * 100} y={0} r={6} fill="#f472b6" stroke="#fff" label={{ value: `${t('TIR', 'IRR')} ${fmt.pct(van.tir * 100, 1)}`, fill: '#f472b6', fontSize: 12, position: 'top' }} />}
              </LineChart>
            </ResponsiveContainer>
            <p className="ayuda">
              {t('Con', 'With')} r = {fmt.pct(tasa, 1)}, {t('VAN', 'NPV')} = <b>{fmt.n(van.actual, 1)} M€</b>.{' '}
              {t('La web usa r = 8 % (coste de capital típico del sector).', 'The site uses r = 8 % (typical cost of capital in the sector).')}
            </p>
          </>
        )}
      </Bloque>

      <Bloque n={8} titulo={t('Recomendación con filtros', 'Recommendation with filters')}>
        <p>{t('Con los filtros del usuario (presupuesto, retorno, talento, agua…) el orden es:', 'With the user’s filters (budget, payback, talent, water…) the order is:')}</p>
        <ol className="lista-pasos">
          <li>
            {t('Primero los municipios que cumplen', 'First, municipalities that pass')} <b>{t('todos', 'all')}</b>{' '}
            {t('los filtros, ordenados por nota.', 'filters, sorted by score.')}
          </li>
          <li>
            {t('Si ninguno los cumple, los que cumplen', 'If none do, those passing the')} <b>{t('más filtros', 'most filters')}</b>.
          </li>
          <li>
            {t('A igualdad, los que se quedan', 'On a tie, those that are')} <b>{t('más cerca', 'closest')}</b>{' '}
            {t('de los límites que no cumplen:', 'to the limits they miss:')}
          </li>
        </ol>
        <Tex f={String.raw`\delta_i = \sum_{k\,\notin\,\text{${t('cumple', 'pass')}}} \frac{|x_{i,k} - L_k|}{|L_k|}`} />
      </Bloque>
    </div>
  )
}
