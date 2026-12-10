// Simulador económico de un CPD en un municipio: KPIs, caja, sensibilidad y tipos.
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, fmt } from '../api'
import type { Ficha } from '../api'
import { useEstado } from '../estado'
import { useIdioma, useTraducciones } from '../idioma'
import { PanelEscenario, ParametrosCPD, Seccion, SelectorTipo } from '../componentes/Controles'
import { Anillo, BarraReparto, Buscador, Contador } from '../componentes/Resultados'
import { COLOR } from '../componentes/color'

const TT = { background: '#0f172a', border: '1px solid #1e293b', borderRadius: 8 }

interface Sensibilidad {
  variable: string
  bajo: number
  alto: number
  etiquetaBajo: string
  etiquetaAlto: string
}

export default function Simulador() {
  const { ficha, seleccionado, setSeleccionado, tipo, cambios, escenario, tipos } = useEstado()
  const [params] = useSearchParams()
  const [sens, setSens] = useState<Sensibilidad[] | null>(null)
  const [porTipo, setPorTipo] = useState<Ficha[] | null>(null)
  const { t } = useIdioma()
  const tr = useTraducciones()

  useEffect(() => {
    const m = params.get('municipio')
    if (m) setSeleccionado(m)
    else if (!seleccionado) setSeleccionado('15031') // Culleredo (A Coruña) como ejemplo
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Análisis de sensibilidad: VAN al mover cada variable ±20 %
  useEffect(() => {
    if (!seleccionado || !ficha) return
    const p = ficha.perfil
    const casos: [string, Partial<typeof cambios>, Partial<typeof escenario>, Partial<typeof cambios>, Partial<typeof escenario>, string, string][] = [
      ['luz', {}, { factor_precio_luz: escenario.factor_precio_luz * 0.8 }, {}, { factor_precio_luz: escenario.factor_precio_luz * 1.2 }, '−20 %', '+20 %'],
      ['venta', { ingreso_eur_kw_mes: p.ingreso_eur_kw_mes * 0.8 }, {}, { ingreso_eur_kw_mes: p.ingreso_eur_kw_mes * 1.2 }, {}, '−20 %', '+20 %'],
      ['ocupacion', { ocupacion: p.ocupacion * 0.8 }, {}, { ocupacion: Math.min(1, p.ocupacion * 1.2) }, {}, '−20 %', '+20 %'],
      ['capex', { capex_meur_por_mw: p.capex_meur_por_mw * 1.2 }, {}, { capex_meur_por_mw: p.capex_meur_por_mw * 0.8 }, {}, '+20 %', '−20 %'],
      ['clima', {}, { incremento_temp_c: escenario.incremento_temp_c + 2 }, {}, {}, '+2 °C', 'actual'],
      ['vida', { vida_util_anios: Math.max(5, p.vida_util_anios - 5) }, {}, { vida_util_anios: p.vida_util_anios + 5 }, {}, '−5', '+5'],
    ]
    let vivo = true
    Promise.all(
      casos.flatMap(([, cb, eb, ca, ea]) => [
        api.ficha({ tipo, cambios: { ...cambios, ...cb }, escenario: { ...escenario, ...eb }, mun_code: seleccionado, aporte_modelos: false }),
        api.ficha({ tipo, cambios: { ...cambios, ...ca }, escenario: { ...escenario, ...ea }, mun_code: seleccionado, aporte_modelos: false }),
      ]),
    ).then((rs) => {
      if (!vivo) return
      const filas = casos.map(([variable, , , , , eb, ea], i) => ({
        variable,
        bajo: rs[2 * i].costes.van_eur - ficha.costes.van_eur,
        alto: rs[2 * i + 1].costes.van_eur - ficha.costes.van_eur,
        etiquetaBajo: eb,
        etiquetaAlto: ea,
      }))
      filas.sort((a, b) => Math.abs(b.alto - b.bajo) - Math.abs(a.alto - a.bajo))
      setSens(filas)
    })
    return () => {
      vivo = false
    }
  }, [ficha, seleccionado, tipo, cambios, escenario])

  // Nombres de las variables y de los extremos en el idioma elegido
  const sensTraducida = useMemo(() => {
    const nombre: Record<string, string> = {
      luz: t('Precio de la luz', 'Electricity price'),
      venta: t('Precio de venta', 'Selling price'),
      ocupacion: t('Ocupación', 'Occupancy'),
      capex: t('CAPEX por MW', 'CAPEX per MW'),
      clima: t('Clima (+2 °C)', 'Climate (+2 °C)'),
      vida: t('Vida útil', 'Lifetime'),
    }
    const extremo = (e: string) =>
      e === 'actual' ? t('actual', 'current') : e === '−5' || e === '+5' ? `${e} ${t('años', 'years')}` : e
    return sens?.map((s) => ({ ...s, variable: nombre[s.variable] ?? s.variable, etiquetaBajo: extremo(s.etiquetaBajo), etiquetaAlto: extremo(s.etiquetaAlto) })) ?? null
  }, [sens, t])

  // El mismo municipio con cada tipo de CPD
  useEffect(() => {
    if (!seleccionado || !tipos) return
    Promise.all(tipos.tipos.map((t) => api.ficha({ tipo: t.clave, cambios: {}, escenario, mun_code: seleccionado, aporte_modelos: false }))).then(setPorTipo)
  }, [seleccionado, tipos, escenario])

  const c = ficha?.costes
  return (
    <div className="pagina simulador">
      <aside className="panel panel-fijo">
        <div className="panel-scroll">
          <h3 className="titulo-panel">{t('Municipio', 'Municipality')}</h3>
          <Buscador />
          <h3 className="titulo-panel">{t('Tipo de centro de datos', 'Data centre type')}</h3>
          <SelectorTipo />
          <Seccion titulo={t('Parámetros del CPD', 'Data centre parameters')}>
            <ParametrosCPD />
          </Seccion>
          <Seccion titulo={t('Escenario futuro', 'Future scenario')}>
            <PanelEscenario />
          </Seccion>
        </div>
      </aside>

      <main className="contenido">
        {!ficha || !c ? (
          <div className="esqueleto" style={{ height: 600 }} />
        ) : (
          <>
            <header className="cab-pagina">
              <Anillo nota={ficha.puntuacion} tam={84} />
              <div>
                <h1>
                  {tr.tipoNombre(ficha.perfil)} {t('en', 'in')} {ficha.municipio.mun_name}
                </h1>
                <p>
                  {ficha.municipio.prov_name} · {fmt.n(ficha.perfil.potencia_ti_mw, 1)} {t('MW TI', 'MW IT')} · Tier {ficha.perfil.tier} ·{' '}
                  {t('refrigeración', 'cooling')} {tr.refrigeracion(ficha.perfil.refrigeracion)} · {fmt.n(ficha.perfil.n_racks)} racks
                </p>
              </div>
            </header>

            <div className="kpis kpis-grandes">
              <div><span>{t('Inversión inicial', 'Initial investment')}</span><b><Contador valor={c.capex_eur} formato={fmt.eur} /></b></div>
              <div><span>{t('Gasto mensual', 'Monthly cost')}</span><b><Contador valor={c.opex_anual_eur / 12} formato={fmt.eur} /></b></div>
              <div><span>{t('Retorno de la inversión', 'Payback period')}</span><b>{fmt.anios(c.retorno_anios)}</b></div>
              <div><span>{t('VAN a', 'NPV over')} {ficha.perfil.vida_util_anios} {t('años', 'years')}</span><b className={c.van_eur >= 0 ? 'bien' : 'mal'}><Contador valor={c.van_eur} formato={fmt.eur} /></b></div>
              <div><span>{t('TIR', 'IRR')}</span><b>{c.tir == null ? '—' : fmt.pct(c.tir * 100, 1)}</b></div>
              <div><span>PUE</span><b><Contador valor={c.pue} formato={(v) => fmt.n(v, 3)} /></b></div>
            </div>

            <div className="rejilla-2">
              <section className="tarjeta">
                <h3>{t('Flujo de caja', 'Cash flow')}</h3>
                <p className="ayuda">
                  {t(
                    'Barras: caja de cada año. Línea: acumulado. El retorno llega cuando la línea cruza el cero.',
                    'Bars: cash in each year. Line: cumulative. Payback is reached when the line crosses zero.',
                  )}
                </p>
                <ResponsiveContainer width="100%" height={260}>
                  <ComposedChart data={c.flujos}>
                    <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
                    <XAxis dataKey="anio" tick={{ fill: '#64748b', fontSize: 11 }} />
                    <YAxis tickFormatter={(v) => fmt.eur(v)} tick={{ fill: '#64748b', fontSize: 11 }} width={70} />
                    <Tooltip contentStyle={TT} formatter={(v) => fmt.eur(Number(v))} labelFormatter={(l) => `${t('Año', 'Year')} ${l}`} />
                    <ReferenceLine y={0} stroke="#94a3b8" />
                    <Bar dataKey="flujo" name={t('Caja del año', 'Cash in the year')}>
                      {c.flujos.map((f) => (
                        <Cell key={f.anio} fill={f.flujo < 0 ? COLOR.mal : '#334155'} />
                      ))}
                    </Bar>
                    <Line dataKey="acumulado" name={t('Acumulado', 'Cumulative')} stroke="#2dd4bf" strokeWidth={2.5} dot={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </section>

              <section className="tarjeta">
                <h3>{t('Sensibilidad del VAN', 'NPV sensitivity')}</h3>
                <p className="ayuda">
                  {t(
                    'Cuánto cambia el VAN si cada variable empeora o mejora. Las de arriba son las que más riesgo meten.',
                    'How much the NPV changes if each variable gets worse or better. Those at the top add the most risk.',
                  )}
                </p>
                {sensTraducida ? (
                  <ResponsiveContainer width="100%" height={260}>
                    <BarChart data={sensTraducida} layout="vertical" stackOffset="sign" margin={{ left: 20 }}>
                      <CartesianGrid stroke="rgba(255,255,255,.06)" horizontal={false} />
                      <XAxis type="number" tickFormatter={(v) => fmt.eur(v)} tick={{ fill: '#64748b', fontSize: 11 }} />
                      <YAxis type="category" dataKey="variable" tick={{ fill: '#cbd5e1', fontSize: 12 }} width={110} />
                      <ReferenceLine x={0} stroke="#94a3b8" />
                      <Tooltip
                        contentStyle={TT}
                        formatter={(v, n, it) => {
                          const s = it.payload as Sensibilidad
                          return [fmt.eur(Number(v)), n === 'bajo' ? s.etiquetaBajo : s.etiquetaAlto]
                        }}
                      />
                      <Bar dataKey="bajo" fill={COLOR.mal} radius={3} />
                      <Bar dataKey="alto" fill="#2dd4bf" radius={3} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="esqueleto" style={{ height: 260 }} />
                )}
              </section>

              <section className="tarjeta">
                <h3>{t('Gasto anual', 'Annual cost')}</h3>
                <BarraReparto partes={c.opex_desglose} />
                <div className="kpis">
                  <div><span>{t('Electricidad', 'Electricity')}</span><b>{fmt.n(c.energia_mwh / 1000, 1)} {t('GWh/año', 'GWh/yr')}</b></div>
                  <div><span>{t('Precio', 'Price')}</span><b>{fmt.n(c.precio_kwh * 1000, 1)} €/MWh</b></div>
                  <div><span>{t('Agua', 'Water')}</span><b>{fmt.n(c.agua_m3)} {t('m³/año', 'm³/yr')}</b></div>
                  <div><span>CO₂</span><b>{fmt.n(c.co2_t)} {t('t/año', 't/yr')}</b></div>
                </div>
              </section>

              <section className="tarjeta">
                <h3>{t('¿Qué tipo de CPD encaja mejor aquí?', 'Which data centre type fits best here?')}</h3>
                {porTipo ? (
                  <table className="tabla">
                    <thead>
                      <tr>
                        <th>{t('Tipo', 'Type')}</th><th>{t('Nota', 'Score')}</th><th>CAPEX</th><th>{t('Retorno', 'Payback')}</th>
                        <th>{t('VAN', 'NPV')}</th><th>{t('Red', 'Grid')}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {porTipo.map((f) => (
                        <tr key={f.perfil.clave} className={f.perfil.clave === tipo ? 'activo' : ''}>
                          <td>{tr.tipoNombre(f.perfil)}</td>
                          <td><b>{fmt.n(f.puntuacion, 1)}</b></td>
                          <td>{fmt.eur(f.costes.capex_eur)}</td>
                          <td>{fmt.anios(f.costes.retorno_anios)}</td>
                          <td className={f.costes.van_eur >= 0 ? 'bien' : 'mal'}>{fmt.eur(f.costes.van_eur)}</td>
                          <td className={(f.impacto.pct_capacidad_red_usada ?? 0) > 100 ? 'mal' : ''}>
                            {fmt.pct(f.impacto.pct_capacidad_red_usada, 0)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <div className="esqueleto" style={{ height: 200 }} />
                )}
                <p className="ayuda">
                  {t(
                    '«Red» = parte de la capacidad eléctrica libre a 50 km que usaría. Más de 100 % = no cabe.',
                    '“Grid” = share of the free grid capacity within 50 km it would use. Over 100 % = it does not fit.',
                  )}
                </p>
              </section>
            </div>
          </>
        )}
      </main>
    </div>
  )
}
