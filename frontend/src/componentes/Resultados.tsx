// Panel derecho del explorador: ranking de municipios y ficha del elegido.
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Area,
  AreaChart,
  CartesianGrid,
  PolarAngleAxis,
  PolarGrid,
  Radar,
  RadarChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, DIMENSIONES, fmt } from '../api'
import type { FilaRanking } from '../api'
import { useEstado } from '../estado'
import { useIdioma, useTraducciones } from '../idioma'
import AporteModelos from './AporteModelos'
import { COLOR_DIMENSION, COLORES_REPARTO, rampa, rgb } from './color'

// Número que se anima hasta su valor (cuenta rápida)
export function Contador({ valor, decimales = 0, formato }: { valor: number; decimales?: number; formato?: (v: number) => string }) {
  const [mostrado, setMostrado] = useState(valor)
  const desde = useRef(valor)
  useEffect(() => {
    const inicio = performance.now()
    const a = desde.current
    let id = 0
    const paso = (ahora: number) => {
      const k = Math.min(1, (ahora - inicio) / 700)
      const e = 1 - Math.pow(1 - k, 3)
      const v = a + (valor - a) * e
      setMostrado(v)
      desde.current = v
      if (k < 1) id = requestAnimationFrame(paso)
    }
    id = requestAnimationFrame(paso)
    return () => cancelAnimationFrame(id)
  }, [valor])
  return <>{formato ? formato(mostrado) : fmt.n(mostrado, decimales)}</>
}

export function Anillo({ nota, tam = 74 }: { nota: number; tam?: number }) {
  const r = tam / 2 - 6
  const c = 2 * Math.PI * r
  const color = rgb(rampa(nota / 100))
  return (
    <svg width={tam} height={tam} className="anillo">
      <circle cx={tam / 2} cy={tam / 2} r={r} stroke="rgba(255,255,255,.08)" strokeWidth={6} fill="none" />
      <circle
        cx={tam / 2}
        cy={tam / 2}
        r={r}
        stroke={color}
        strokeWidth={6}
        fill="none"
        strokeLinecap="round"
        strokeDasharray={c}
        strokeDashoffset={c * (1 - nota / 100)}
        transform={`rotate(-90 ${tam / 2} ${tam / 2})`}
        style={{ transition: 'stroke-dashoffset .8s cubic-bezier(.2,.8,.2,1), stroke .8s' }}
      />
      <text x="50%" y="52%" dominantBaseline="middle" textAnchor="middle" fill="#fff" fontSize={tam * 0.28} fontWeight={700}>
        {fmt.n(nota)}
      </text>
    </svg>
  )
}

const NOMBRE_FILTRO: Record<string, [string, string]> = {
  capacidad_red: ['Capacidad de red', 'Grid capacity'],
  presupuesto: ['Presupuesto', 'Budget'],
  retorno: ['Retorno', 'Payback'],
  gasto_mensual: ['Gasto mensual', 'Monthly cost'],
  trabajadores: ['Talento', 'Talent'],
  alquiler: ['Alquiler', 'Rent'],
  estres_hidrico: ['Estrés hídrico', 'Water stress'],
  fibra: ['Fibra', 'Fibre'],
  latencia: ['Latencia', 'Latency'],
  poblacion: ['Población', 'Population'],
  nota: ['Nota mínima', 'Minimum score'],
}

export function Ranking() {
  const { evaluacion, cargando, error, seleccionado, setSeleccionado } = useEstado()
  const { t } = useIdioma()
  if (error) return <div className="aviso error">{t('No se pudo evaluar', 'Evaluation failed')}: {error}</div>
  if (!evaluacion) return <div className="esqueleto" style={{ height: 400 }} />
  const r = evaluacion.resumen
  return (
    <div className={`ranking ${cargando ? 'recargando' : ''}`}>
      <div className="ranking-resumen">
        {r.modo === 'cumplen' ? (
          <p>
            <b>{fmt.n(r.cumplen_todo)}</b> {t('de', 'of')} {fmt.n(r.evaluados)}{' '}
            {t('municipios cumplen todos los filtros.', 'municipalities pass every filter.')}
          </p>
        ) : (
          <p className="aviso">
            {t('Ningún municipio cumple todos los filtros. Se muestran los ', 'No municipality passes every filter. Showing the ')}
            <b>{t('más cercanos', 'closest ones')}</b>
            {t(
              ': primero los que cumplen más filtros y, a igualdad, los que se quedan más cerca del límite.',
              ': first those passing the most filters and, on a tie, those closest to the limits.',
            )}
          </p>
        )}
      </div>
      <ol>
        {evaluacion.ranking.slice(0, 50).map((f) => (
          <FilaMunicipio key={f.mun_code} f={f} activo={f.mun_code === seleccionado} onClick={() => setSeleccionado(f.mun_code)} />
        ))}
      </ol>
    </div>
  )
}

function FilaMunicipio({ f, activo, onClick }: { f: FilaRanking; activo: boolean; onClick: () => void }) {
  const { t } = useIdioma()
  const tr = useTraducciones()
  const fallados = Object.entries(f.filtros).filter(([, ok]) => !ok)
  return (
    <li className={`fila-municipio ${activo ? 'activo' : ''}`} onClick={onClick} style={{ animationDelay: `${Math.min(f.ranking, 20) * 25}ms` }}>
      <span className="puesto">{f.ranking}</span>
      <div className="fila-cuerpo">
        <div className="fila-titulo">
          <b>{f.mun_name}</b>
          <span className="nota" style={{ background: rgb(rampa(f.puntuacion / 100), 0.18), color: rgb(rampa(Math.max(0.45, f.puntuacion / 100))) }}>
            {fmt.n(f.puntuacion, 1)}
          </span>
        </div>
        <div className="fila-sub">
          {f.prov_name} · {t('retorno', 'payback')} {fmt.anios(f.retorno_anios)} · PUE {fmt.n(f.pue, 2)}
        </div>
        <div className="mini-dims">
          {DIMENSIONES.map((d) => (
            <span key={d} title={`${tr.dimension(d)}: ${fmt.n(f[d])}`}>
              <i style={{ height: `${f[d]}%`, background: COLOR_DIMENSION[d] }} />
            </span>
          ))}
        </div>
        {fallados.length > 0 && (
          <div className="fallados">
            {t('No cumple', 'Fails')}: {fallados.map(([k]) => (NOMBRE_FILTRO[k] ? t(...NOMBRE_FILTRO[k]) : k)).join(', ')}
          </div>
        )}
      </div>
    </li>
  )
}

export function PanelFicha() {
  const { ficha, cargandoFicha, setSeleccionado, evaluacion, seleccionado } = useEstado()
  const { t } = useIdioma()
  const tr = useTraducciones()
  const [vista, setVista] = useState<'resumen' | 'economia' | 'impacto' | 'modelos'>('resumen')
  if (!ficha) return <div className="esqueleto" style={{ height: 500 }} />
  const m = ficha.municipio
  const c = ficha.costes
  const puesto = evaluacion?.mapa.mun_code.indexOf(seleccionado ?? '') ?? -1
  const radar = DIMENSIONES.map((d) => ({ dim: tr.dimension(d), valor: ficha.dimensiones[d] }))
  const saturada = (ficha.impacto.pct_capacidad_red_usada ?? 0) > 100

  return (
    <div className={`ficha ${cargandoFicha ? 'recargando' : ''}`}>
      <button className="volver" onClick={() => setSeleccionado(null)}>← {t('Ranking', 'Ranking')}</button>
      <header className="ficha-cab">
        <Anillo nota={ficha.puntuacion} />
        <div>
          <h2>{m.mun_name}</h2>
          <p>
            {m.prov_name} · {m.ccaa_name}
            <br />
            {fmt.n(Number(m.poblacion))} {t('hab.', 'inhab.')} · {fmt.n(Number(m.elevacion_m))} m
            {puesto >= 0 && <> · {t('puesto', 'rank')} <b>{fmt.n(puesto + 1)}</b></>}
          </p>
        </div>
      </header>

      <div className="pestanas">
        {(['resumen', 'economia', 'impacto', 'modelos'] as const).map((v) => (
          <button key={v} className={vista === v ? 'activo' : ''} onClick={() => setVista(v)}>
            {v === 'resumen'
              ? t('Resumen', 'Summary')
              : v === 'economia'
                ? t('Economía', 'Economics')
                : v === 'impacto'
                  ? t('Impacto', 'Impact')
                  : t('Modelos', 'Models')}
          </button>
        ))}
      </div>

      {vista === 'resumen' && (
        <>
          <div className="radar">
            <ResponsiveContainer width="100%" height={230}>
              <RadarChart data={radar} outerRadius="72%">
                <PolarGrid stroke="rgba(255,255,255,.12)" />
                <PolarAngleAxis dataKey="dim" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <Radar dataKey="valor" stroke="#2dd4bf" fill="#2dd4bf" fillOpacity={0.28} isAnimationActive animationDuration={700} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b' }} formatter={(v) => fmt.n(Number(v), 1)} />
              </RadarChart>
            </ResponsiveContainer>
          </div>
          <h3 className="sub">{t('Puntos fuertes', 'Strengths')}</h3>
          <ul className="rasgos fuertes">
            {ficha.fortalezas.length ? ficha.fortalezas.map((r) => (
              <li key={r.variable}>
                <i style={{ background: COLOR_DIMENSION[r.dimension] }} />
                <span>{tr.rasgo(r, fmt.n)}</span>
                <em>p{r.percentil}</em>
              </li>
            )) : <li className="vacio">{t('Ninguna variable destaca (percentil ≥ 80)', 'No variable stands out (percentile ≥ 80)')}</li>}
          </ul>
          <h3 className="sub">{t('Puntos débiles', 'Weaknesses')}</h3>
          <ul className="rasgos debiles">
            {ficha.debilidades.length ? ficha.debilidades.map((r) => (
              <li key={r.variable}>
                <i style={{ background: COLOR_DIMENSION[r.dimension] }} />
                <span>{tr.rasgo(r, fmt.n)}</span>
                <em>p{r.percentil}</em>
              </li>
            )) : <li className="vacio">{t('Sin puntos débiles claros (percentil ≤ 20)', 'No clear weaknesses (percentile ≤ 20)')}</li>}
          </ul>
        </>
      )}

      {vista === 'economia' && (
        <>
          <div className="kpis">
            <div><span>{t('Inversión (CAPEX)', 'Investment (CAPEX)')}</span><b><Contador valor={c.capex_eur} formato={fmt.eur} /></b></div>
            <div><span>{t('Gasto anual (OPEX)', 'Annual cost (OPEX)')}</span><b><Contador valor={c.opex_anual_eur} formato={fmt.eur} /></b></div>
            <div><span>{t('Ingresos anuales', 'Annual revenue')}</span><b><Contador valor={c.ingresos_anual_eur} formato={fmt.eur} /></b></div>
            <div><span>{t('Retorno', 'Payback')}</span><b>{fmt.anios(c.retorno_anios)}</b></div>
            <div><span>{t('VAN (8 %)', 'NPV (8 %)')}</span><b className={c.van_eur >= 0 ? 'bien' : 'mal'}><Contador valor={c.van_eur} formato={fmt.eur} /></b></div>
            <div><span>{t('TIR', 'IRR')}</span><b>{c.tir == null ? '—' : fmt.pct(c.tir * 100, 1)}</b></div>
            <div>
              <span>
                {t('PUE estimado', 'Estimated PUE')}
                {c.fuente_pue === 'B3' && <span className="chip-modelo">B3</span>}
              </span>
              <b>{fmt.n(c.pue, 3)}</b>
            </div>
            <div>
              <span>
                {t('Precio electricidad', 'Electricity price')}
                {c.fuente_precio === 'A3 × A4' && <span className="chip-modelo">A3 × A4</span>}
              </span>
              <b>{fmt.n(c.precio_kwh * 1000, 1)} €/MWh</b>
            </div>
          </div>
          <h3 className="sub">{t('Caja acumulada', 'Cumulative cash')}</h3>
          <ResponsiveContainer width="100%" height={170}>
            <AreaChart data={c.flujos} margin={{ left: 0, right: 8, top: 6 }}>
              <defs>
                <linearGradient id="caja" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#2dd4bf" stopOpacity={0.5} />
                  <stop offset="100%" stopColor="#2dd4bf" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
              <XAxis dataKey="anio" tick={{ fill: '#64748b', fontSize: 10 }} />
              <YAxis tickFormatter={(v) => fmt.eur(v)} tick={{ fill: '#64748b', fontSize: 10 }} width={62} />
              <ReferenceLine y={0} stroke="#f8fafc" strokeDasharray="3 3" />
              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b' }} formatter={(v) => fmt.eur(Number(v))} labelFormatter={(l) => `${t('Año', 'Year')} ${l}`} />
              <Area dataKey="acumulado" stroke="#2dd4bf" fill="url(#caja)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
          <h3 className="sub">{t('Reparto del gasto anual', 'Annual cost breakdown')}</h3>
          <BarraReparto partes={c.opex_desglose} />
          <Link className="boton" to={`/simulador?municipio=${m.mun_code}`}>{t('Abrir en el simulador', 'Open in the simulator')} →</Link>
        </>
      )}

      {vista === 'modelos' && ficha.modelos && <AporteModelos a={ficha.modelos} tipo={tr.tipoNombre(ficha.perfil)} />}

      {vista === 'impacto' && (
        <>
          {saturada && (
            <div className="aviso error">
              {t('La red cercana no tiene potencia suficiente: el CPD pediría el', 'The nearby grid lacks capacity: the data centre would need')}{' '}
              <b>{fmt.pct(ficha.impacto.pct_capacidad_red_usada, 0)}</b>{' '}
              {t(
                'de la capacidad libre a 50 km. Haría falta una nueva línea o subestación.',
                'of the free capacity within 50 km. A new line or substation would be needed.',
              )}
            </div>
          )}
          <div className="kpis">
            <div><span>{t('Potencia pedida a la red', 'Power drawn from the grid')}</span><b>{fmt.n(c.potencia_red_mw, 1)} MW</b></div>
            <div><span>{t('Uso de la capacidad libre', 'Use of free capacity')}</span><b className={saturada ? 'mal' : ''}>{fmt.pct(ficha.impacto.pct_capacidad_red_usada, 1)}</b></div>
            <div><span>{t('Energía al año', 'Energy per year')}</span><b>{fmt.n(c.energia_mwh / 1000, 1)} GWh</b></div>
            <div><span>{t('Equivale a', 'Equivalent to')}</span><b>{fmt.n(ficha.impacto.energia_equivalente_hogares)} {t('hogares', 'homes')}</b></div>
            <div><span>{t('Agua al día', 'Water per day')}</span><b>{fmt.n((ficha.impacto.agua_litros_dia ?? 0) / 1000)} m³</b></div>
            <div><span>{t('Equivale a', 'Equivalent to')}</span><b>{fmt.n(ficha.impacto.agua_equivalente_personas)} {t('personas', 'people')}</b></div>
            <div><span>{t('CO₂ al año', 'CO₂ per year')}</span><b>{fmt.n(c.co2_t)} t</b></div>
            <div><span>{t('Empleos directos', 'Direct jobs')}</span><b>{fmt.n(ficha.impacto.empleos_directos)}</b></div>
          </div>
          <p className="ayuda">
            {t(
              'Los trabajadores que vienen de otros municipios se ven como arcos en el mapa (datos de movilidad del Mitma).',
              'Workers commuting from other municipalities are drawn as arcs on the map (Mitma mobility data).',
            )}
          </p>
        </>
      )}
    </div>
  )
}

export function BarraReparto({ partes }: { partes: Record<string, number> }) {
  const tr = useTraducciones()
  const total = Object.values(partes).reduce((a, b) => a + b, 0) || 1
  const colores = COLORES_REPARTO
  return (
    <div className="reparto">
      <div className="reparto-barra">
        {Object.entries(partes).map(([k, v], i) => (
          <span key={k} style={{ flex: v, background: colores[i % colores.length] }} title={`${tr.partida(k)}: ${fmt.eur(v)}`} />
        ))}
      </div>
      <div className="reparto-leyenda">
        {Object.entries(partes).map(([k, v], i) => (
          <span key={k}>
            <i style={{ background: colores[i % colores.length] }} />
            {tr.partida(k)} <b>{fmt.pct((v / total) * 100)}</b>
          </span>
        ))}
      </div>
    </div>
  )
}

export function Buscador() {
  const { setSeleccionado } = useEstado()
  const { t } = useIdioma()
  const [q, setQ] = useState('')
  const [res, setRes] = useState<Awaited<ReturnType<typeof api.buscar>>['resultados']>([])
  useEffect(() => {
    if (q.length < 2) return setRes([])
    const t = setTimeout(() => api.buscar(q).then((r) => setRes(r.resultados)), 180)
    return () => clearTimeout(t)
  }, [q])
  return (
    <div className="buscador">
      <input placeholder={t('Buscar municipio…', 'Search municipality…')} value={q} onChange={(e) => setQ(e.target.value)} />
      {res.length > 0 && (
        <ul>
          {res.map((r) => (
            <li
              key={r.mun_code}
              onClick={() => {
                setSeleccionado(r.mun_code)
                setQ('')
              }}
            >
              <b>{r.mun_name}</b> <span>{r.prov_name}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
