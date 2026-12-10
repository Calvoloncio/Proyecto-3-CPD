// Modelos entregados por el grupo (data/gold/modelos): métricas reales, escenarios de A3 y alquiler de C1.
// Componente independiente: se enchufa en la página «Modelos y datos» con una sola línea.
import { useEffect, useMemo, useState } from 'react'
import { Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, fmt } from '../api'

const TT = { background: '#0f172a', border: '1px solid #1e293b', borderRadius: 8 }

interface Metricas {
  mae?: number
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
  modelo: { nombre: string; test: Metricas }
  modelo_escenarios?: { nombre: string; test: Metricas }
  notas?: string[]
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
  const u = UNIDAD[m.id] ?? ''
  const base = maeBase(m.linea_base.test)
  const mae = m.modelo.test.mae
  const mejora = base && mae != null ? (1 - mae / base) * 100 : undefined
  // Clasificación (E1): ROC-AUC en vez de MAE
  const auc = m.modelo.test.roc_auc
  if (auc != null) {
    const b = m.linea_base.test as Metricas
    return (
      <article className="modelo entrenado">
        <header>
          <h3>{m.id} · {m.nombre}</h3>
          <span className="estado entrenado">Entregado</span>
        </header>
        <dl>
          <dt>Modelo</dt><dd>{m.modelo.nombre}</dd>
          <dt>Validación</dt><dd>{m.tipo_validacion}</dd>
          <dt>Resultado</dt>
          <dd className="metrica-modelo">
            ROC-AUC test {fmt.n(auc, 3)}
            {b.roc_auc != null && ` (${m.linea_base.nombre}: ${fmt.n(b.roc_auc, 3)})`}
            {m.modelo.test.pct_cpd_en_top_10 != null &&
              ` · ${fmt.pct(m.modelo.test.pct_cpd_en_top_10, 0)} de los CPD en el top 10 %`}
          </dd>
        </dl>
      </article>
    )
  }
  return (
    <article className="modelo entrenado">
      <header>
        <h3>{m.id} · {m.nombre}</h3>
        <span className="estado entrenado">Entregado</span>
      </header>
      <dl>
        <dt>Modelo</dt><dd>{m.modelo.nombre}</dd>
        <dt>Validación</dt><dd>{m.tipo_validacion}</dd>
        <dt>Resultado</dt>
        <dd className="metrica-modelo">
          {mae == null && m.modelo.test.mape_pct != null ? (
            // Modelos que se miden en % (A1): MAPE en lugar de MAE
            <>
              MAPE test {fmt.n(m.modelo.test.mape_pct, 2)} %
              {(m.linea_base.test as Metricas).mape_pct != null &&
                ` (línea base ${fmt.n((m.linea_base.test as Metricas).mape_pct, 2)} %)`}
            </>
          ) : (
            <>
              MAE test {fmt.n(mae, 2)} {u}
              {base != null && ` (línea base ${fmt.n(base, 2)})`}
              {mejora != null && ` · ${fmt.n(mejora, 0)} % menos error`}
            </>
          )}
        </dd>
        {m.modelo_escenarios && (
          <>
            <dt>Escenarios</dt>
            <dd>{m.modelo_escenarios.nombre} · MAE test {fmt.n(m.modelo_escenarios.test.mae, 2)} {u}</dd>
          </>
        )}
      </dl>
    </article>
  )
}

function GraficaEscenarios({ d }: { d: Escenarios }) {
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
        <Line dataKey="historico" name="Histórico (media anual)" stroke="#e2e8f0" dot={false} strokeWidth={2} />
        <Line dataKey="p50" name="Escenario medio" stroke="#38bdf8" dot={false} strokeWidth={2} />
        <Line dataKey="p10" name="Escenario bajo" stroke="#38bdf8" strokeDasharray="4 4" dot={false} />
        <Line dataKey="p90" name="Escenario alto" stroke="#38bdf8" strokeDasharray="4 4" dot={false} />
      </ComposedChart>
    </ResponsiveContainer>
  )
}

function AlquilerMunicipio() {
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
        <input placeholder="Buscar municipio…" value={q} onChange={(e) => setQ(e.target.value)} />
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
            ? 'dato real'
            : `estimado por el modelo (error típico ±${fmt.n((alq.error_log_sd ?? 0) * 100, 0)} %)`}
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

  const shap = useMemo(() => (r?.importancia_shap ?? []).slice(0, 15), [r])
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
        <h2>Parecido con los sitios con CPD (E1): qué pesa</h2>
        <p className="ayuda">
          Media del valor SHAP absoluto. Verde: un valor alto acerca a los municipios donde ya hay CPD; rojo: lo aleja.
        </p>
        <ResponsiveContainer width="100%" height={420}>
          <BarChart data={shap} layout="vertical" margin={{ left: 10 }}>
            <CartesianGrid stroke="rgba(255,255,255,.06)" horizontal={false} />
            <XAxis type="number" tick={{ fill: '#64748b', fontSize: 11 }} />
            <YAxis type="category" dataKey="etiqueta" tick={{ fill: '#cbd5e1', fontSize: 10 }} width={200} />
            <Tooltip contentStyle={TT} formatter={(v) => fmt.n(Number(v), 4)} />
            <Bar dataKey="media_abs" radius={[0, 4, 4, 0]}>
              {shap.map((d) => (
                <Cell key={d.variable} fill={d.sentido >= 0 ? '#34d399' : '#f87171'} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </section>
      <section className="tarjeta">
        <h2>E1: ¿aporta algo más que el tamaño?</h2>
        <p className="ayuda">
          Casi todos los CPD están en ciudades grandes, así que ordenar por población ya acierta mucho. Entre
          municipios grandes se ve si el resto de variables ayuda.
        </p>
        <table className="tabla tabla-compacta">
          <thead>
            <tr><th>Población mínima</th><th>Municipios</th><th>Con CPD</th><th>AUC modelo</th><th>AUC población</th></tr>
          </thead>
          <tbody>
            {r.control_tamano.map((f) => (
              <tr key={f.poblacion_minima}>
                <td>{fmt.n(f.poblacion_minima)} hab.</td>
                <td>{fmt.n(f.municipios)}</td>
                <td>{f.positivos}</td>
                <td>{fmt.n(f.roc_auc_modelo, 3)}</td>
                <td>{fmt.n(f.roc_auc_poblacion, 3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <h3 className="sub">Variables excluidas a propósito</h3>
        <ul className="ayuda">
          {Object.entries(r.variables_excluidas).map(([col, motivo]) => (
            <li key={col}><code>{col}</code>: {motivo}</li>
          ))}
        </ul>
        <h3 className="sub">Consultar un municipio</h3>
        <div className="buscador">
          <input placeholder="Buscar municipio…" value={q} onChange={(e) => setQ(e.target.value)} />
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
            <b>{sel.nombre}</b> ({sel.prov}): parecido <b>{fmt.n(mun.prob_cpd_pu * 100, 1)} / 100</b>, puesto{' '}
            {fmt.n(mun.puesto)} de {fmt.n(mun.de)} · CPD que ya hay: {mun.n_cpd_existentes}
            <br />
            Lo que más sube la nota: {mun.razones.filter((x) => x.shap > 0).map((x) => x.etiqueta).join(', ') || '—'}
          </p>
        )}
      </section>
    </div>
  )
}

export default function EntregasModelos() {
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
      <h2 className="titulo-seccion">Modelos entregados por el grupo</h2>
      <div className="modelos">
        {modelos.map((m) => (
          <Tarjeta key={m.id} m={m} />
        ))}
      </div>
      {esc && ids.has('A3') && (
        <section className="tarjeta">
          <h2>Precio de la luz: escenarios hasta 2045 (A3)</h2>
          <p className="ayuda">
            Banda entre el escenario bajo (percentil 10) y el alto (percentil 90). Revierte a la media 2015–2025, inflada por la crisis de 2022; a este plazo es un supuesto, no una predicción.
          </p>
          <GraficaEscenarios d={esc} />
        </section>
      )}
      {ids.has('C1') && (
        <section className="tarjeta">
          <h2>Alquiler por municipio (C1)</h2>
          <p className="ayuda">Dato real del Mitma si existe; si no, estimación del modelo a partir de renta, población, clima y alquiler de la provincia.</p>
          <AlquilerMunicipio />
        </section>
      )}
      {ids.has('E1') && <PuModelo />}
    </>
  )
}
