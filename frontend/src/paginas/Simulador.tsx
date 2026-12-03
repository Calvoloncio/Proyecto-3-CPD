// Simulador económico de un CPD en un municipio: KPIs, caja, sensibilidad y tipos.
import { useEffect, useState } from 'react'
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
import { PanelEscenario, ParametrosCPD, Seccion, SelectorTipo } from '../componentes/Controles'
import { Anillo, BarraReparto, Buscador, Contador } from '../componentes/Resultados'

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
      ['Precio de la luz', {}, { factor_precio_luz: escenario.factor_precio_luz * 0.8 }, {}, { factor_precio_luz: escenario.factor_precio_luz * 1.2 }, '−20 %', '+20 %'],
      ['Precio de venta', { ingreso_eur_kw_mes: p.ingreso_eur_kw_mes * 0.8 }, {}, { ingreso_eur_kw_mes: p.ingreso_eur_kw_mes * 1.2 }, {}, '−20 %', '+20 %'],
      ['Ocupación', { ocupacion: p.ocupacion * 0.8 }, {}, { ocupacion: Math.min(1, p.ocupacion * 1.2) }, {}, '−20 %', '+20 %'],
      ['CAPEX por MW', { capex_meur_por_mw: p.capex_meur_por_mw * 1.2 }, {}, { capex_meur_por_mw: p.capex_meur_por_mw * 0.8 }, {}, '+20 %', '−20 %'],
      ['Clima (+2 °C)', {}, { incremento_temp_c: escenario.incremento_temp_c + 2 }, {}, {}, '+2 °C', 'actual'],
      ['Vida útil', { vida_util_anios: Math.max(5, p.vida_util_anios - 5) }, {}, { vida_util_anios: p.vida_util_anios + 5 }, {}, '−5 años', '+5 años'],
    ]
    let vivo = true
    Promise.all(
      casos.flatMap(([, cb, eb, ca, ea]) => [
        api.ficha({ tipo, cambios: { ...cambios, ...cb }, escenario: { ...escenario, ...eb }, mun_code: seleccionado }),
        api.ficha({ tipo, cambios: { ...cambios, ...ca }, escenario: { ...escenario, ...ea }, mun_code: seleccionado }),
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

  // El mismo municipio con cada tipo de CPD
  useEffect(() => {
    if (!seleccionado || !tipos) return
    Promise.all(tipos.tipos.map((t) => api.ficha({ tipo: t.clave, cambios: {}, escenario, mun_code: seleccionado }))).then(setPorTipo)
  }, [seleccionado, tipos, escenario])

  const c = ficha?.costes
  return (
    <div className="pagina simulador">
      <aside className="panel panel-fijo">
        <div className="panel-scroll">
          <h3 className="titulo-panel">Municipio</h3>
          <Buscador />
          <h3 className="titulo-panel">Tipo de centro de datos</h3>
          <SelectorTipo />
          <Seccion titulo="Parámetros del CPD">
            <ParametrosCPD />
          </Seccion>
          <Seccion titulo="Escenario futuro">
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
                  {ficha.perfil.nombre} en {ficha.municipio.mun_name}
                </h1>
                <p>
                  {ficha.municipio.prov_name} · {fmt.n(ficha.perfil.potencia_ti_mw, 1)} MW TI · Tier {ficha.perfil.tier} · refrigeración{' '}
                  {ficha.perfil.refrigeracion} · {fmt.n(ficha.perfil.n_racks)} racks
                </p>
              </div>
            </header>

            <div className="kpis kpis-grandes">
              <div><span>Inversión inicial</span><b><Contador valor={c.capex_eur} formato={fmt.eur} /></b></div>
              <div><span>Gasto mensual</span><b><Contador valor={c.opex_anual_eur / 12} formato={fmt.eur} /></b></div>
              <div><span>Retorno de la inversión</span><b>{fmt.anios(c.retorno_anios)}</b></div>
              <div><span>VAN a {ficha.perfil.vida_util_anios} años</span><b className={c.van_eur >= 0 ? 'bien' : 'mal'}><Contador valor={c.van_eur} formato={fmt.eur} /></b></div>
              <div><span>TIR</span><b>{c.tir == null ? '—' : fmt.pct(c.tir * 100, 1)}</b></div>
              <div><span>PUE</span><b><Contador valor={c.pue} formato={(v) => fmt.n(v, 3)} /></b></div>
            </div>

            <div className="rejilla-2">
              <section className="tarjeta">
                <h3>Flujo de caja</h3>
                <p className="ayuda">Barras: caja de cada año. Línea: acumulado. El retorno llega cuando la línea cruza el cero.</p>
                <ResponsiveContainer width="100%" height={260}>
                  <ComposedChart data={c.flujos}>
                    <CartesianGrid stroke="rgba(255,255,255,.06)" vertical={false} />
                    <XAxis dataKey="anio" tick={{ fill: '#64748b', fontSize: 11 }} />
                    <YAxis tickFormatter={(v) => fmt.eur(v)} tick={{ fill: '#64748b', fontSize: 11 }} width={70} />
                    <Tooltip contentStyle={TT} formatter={(v) => fmt.eur(Number(v))} labelFormatter={(l) => `Año ${l}`} />
                    <ReferenceLine y={0} stroke="#94a3b8" />
                    <Bar dataKey="flujo" name="Caja del año">
                      {c.flujos.map((f) => (
                        <Cell key={f.anio} fill={f.flujo < 0 ? '#f87171' : '#334155'} />
                      ))}
                    </Bar>
                    <Line dataKey="acumulado" name="Acumulado" stroke="#2dd4bf" strokeWidth={2.5} dot={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </section>

              <section className="tarjeta">
                <h3>Sensibilidad del VAN</h3>
                <p className="ayuda">Cuánto cambia el VAN si cada variable empeora o mejora. Las de arriba son las que más riesgo meten.</p>
                {sens ? (
                  <ResponsiveContainer width="100%" height={260}>
                    <BarChart data={sens} layout="vertical" stackOffset="sign" margin={{ left: 20 }}>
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
                      <Bar dataKey="bajo" fill="#f87171" radius={3} />
                      <Bar dataKey="alto" fill="#2dd4bf" radius={3} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="esqueleto" style={{ height: 260 }} />
                )}
              </section>

              <section className="tarjeta">
                <h3>Gasto anual</h3>
                <BarraReparto partes={c.opex_desglose} />
                <div className="kpis">
                  <div><span>Electricidad</span><b>{fmt.n(c.energia_mwh / 1000, 1)} GWh/año</b></div>
                  <div><span>Precio</span><b>{fmt.n(c.precio_kwh * 1000, 1)} €/MWh</b></div>
                  <div><span>Agua</span><b>{fmt.n(c.agua_m3)} m³/año</b></div>
                  <div><span>CO₂</span><b>{fmt.n(c.co2_t)} t/año</b></div>
                </div>
              </section>

              <section className="tarjeta">
                <h3>¿Qué tipo de CPD encaja mejor aquí?</h3>
                {porTipo ? (
                  <table className="tabla">
                    <thead>
                      <tr><th>Tipo</th><th>Nota</th><th>CAPEX</th><th>Retorno</th><th>VAN</th><th>Red</th></tr>
                    </thead>
                    <tbody>
                      {porTipo.map((f) => (
                        <tr key={f.perfil.clave} className={f.perfil.clave === tipo ? 'activo' : ''}>
                          <td>{f.perfil.nombre}</td>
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
                <p className="ayuda">«Red» = parte de la capacidad eléctrica libre a 50 km que usaría. Más de 100 % = no cabe.</p>
              </section>
            </div>
          </>
        )}
      </main>
    </div>
  )
}
