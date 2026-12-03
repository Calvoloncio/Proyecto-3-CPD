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
import { api, DIMENSIONES, fmt, NOMBRE_DIMENSION } from '../api'
import type { Ficha } from '../api'
import { useEstado } from '../estado'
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

  useEffect(() => {
    api.ficha({ tipo: 'hyperscale', cambios: {}, escenario: { factor_precio_luz: 1, incremento_temp_c: 0 }, mun_code: '15031' }).then(setEjemplo)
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
    () => tipos?.tipos.map((t) => ({ nombre: t.nombre, ...Object.fromEntries(DIMENSIONES.map((d) => [d, Math.round(t.pesos[d] * 100)])) })) ?? [],
    [tipos],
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
        <span className="antetitulo">Modelo de viabilidad</span>
        <h1>Las fórmulas, una a una</h1>
        <p>
          Todo el cálculo es transparente: la puntuación es un modelo multicriterio con pesos por tipo de CPD y la
          economía sale de un modelo de costes con supuestos públicos. Mueve los controles para ver cómo responde
          cada ecuación.
        </p>
        <nav className="indice">
          {['Normalización', 'Puntuación', 'Red eléctrica', 'PUE', 'Energía, agua y CO₂', 'CAPEX y OPEX', 'VAN, TIR y retorno', 'Recomendación'].map((t, i) => (
            <a key={t} href={`#f${i + 1}`}>{t}</a>
          ))}
        </nav>
      </header>

      <Bloque n={1} titulo="Normalización por percentiles">
        <p>
          Cada variable (distancia a una subestación, días frescos, estrés hídrico…) tiene unidades distintas. Se
          pasa a un percentil de 0 a 100 sobre los 8.131 municipios, orientado para que más sea siempre mejor:
        </p>
        <Tex f={String.raw`p_{i,v} = 100 \cdot \frac{\operatorname{rango}(x_{i,v})}{N} \quad\text{y si menos es mejor:}\quad p_{i,v} \leftarrow 100 - p_{i,v}`} />
        <p>
          Los valores que faltan se dejan en 50 (neutro): un municipio no gana ni pierde puntos por un dato que no
          tenemos. Los percentiles se calculan sobre toda España, así la nota no cambia al filtrar por provincia.
        </p>
      </Bloque>

      <Bloque n={2} titulo="Puntuación por dimensiones">
        <p>Las variables se agrupan en 8 dimensiones y la nota final es una media ponderada con pesos que dependen del tipo de CPD:</p>
        <Tex f={String.raw`D_{i,d} = \frac{1}{|V_d|}\sum_{v \in V_d} p_{i,v} \qquad S_i = \sum_{d=1}^{8} w_{d}^{(\text{tipo})}\, D_{i,d}, \qquad \sum_d w_d = 1`} />
        <p>Un edge prima la conectividad y el talento; un campus de IA casi solo mira la energía y el clima:</p>
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={datosPesos} layout="vertical" margin={{ left: 30 }}>
            <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fill: '#64748b', fontSize: 11 }} />
            <YAxis type="category" dataKey="nombre" tick={{ fill: '#cbd5e1', fontSize: 12 }} width={120} />
            <Tooltip contentStyle={TT} formatter={(v, n) => [`${v} %`, NOMBRE_DIMENSION[n as keyof typeof NOMBRE_DIMENSION]]} />
            <Legend formatter={(v) => NOMBRE_DIMENSION[v as keyof typeof NOMBRE_DIMENSION]} wrapperStyle={{ fontSize: 12 }} />
            {DIMENSIONES.map((d) => (
              <Bar key={d} dataKey={d} stackId="a" fill={COLOR_DIMENSION[d]} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </Bloque>

      <Bloque n={3} titulo="Capacidad de la red eléctrica">
        <p>
          Lo que más limita un CPD grande es conseguir potencia. La energía combina la cercanía a la red (percentiles)
          y si el nudo con más capacidad libre a 50 km puede dar la potencia que pide el CPD:
        </p>
        <Tex f={String.raw`P_{\text{red}} = P_{TI}\cdot \text{PUE} \qquad c_i = \min\!\left(1,\ \frac{C^{\text{libre}}_{i,50\,km}}{P_{\text{red}}}\right) \qquad D_{i,\text{energía}} = 0{,}5\,\bar p_{i} + 50\, c_i`} />
        <p>
          La capacidad libre viene de los mapas de capacidad de acceso de REE (937 nudos). Si <Tex bloque={false} f={String.raw`c_i < 1`} />, el
          filtro «capacidad de red» lo marca como no apto: haría falta una línea nueva.
        </p>
      </Bloque>

      <Bloque n={4} titulo="PUE según el clima y la refrigeración">
        <p>
          El PUE (energía total / energía TI) baja cuantos más días se puede enfriar con aire exterior (temperatura
          media &lt; 18 °C) y sube con los días de calor extremo:
        </p>
        <Tex f={String.raw`\text{PUE} = \text{PUE}_{\min} + (\text{PUE}_{\max}-\text{PUE}_{\min})\,(1 - f_{\text{libre}}) + 0{,}002\cdot d_{>35^\circ C} + e_{\text{tier}}, \qquad f_{\text{libre}} = \frac{d_{<18^\circ C}}{365}`} />
        <div className="controles-grafico">
          <Deslizador etiqueta="Días por encima de 35 °C" valor={dias35} min={0} max={60} paso={1} formato={(v) => fmt.n(v)} onChange={setDias35} />
          <div className="fila-botones">
            {[1, 2, 3, 4].map((n) => (
              <button key={n} className={tier === n ? 'activo' : ''} onClick={() => setTier(n)}>Tier {n}</button>
            ))}
          </div>
        </div>
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={datosPue}>
            <CartesianGrid stroke="rgba(255,255,255,.06)" />
            <XAxis dataKey="dias" tick={{ fill: '#64748b', fontSize: 11 }} label={{ value: 'días al año con media < 18 °C', position: 'insideBottom', offset: -2, fill: '#64748b', fontSize: 11 }} />
            <YAxis domain={[1, 'auto']} tick={{ fill: '#64748b', fontSize: 11 }} tickFormatter={(v) => fmt.n(v, 2)} />
            <Tooltip contentStyle={TT} formatter={(v) => fmt.n(Number(v), 3)} labelFormatter={(l) => `${l} días frescos`} />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            {tipos?.refrigeraciones.map((r) => (
              <Line key={r.clave} dataKey={r.clave} stroke={COLOR_REFRI[r.clave]} strokeWidth={2.2} dot={false} isAnimationActive={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
        <p className="ayuda">
          Escenario climático: cada °C de calentamiento resta ~12 días frescos y suma ~4 días por encima de 35 °C.
        </p>
      </Bloque>

      <Bloque n={5} titulo="Energía, agua y CO₂">
        <Tex f={String.raw`E_{\text{año}} = P_{TI}\cdot 8760\,h \cdot \text{ocupación}\cdot \text{PUE}\quad[\text{MWh}]`} />
        <Tex f={String.raw`\text{Agua} = E_{TI}\cdot \text{WUE}\quad[\text{m}^3] \qquad \text{CO}_2 = E_{\text{año}}\cdot \phi_{\text{red}}\cdot(1-\%_{\text{renovable}})\quad[\text{t}]`} />
        <p>
          WUE (litros por kWh de TI): aire 0,2 · evaporativa 1,8 · adiabática 0,6 · inmersión 0,05. El factor de emisión
          <Tex bloque={false} f={String.raw`\ \phi_{\text{red}}`} /> es la media de los últimos 12 meses de la red española (REE).
        </p>
      </Bloque>

      <Bloque n={6} titulo="Inversión (CAPEX) y gasto (OPEX)">
        <Tex f={String.raw`\text{CAPEX} = P_{TI}\cdot k_{\text{MW}} + S_{\text{parcela}}\cdot p_{\text{suelo}}`} />
        <Tex f={String.raw`\text{OPEX} = \big(E_{\text{año}}\cdot p_{\text{luz}} + \text{Agua}\cdot p_{\text{agua}} + n_{\text{empleos}}\cdot 55\,000 + 0{,}025\cdot \text{CAPEX}_{\text{equipos}}\big)\cdot 1{,}05`} />
        <Tex f={String.raw`\text{Ingresos} = P_{TI}\cdot 1000 \cdot p_{\text{kW·mes}}\cdot 12\cdot \text{ocupación} + 0{,}9\cdot E_{\text{año}}\cdot p_{\text{luz}}`} />
        <p>
          El precio de la luz es el de Eurostat para empresas según la banda de consumo; el del suelo y el agua, los
          del municipio (o su provincia). Los colocation repercuten casi toda la energía al cliente (el 0,9).
        </p>
      </Bloque>

      <Bloque n={7} titulo="VAN, TIR y periodo de retorno">
        <Tex f={String.raw`\text{VAN} = -\text{CAPEX} + \sum_{t=1}^{n}\frac{F}{(1+r)^t} = -\text{CAPEX} + F\,\frac{1-(1+r)^{-n}}{r} \qquad \text{VAN}(\text{TIR}) = 0 \qquad \text{Retorno} = \frac{\text{CAPEX}}{F}`} />
        {van && ejemplo && (
          <>
            <p>
              Ejemplo real: hyperscale de 50 MW en {ejemplo.municipio.mun_name}. CAPEX {fmt.eur(van.capex)}, caja anual{' '}
              {fmt.eur(van.flujo)}, {van.n} años. La TIR es donde la curva corta el cero.
            </p>
            <Deslizador etiqueta="Tasa de descuento r" valor={tasa} min={0} max={20} paso={0.5} formato={(v) => fmt.pct(v, 1)} onChange={setTasa} />
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={van.curva}>
                <CartesianGrid stroke="rgba(255,255,255,.06)" />
                <XAxis dataKey="r" type="number" domain={[0, 20]} tickFormatter={(v) => `${v}%`} tick={{ fill: '#64748b', fontSize: 11 }} />
                <YAxis tickFormatter={(v) => `${fmt.n(v)} M€`} tick={{ fill: '#64748b', fontSize: 11 }} width={70} />
                <Tooltip contentStyle={TT} formatter={(v) => `${fmt.n(Number(v), 1)} M€`} labelFormatter={(l) => `r = ${l} %`} />
                <ReferenceLine y={0} stroke="#94a3b8" />
                <Line dataKey="van" stroke="#2dd4bf" strokeWidth={2.5} dot={false} isAnimationActive={false} />
                <ReferenceDot x={tasa} y={van.actual} r={6} fill="#fbbf24" stroke="#fff" />
                {van.tir != null && <ReferenceDot x={van.tir * 100} y={0} r={6} fill="#f472b6" stroke="#fff" label={{ value: `TIR ${fmt.pct(van.tir * 100, 1)}`, fill: '#f472b6', fontSize: 12, position: 'top' }} />}
              </LineChart>
            </ResponsiveContainer>
            <p className="ayuda">
              Con r = {fmt.pct(tasa, 1)}, VAN = <b>{fmt.n(van.actual, 1)} M€</b>. La web usa r = 8 % (coste de capital típico del sector).
            </p>
          </>
        )}
      </Bloque>

      <Bloque n={8} titulo="Recomendación con filtros">
        <p>Con los filtros del usuario (presupuesto, retorno, talento, agua…) el orden es:</p>
        <ol className="lista-pasos">
          <li>Primero los municipios que cumplen <b>todos</b> los filtros, ordenados por nota.</li>
          <li>Si ninguno los cumple, los que cumplen <b>más filtros</b>.</li>
          <li>A igualdad, los que se quedan <b>más cerca</b> de los límites que no cumplen:</li>
        </ol>
        <Tex f={String.raw`\delta_i = \sum_{k\,\notin\,\text{cumple}} \frac{|x_{i,k} - L_k|}{|L_k|}`} />
      </Bloque>
    </div>
  )
}
