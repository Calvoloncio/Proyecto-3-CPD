// Series temporales: demanda eléctrica a 10 años y precio mayorista a 3 años.
import { useEffect, useMemo, useState } from 'react'
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, fmt } from '../api'
import type { PrevisionDemanda, PrevisionPrecio, SerieConIntervalo } from '../api'
import { useIdioma, useTraducciones } from '../idioma'

const TT = { background: '#0f172a', border: '1px solid #1e293b', borderRadius: 8 }

// Une histórico y previsión en una sola tabla para el gráfico
function unir(h: { fecha: string[]; valor: number[] }, p: SerieConIntervalo, escala: number) {
  const filas: Record<string, string | number | [number, number] | null>[] = h.fecha.map((f, i) => ({
    fecha: f,
    real: h.valor[i] / escala,
  }))
  // La previsión empieza en el último punto real para que la línea no tenga hueco
  filas[filas.length - 1].prevision = h.valor[h.valor.length - 1] / escala
  p.fecha.forEach((f, i) =>
    filas.push({ fecha: f, prevision: p.valor[i] / escala, intervalo: [p.inferior[i] / escala, p.superior[i] / escala] }),
  )
  return filas
}

function Grafico({ datos, unidad, corte }: { datos: ReturnType<typeof unir>; unidad: string; corte: string }) {
  const { t } = useIdioma()
  const nombres: Record<string, string> = {
    real: t('Real', 'Actual'),
    prevision: t('Previsión', 'Forecast'),
    intervalo: t('Intervalo 95 %', '95 % interval'),
  }
  return (
    <ResponsiveContainer width="100%" height={340}>
      <ComposedChart data={datos}>
        <defs>
          <linearGradient id="ic" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#a78bfa" stopOpacity={0.35} />
            <stop offset="100%" stopColor="#a78bfa" stopOpacity={0.08} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
        <XAxis dataKey="fecha" tick={{ fill: '#64748b', fontSize: 11 }} minTickGap={40} />
        <YAxis tick={{ fill: '#64748b', fontSize: 11 }} tickFormatter={(v) => fmt.n(v)} width={60} />
        <Tooltip
          contentStyle={TT}
          formatter={(v, n) => {
            if (Array.isArray(v)) return [`${fmt.n(v[0], 1)} – ${fmt.n(v[1], 1)} ${unidad}`, nombres.intervalo]
            return [`${fmt.n(Number(v), 1)} ${unidad}`, n === 'real' ? nombres.real : nombres.prevision]
          }}
        />
        <Legend wrapperStyle={{ fontSize: 12 }} formatter={(v) => nombres[v as string] ?? v} />
        <ReferenceLine x={corte} stroke="#64748b" strokeDasharray="4 4" label={{ value: t('hoy', 'today'), fill: '#94a3b8', fontSize: 11, position: 'insideTopRight' }} />
        <Area dataKey="intervalo" stroke="none" fill="url(#ic)" isAnimationActive animationDuration={900} />
        <Line dataKey="real" stroke="#2dd4bf" strokeWidth={1.8} dot={false} isAnimationActive animationDuration={900} />
        <Line dataKey="prevision" stroke="#a78bfa" strokeWidth={2.2} dot={false} strokeDasharray="5 3" isAnimationActive animationDuration={1400} />
      </ComposedChart>
    </ResponsiveContainer>
  )
}

function Metrica({ titulo, modelo, ingenuo, unidad }: { titulo: string; modelo: number; ingenuo: number; unidad: string }) {
  const { t } = useIdioma()
  const gana = modelo < ingenuo
  return (
    <div className="metrica">
      <span>{titulo}</span>
      <div>
        <b className={gana ? 'bien' : 'mal'}>{fmt.n(modelo, 2)} {unidad}</b>
        <em>{t('vs ingenuo', 'vs naive')} {fmt.n(ingenuo, 2)} {unidad}</em>
      </div>
      <small>
        {gana
          ? `${fmt.pct((1 - modelo / ingenuo) * 100)} ${t('menos error que repetir el año anterior', 'less error than repeating the previous year')}`
          : t('No mejora al modelo ingenuo', 'Does not beat the naive model')}
      </small>
    </div>
  )
}

export default function Previsiones() {
  const [comunidades, setComunidades] = useState<string[]>([])
  const [ccaa, setCcaa] = useState('España')
  const [demanda, setDemanda] = useState<PrevisionDemanda | null>(null)
  const [precio, setPrecio] = useState<PrevisionPrecio | null>(null)
  const [cargando, setCargando] = useState(false)
  const { t } = useIdioma()
  const tr = useTraducciones()

  useEffect(() => {
    api.demanda().then((d) => setComunidades(d.comunidades))
    api.previsionPrecio().then(setPrecio)
  }, [])
  useEffect(() => {
    setCargando(true)
    api.previsionDemanda(ccaa).then(setDemanda).finally(() => setCargando(false))
  }, [ccaa])

  const datosDemanda = useMemo(() => (demanda ? unir(demanda.historico, demanda.prevision, 1000) : []), [demanda])
  const datosPrecio = useMemo(() => (precio ? unir(precio.historico, precio.prevision, 1) : []), [precio])

  return (
    <div className="pagina pagina-lectura">
      <header className="cab-lectura">
        <span className="antetitulo">{t('Series temporales', 'Time series')}</span>
        <h1>{t('Previsiones de energía', 'Energy forecasts')}</h1>
        <p>
          {t(
            'Un CPD se amortiza en 8–15 años: hay que saber cómo evolucionará la demanda eléctrica de la zona (compite con el CPD por la red) y el precio de la luz (su mayor gasto). Cada modelo se valida prediciendo años que ya conocemos y comparándolo con un modelo ingenuo.',
            'A data centre pays back over 8–15 years, so we need to know how local electricity demand (which competes with it for the grid) and the electricity price (its biggest cost) will evolve. Each model is validated by forecasting years we already know and comparing it with a naive model.',
          )}
        </p>
      </header>

      <section className="tarjeta">
        <div className="tarjeta-cab">
          <div>
            <h2>{t('Demanda eléctrica a 10 años', 'Electricity demand, 10 years ahead')}</h2>
            <p className="ayuda">{tr.modelo(demanda?.modelo)} · {t('datos mensuales de REE 2015–2025', 'REE monthly data 2015–2025')}</p>
          </div>
          <select value={ccaa} onChange={(e) => setCcaa(e.target.value)}>
            {comunidades.map((c) => (
              <option key={c} value={c}>{c === 'España' ? t('España', 'Spain') : c}</option>
            ))}
          </select>
        </div>
        {demanda ? (
          <div className={cargando ? 'recargando' : ''}>
            <div className="kpis kpis-grandes">
              <div><span>{t('Demanda', 'Demand')} {demanda.resumen.ultimo_anio}</span><b>{fmt.n(demanda.resumen.demanda_ultimo_anio_gwh / 1000, 1)} TWh</b></div>
              <div><span>{t('Previsión', 'Forecast')} {demanda.resumen.anio_final}</span><b>{fmt.n(demanda.resumen.demanda_final_gwh / 1000, 1)} TWh</b></div>
              <div><span>{t('Crecimiento anual', 'Annual growth')}</span><b>{demanda.resumen.crecimiento_anual_pct >= 0 ? '+' : ''}{fmt.pct(demanda.resumen.crecimiento_anual_pct, 2)}</b></div>
              <Metrica titulo={t(`Error en ${demanda.backtest.meses} meses de prueba (MAPE)`, `Error over ${demanda.backtest.meses} test months (MAPE)`)} modelo={demanda.backtest.mape_modelo} ingenuo={demanda.backtest.mape_ingenuo} unidad="%" />
            </div>
            <Grafico datos={datosDemanda} unidad="GWh" corte={demanda.historico.fecha[demanda.historico.fecha.length - 1]} />
            <p className="ayuda">
              {t(
                'La previsión no incluye la demanda de los nuevos CPD (cientos de MW ya solicitados a REE): es la línea base sobre la que se sumarían.',
                'The forecast excludes demand from new data centres (hundreds of MW already requested from REE): it is the baseline they would add to.',
              )}
            </p>
          </div>
        ) : (
          <div className="esqueleto" style={{ height: 420 }} />
        )}
      </section>

      <section className="tarjeta">
        <h2>{t('Precio mayorista de la electricidad a 3 años', 'Wholesale electricity price, 3 years ahead')}</h2>
        <p className="ayuda">{tr.modelo(precio?.modelo)} · {t('precio medio mensual de OMIE en €/MWh', 'OMIE monthly average price in €/MWh')}</p>
        {precio ? (
          <>
            <div className="kpis kpis-grandes">
              <div><span>{t('Media últimos 12 meses', 'Last 12 months average')}</span><b>{fmt.n(precio.resumen.precio_medio_ultimo_anio, 1)} €/MWh</b></div>
              <div><span>{t('Media próximos 12 meses', 'Next 12 months average')}</span><b>{fmt.n(precio.resumen.precio_medio_proximo_anio, 1)} €/MWh</b></div>
              <Metrica titulo={t('Error medio en 3 años de prueba (MAE)', 'Mean error over 3 test years (MAE)')} modelo={precio.backtest.mae_modelo} ingenuo={precio.backtest.mae_ingenuo} unidad="€/MWh" />
            </div>
            <Grafico datos={datosPrecio} unidad="€/MWh" corte={precio.historico.fecha[precio.historico.fecha.length - 1]} />
            <table className="tabla">
              <thead>
                <tr>
                  <th>{t('Año de prueba', 'Test year')}</th><th>{t('Error del modelo', 'Model error')}</th>
                  <th>{t('Error del ingenuo', 'Naive error')}</th><th></th>
                </tr>
              </thead>
              <tbody>
                {precio.backtest.pliegues.map((p) => (
                  <tr key={p.anio}>
                    <td>{p.anio}</td>
                    <td>{fmt.n(p.mae_modelo, 1)} €/MWh</td>
                    <td>{fmt.n(p.mae_ingenuo, 1)} €/MWh</td>
                    <td className={p.mae_modelo < p.mae_ingenuo ? 'bien' : 'mal'}>{p.mae_modelo < p.mae_ingenuo ? t('gana', 'wins') : t('pierde', 'loses')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="ayuda">
              {t(
                'El modelo es estacionario: supone que el precio vuelve a su media. Acierta tras la crisis del gas de 2022 y falla en 2025, cuando la solar hundió los precios de primavera. El intervalo del 95 % es ancho a propósito: el precio de la luz es muy incierto.',
                'The model is stationary: it assumes the price reverts to its mean. It does well after the 2022 gas crisis and misses 2025, when solar sank spring prices. The 95 % interval is deliberately wide: electricity prices are highly uncertain.',
              )}
            </p>
          </>
        ) : (
          <div className="esqueleto" style={{ height: 420 }} />
        )}
      </section>
    </div>
  )
}
