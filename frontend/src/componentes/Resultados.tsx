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
import { api, DIMENSIONES, fmt, NOMBRE_DIMENSION } from '../api'
import type { FilaRanking } from '../api'
import { useEstado } from '../estado'
import { COLOR_DIMENSION, rampa, rgb } from './color'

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

const NOMBRE_FILTRO: Record<string, string> = {
  capacidad_red: 'Capacidad de red',
  presupuesto: 'Presupuesto',
  retorno: 'Retorno',
  gasto_mensual: 'Gasto mensual',
  trabajadores: 'Talento',
  alquiler: 'Alquiler',
  estres_hidrico: 'Estrés hídrico',
  fibra: 'Fibra',
  poblacion: 'Población',
}

export function Ranking() {
  const { evaluacion, cargando, error, seleccionado, setSeleccionado } = useEstado()
  if (error) return <div className="aviso error">No se pudo evaluar: {error}</div>
  if (!evaluacion) return <div className="esqueleto" style={{ height: 400 }} />
  const r = evaluacion.resumen
  return (
    <div className={`ranking ${cargando ? 'recargando' : ''}`}>
      <div className="ranking-resumen">
        {r.modo === 'cumplen' ? (
          <p>
            <b>{fmt.n(r.cumplen_todo)}</b> de {fmt.n(r.evaluados)} municipios cumplen todos los filtros.
          </p>
        ) : (
          <p className="aviso">
            Ningún municipio cumple todos los filtros. Se muestran los <b>más cercanos</b>: primero los que cumplen
            más filtros y, a igualdad, los que se quedan más cerca del límite.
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
          {f.prov_name} · retorno {fmt.anios(f.retorno_anios)} · PUE {fmt.n(f.pue, 2)}
        </div>
        <div className="mini-dims">
          {DIMENSIONES.map((d) => (
            <span key={d} title={`${NOMBRE_DIMENSION[d]}: ${fmt.n(f[d])}`}>
              <i style={{ height: `${f[d]}%`, background: COLOR_DIMENSION[d] }} />
            </span>
          ))}
        </div>
        {fallados.length > 0 && (
          <div className="fallados">No cumple: {fallados.map(([k]) => NOMBRE_FILTRO[k] ?? k).join(', ')}</div>
        )}
      </div>
    </li>
  )
}

export function PanelFicha() {
  const { ficha, cargandoFicha, setSeleccionado, evaluacion, seleccionado } = useEstado()
  const [vista, setVista] = useState<'resumen' | 'economia' | 'impacto'>('resumen')
  if (!ficha) return <div className="esqueleto" style={{ height: 500 }} />
  const m = ficha.municipio
  const c = ficha.costes
  const puesto = evaluacion?.mapa.mun_code.indexOf(seleccionado ?? '') ?? -1
  const radar = DIMENSIONES.map((d) => ({ dim: NOMBRE_DIMENSION[d], valor: ficha.dimensiones[d] }))
  const saturada = (ficha.impacto.pct_capacidad_red_usada ?? 0) > 100

  return (
    <div className={`ficha ${cargandoFicha ? 'recargando' : ''}`}>
      <button className="volver" onClick={() => setSeleccionado(null)}>← Ranking</button>
      <header className="ficha-cab">
        <Anillo nota={ficha.puntuacion} />
        <div>
          <h2>{m.mun_name}</h2>
          <p>
            {m.prov_name} · {m.ccaa_name}
            <br />
            {fmt.n(Number(m.poblacion))} hab. · {fmt.n(Number(m.elevacion_m))} m
            {puesto >= 0 && <> · puesto <b>{fmt.n(puesto + 1)}</b></>}
          </p>
        </div>
      </header>

      <div className="pestanas">
        {(['resumen', 'economia', 'impacto'] as const).map((v) => (
          <button key={v} className={vista === v ? 'activo' : ''} onClick={() => setVista(v)}>
            {v === 'resumen' ? 'Resumen' : v === 'economia' ? 'Economía' : 'Impacto'}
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
          <h3 className="sub">Puntos fuertes</h3>
          <ul className="rasgos fuertes">
            {ficha.fortalezas.length ? ficha.fortalezas.map((r) => (
              <li key={r.variable}>
                <i style={{ background: COLOR_DIMENSION[r.dimension] }} />
                <span>{r.texto}</span>
                <em>p{r.percentil}</em>
              </li>
            )) : <li className="vacio">Ninguna variable destaca (percentil ≥ 80)</li>}
          </ul>
          <h3 className="sub">Puntos débiles</h3>
          <ul className="rasgos debiles">
            {ficha.debilidades.length ? ficha.debilidades.map((r) => (
              <li key={r.variable}>
                <i style={{ background: COLOR_DIMENSION[r.dimension] }} />
                <span>{r.texto}</span>
                <em>p{r.percentil}</em>
              </li>
            )) : <li className="vacio">Sin puntos débiles claros (percentil ≤ 20)</li>}
          </ul>
        </>
      )}

      {vista === 'economia' && (
        <>
          <div className="kpis">
            <div><span>Inversión (CAPEX)</span><b><Contador valor={c.capex_eur} formato={fmt.eur} /></b></div>
            <div><span>Gasto anual (OPEX)</span><b><Contador valor={c.opex_anual_eur} formato={fmt.eur} /></b></div>
            <div><span>Ingresos anuales</span><b><Contador valor={c.ingresos_anual_eur} formato={fmt.eur} /></b></div>
            <div><span>Retorno</span><b>{fmt.anios(c.retorno_anios)}</b></div>
            <div><span>VAN (8 %)</span><b className={c.van_eur >= 0 ? 'bien' : 'mal'}><Contador valor={c.van_eur} formato={fmt.eur} /></b></div>
            <div><span>TIR</span><b>{c.tir == null ? '—' : fmt.pct(c.tir * 100, 1)}</b></div>
            <div><span>PUE estimado</span><b>{fmt.n(c.pue, 3)}</b></div>
            <div><span>Precio electricidad</span><b>{fmt.n(c.precio_kwh * 1000, 1)} €/MWh</b></div>
          </div>
          <h3 className="sub">Caja acumulada</h3>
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
              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b' }} formatter={(v) => fmt.eur(Number(v))} labelFormatter={(l) => `Año ${l}`} />
              <Area dataKey="acumulado" stroke="#2dd4bf" fill="url(#caja)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
          <h3 className="sub">Reparto del gasto anual</h3>
          <BarraReparto partes={c.opex_desglose} />
          <Link className="boton" to={`/simulador?municipio=${m.mun_code}`}>Abrir en el simulador →</Link>
        </>
      )}

      {vista === 'impacto' && (
        <>
          {saturada && (
            <div className="aviso error">
              La red cercana no tiene potencia suficiente: el CPD pediría el{' '}
              <b>{fmt.pct(ficha.impacto.pct_capacidad_red_usada, 0)}</b> de la capacidad libre a 50 km. Haría falta
              una nueva línea o subestación.
            </div>
          )}
          <div className="kpis">
            <div><span>Potencia pedida a la red</span><b>{fmt.n(c.potencia_red_mw, 1)} MW</b></div>
            <div><span>Uso de la capacidad libre</span><b className={saturada ? 'mal' : ''}>{fmt.pct(ficha.impacto.pct_capacidad_red_usada, 1)}</b></div>
            <div><span>Energía al año</span><b>{fmt.n(c.energia_mwh / 1000, 1)} GWh</b></div>
            <div><span>Equivale a</span><b>{fmt.n(ficha.impacto.energia_equivalente_hogares)} hogares</b></div>
            <div><span>Agua al día</span><b>{fmt.n((ficha.impacto.agua_litros_dia ?? 0) / 1000)} m³</b></div>
            <div><span>Equivale a</span><b>{fmt.n(ficha.impacto.agua_equivalente_personas)} personas</b></div>
            <div><span>CO₂ al año</span><b>{fmt.n(c.co2_t)} t</b></div>
            <div><span>Empleos directos</span><b>{fmt.n(ficha.impacto.empleos_directos)}</b></div>
          </div>
          <p className="ayuda">
            Los trabajadores que vienen de otros municipios se ven como arcos en el mapa (datos de movilidad del Mitma).
          </p>
        </>
      )}
    </div>
  )
}

export function BarraReparto({ partes }: { partes: Record<string, number> }) {
  const total = Object.values(partes).reduce((a, b) => a + b, 0) || 1
  const colores = ['#fbbf24', '#60a5fa', '#a78bfa', '#f472b6', '#34d399']
  return (
    <div className="reparto">
      <div className="reparto-barra">
        {Object.entries(partes).map(([k, v], i) => (
          <span key={k} style={{ flex: v, background: colores[i % colores.length] }} title={`${k}: ${fmt.eur(v)}`} />
        ))}
      </div>
      <div className="reparto-leyenda">
        {Object.entries(partes).map(([k, v], i) => (
          <span key={k}>
            <i style={{ background: colores[i % colores.length] }} />
            {k} <b>{fmt.pct((v / total) * 100)}</b>
          </span>
        ))}
      </div>
    </div>
  )
}

export function Buscador() {
  const { setSeleccionado } = useEstado()
  const [q, setQ] = useState('')
  const [res, setRes] = useState<Awaited<ReturnType<typeof api.buscar>>['resultados']>([])
  useEffect(() => {
    if (q.length < 2) return setRes([])
    const t = setTimeout(() => api.buscar(q).then((r) => setRes(r.resultados)), 180)
    return () => clearTimeout(t)
  }, [q])
  return (
    <div className="buscador">
      <input placeholder="Buscar municipio…" value={q} onChange={(e) => setQ(e.target.value)} />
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
