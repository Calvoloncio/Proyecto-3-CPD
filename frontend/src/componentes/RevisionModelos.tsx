// Revisión detallada de los modelos del plan ya entrenados (A1, A3, A4): métricas,
// comparación con la línea base, resultados por comunidad y backtest.
import { useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmt } from '../api'
import type { MapeReconciliacion, ReconciliacionA1, ResultadoA1, ResultadoA3, ResultadoA4, ResultadosModelos } from '../api'
import { useIdioma, useTraducciones } from '../idioma'

const TT = { background: '#0f172a', border: '1px solid #1e293b', borderRadius: 8 }
const ESPANA = 'España'

type OrdenA1 = 'mape_test' | 'mejora_vs_ingenuo_pct' | 'ccaa'

function RevisionA1({ r }: { r: ResultadoA1 }) {
  const { t } = useIdioma()
  const tr = useTraducciones()
  const [orden, setOrden] = useState<OrdenA1>('mape_test')

  const barras = useMemo(
    () =>
      Object.entries(r.mape_seleccion_medio_por_modelo)
        .map(([m, v]) => ({ m, nombre: m, v, gana: r.veces_ganador[m] ?? 0 }))
        .sort((a, b) => a.v - b.v),
    [r],
  )
  const filas = useMemo(() => {
    const f = Object.entries(r.por_ccaa).map(([ccaa, v]) => ({ ccaa, ...v }))
    return f.sort((a, b) => {
      if (a.ccaa === ESPANA) return -1
      if (b.ccaa === ESPANA) return 1
      if (orden === 'ccaa') return a.ccaa.localeCompare(b.ccaa)
      if (orden === 'mejora_vs_ingenuo_pct') return b.mejora_vs_ingenuo_pct - a.mejora_vs_ingenuo_pct
      return a.mape_test - b.mape_test
    })
  }, [r, orden])
  const pierden = filas.filter((f) => f.mejora_vs_ingenuo_pct < 0 && f.modelo !== 'ingenuo').length
  const nombreCorto: Record<string, string> = {
    ingenuo: t('Ingenuo', 'Naive'),
    ets: 'ETS',
    sarima: 'SARIMA',
    sarimax: 'SARIMAX',
    gbm: 'GBM',
  }

  return (
    <section className="tarjeta revision">
      <div className="tarjeta-cab">
        <div>
          <h2>A1 · {t('Demanda eléctrica por comunidad (hasta 2035)', 'Electricity demand per region (to 2035)')}</h2>
          <p className="ayuda">
            {t('Entrenado el', 'Trained on')} {r.fecha_entrenamiento} · {t('semilla', 'seed')} {r.semilla} · notebooks/A1_demanda.ipynb
          </p>
        </div>
      </div>

      <div className="kpis kpis-grandes">
        <div>
          <span>{t(`MAPE en ${r.test.anio} (año reservado)`, `MAPE on ${r.test.anio} (held-out year)`)}</span>
          <b className={r.test.mape_medio_ganadores < r.test.mape_medio_ingenuo ? 'bien' : 'mal'}>{fmt.pct(r.test.mape_medio_ganadores, 2)}</b>
          <small>{t('media de las comunidades', 'mean over regions')}</small>
        </div>
        <div>
          <span>{t('Ingenuo en el mismo año', 'Naive, same year')}</span>
          <b>{fmt.pct(r.test.mape_medio_ingenuo, 2)}</b>
          <small>{t('mismo mes del año anterior', 'same month last year')}</small>
        </div>
        <div>
          <span>{t('Mejora frente al ingenuo', 'Improvement over naive')}</span>
          <b className={r.test.mejora_vs_ingenuo_pct > 0 ? 'bien' : 'mal'}>{fmt.pct(r.test.mejora_vs_ingenuo_pct, 1)}</b>
          <small>{t('menos error', 'less error')}</small>
        </div>
        <div>
          <span>{t('España (total)', 'Spain (total)')}</span>
          <b>{fmt.pct(r.por_ccaa[ESPANA]?.mape_test_reconciliado ?? r.por_ccaa[ESPANA]?.mape_test, 2)}</b>
          <small>
            {t('ingenuo', 'naive')} {fmt.pct(r.por_ccaa[ESPANA]?.mape_test_ingenuo, 2)}
            {r.reconciliacion
              ? ` · ${t('modelo directo', 'own model')} ${fmt.pct(r.por_ccaa[ESPANA]?.mape_test, 2)}`
              : ` · ${tr.modelo(nombreCorto[r.por_ccaa[ESPANA]?.modelo ?? ''])}`}
          </small>
        </div>
      </div>

      <div className="revision-columnas">
        <div>
          <h3 className="subtitulo">{t('Error medio por modelo en la selección (2022–2024)', 'Mean error per model during selection (2022–2024)')}</h3>
          <ResponsiveContainer width="100%" height={210}>
            <BarChart data={barras} layout="vertical" margin={{ left: 10, right: 30 }}>
              <CartesianGrid stroke="rgba(255,255,255,.06)" horizontal={false} />
              <XAxis type="number" tick={{ fill: '#64748b', fontSize: 11 }} tickFormatter={(v) => `${v} %`} />
              <YAxis type="category" dataKey="m" tick={{ fill: '#cbd5e1', fontSize: 12 }} tickFormatter={(m) => nombreCorto[m] ?? m} width={80} />
              <Tooltip
                contentStyle={TT}
                cursor={{ fill: 'rgba(255,255,255,.04)' }}
                formatter={(v, _n, p) => [
                  `${fmt.pct(Number(v), 2)} · ${t('elegido en', 'chosen in')} ${p.payload.gana} ${t('series', 'series')}`,
                  tr.modelo(r.modelos[p.payload.m]),
                ]}
                labelFormatter={() => ''}
              />
              <Bar dataKey="v" radius={[0, 4, 4, 0]} isAnimationActive animationDuration={800}>
                {barras.map((b) => (
                  <Cell key={b.m} fill={b.m === 'ingenuo' ? '#64748b' : '#a78bfa'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div>
          <h3 className="subtitulo">{t('Cómo se valida', 'How it is validated')}</h3>
          <ul className="lista-revision">
            <li>
              {t(
                'Origen móvil: se entrena hasta diciembre de un año y se predicen los 12 meses del siguiente, sin ver nunca el futuro.',
                'Rolling origin: train up to December of one year and forecast the next 12 months, never seeing the future.',
              )}
            </li>
            <li>
              {t(
                'El modelo de cada comunidad se elige con 2022–2024; el error que se reporta es el de 2025, que no interviene en la elección.',
                'Each region’s model is chosen on 2022–2024; the reported error is 2025, which plays no part in the choice.',
              )}
            </li>
            <li>
              {t(
                'Variables: grados-día de calefacción (base 18 °C) y refrigeración (base 21 °C) con la temperatura ponderada por población, días laborables y el confinamiento de 2020. En el futuro, clima típico de 2016–2025.',
                'Features: heating (18 °C base) and cooling (21 °C base) degree days with population-weighted temperature, working days and the 2020 lockdown. In the future, typical 2016–2025 climate.',
              )}
            </li>
            <li>
              {pierden === 0
                ? t('El modelo elegido gana al ingenuo en 2025 en todas las series.', 'The chosen model beats the naive one in 2025 in every series.')
                : t(
                    `En ${pierden} serie(s) el modelo elegido pierde frente al ingenuo en 2025 (en rojo en la tabla).`,
                    `In ${pierden} series the chosen model loses to the naive one in 2025 (red in the table).`,
                  )}
            </li>
          </ul>
        </div>
      </div>

      {r.reconciliacion && <Reconciliacion rc={r.reconciliacion} />}

      <div className="tarjeta-cab">
        <h3 className="subtitulo">{t('Resultado por comunidad', 'Result per region')}</h3>
        <div className="fila-botones">
          {(
            [
              ['mape_test', t('Menor error', 'Lowest error')],
              ['mejora_vs_ingenuo_pct', t('Mayor mejora', 'Largest gain')],
              ['ccaa', t('Nombre', 'Name')],
            ] as [OrdenA1, string][]
          ).map(([k, l]) => (
            <button key={k} className={orden === k ? 'activo' : ''} onClick={() => setOrden(k)}>
              {l}
            </button>
          ))}
        </div>
      </div>
      <div className="tabla-scroll">
        <table className="tabla">
          <thead>
            <tr>
              <th>{t('Comunidad', 'Region')}</th>
              <th>{t('Modelo elegido', 'Chosen model')}</th>
              {Object.keys(nombreCorto).map((m) => (
                <th key={m}>{nombreCorto[m]} <em className="th-nota">22–24</em></th>
              ))}
              <th>MAPE {r.test.anio}</th>
              <th>{t('Ingenuo', 'Naive')} {r.test.anio}</th>
              <th>{t('Mejora', 'Gain')}</th>
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => (
              <tr key={f.ccaa} className={f.ccaa === ESPANA ? 'activo' : ''}>
                <td>{f.ccaa === ESPANA ? t('España', 'Spain') : f.ccaa}</td>
                <td>{nombreCorto[f.modelo] ?? f.modelo}</td>
                {Object.keys(nombreCorto).map((m) => (
                  <td key={m} className={m === f.modelo ? 'celda-elegida' : 'tenue'}>
                    {fmt.n(f.mape_seleccion_por_modelo[m], 2)}
                  </td>
                ))}
                <td>
                  <b>{fmt.pct(f.mape_test, 2)}</b>
                </td>
                <td>{fmt.pct(f.mape_test_ingenuo, 2)}</td>
                <td className={f.mejora_vs_ingenuo_pct > 0 ? 'bien' : f.mejora_vs_ingenuo_pct < 0 ? 'mal' : ''}>
                  {f.mejora_vs_ingenuo_pct > 0 ? '+' : ''}
                  {fmt.pct(f.mejora_vs_ingenuo_pct, 1)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="ayuda">
        {t(
          'Columnas 22–24: MAPE medio de cada modelo en los años de selección; el elegido va resaltado. «Mejora» compara el error de 2025 con el del ingenuo. Los peores resultados son Asturias, País Vasco y Cantabria, por cambios en la gran industria que la serie no puede anticipar, y Ceuta, con una demanda muy pequeña y ruidosa: es la única serie en la que el modelo elegido pierde frente al ingenuo en 2025.',
          'Columns 22–24: mean MAPE of each model in the selection years; the chosen one is highlighted. “Gain” compares the 2025 error with the naive one. The worst results are Asturias, the Basque Country and Cantabria, due to heavy-industry changes the series cannot anticipate, and Ceuta, whose demand is tiny and noisy: it is the only series where the chosen model loses to the naive one in 2025.',
        )}
      </p>
    </section>
  )
}

// Reconciliación de España con la suma de comunidades: métodos comparados
function Reconciliacion({ rc }: { rc: ReconciliacionA1 }) {
  const { t } = useIdioma()
  const nombres: Record<string, [string, string]> = {
    sin_reconciliar: ['Sin reconciliar', 'Not reconciled'],
    ascendente: ['Ascendente (España = suma)', 'Bottom-up (Spain = sum)'],
    proporcional: ['Proporcional (escalar a España)', 'Proportional (scale to Spain)'],
    wls: ['Mínimos cuadrados ponderados', 'Weighted least squares'],
  }
  const nombre = (m: string) => (nombres[m] ? t(...nombres[m]) : (rc.metodos[m] ?? m))
  const [s0, s1] = rc.anios_seleccion
  const anioTest = s1 + 1
  const e = rc.espana_anio_final_gwh
  const mejorSel = (k: keyof MapeReconciliacion) => Math.min(...Object.values(rc.seleccion).map((v) => v[k]))
  const mejorTest = (k: keyof MapeReconciliacion) => Math.min(...Object.values(rc.test).map((v) => v[k]))
  return (
    <>
      <h3 className="subtitulo">{t('Reconciliación: España = suma de comunidades', 'Reconciliation: Spain = sum of regions')}</h3>
      <div className="revision-columnas">
        <div className="tabla-scroll">
          <table className="tabla">
            <thead>
              <tr>
                <th>{t('Método', 'Method')}</th>
                <th>
                  {t('España', 'Spain')} <em className="th-nota">{s0}–{String(s1).slice(2)}</em>
                </th>
                <th>
                  {t('Todas', 'All')} <em className="th-nota">{s0}–{String(s1).slice(2)}</em>
                </th>
                <th>
                  {t('España', 'Spain')} <em className="th-nota">{anioTest}</em>
                </th>
                <th>
                  {t('Comunidades', 'Regions')} <em className="th-nota">{anioTest}</em>
                </th>
              </tr>
            </thead>
            <tbody>
              {Object.keys(rc.seleccion).map((m) => {
                const s = rc.seleccion[m]
                const te = rc.test[m]
                const c = (v: number, mejor: number) => (v === mejor ? 'celda-elegida' : '')
                return (
                  <tr key={m} className={m === rc.metodo ? 'activo' : ''}>
                    <td>
                      {nombre(m)}
                      {m === rc.metodo ? ` · ${t('elegido', 'chosen')}` : ''}
                    </td>
                    <td className={c(s.mape_espana, mejorSel('mape_espana'))}>{fmt.pct(s.mape_espana, 2)}</td>
                    <td className={c(s.mape_medio_todas, mejorSel('mape_medio_todas'))}>{fmt.pct(s.mape_medio_todas, 2)}</td>
                    <td className={c(te.mape_espana, mejorTest('mape_espana'))}>{fmt.pct(te.mape_espana, 2)}</td>
                    <td className={c(te.mape_medio_comunidades, mejorTest('mape_medio_comunidades'))}>
                      {fmt.pct(te.mape_medio_comunidades, 2)}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <ul className="lista-revision">
          <li>
            {t(
              `España se modela aparte, así que su previsión no cuadraba con la suma de las comunidades: en ${rc.anio_final}, ${fmt.n(e.modelo_directo / 1000, 1)} TWh frente a ${fmt.n(e.suma_comunidades / 1000, 1)} TWh. Ahora la previsión de España es ${fmt.n(e.reconciliada / 1000, 1)} TWh y cuadra con la suma de las comunidades.`,
              `Spain is modelled separately, so its forecast did not match the sum of the regions: in ${rc.anio_final}, ${fmt.n(e.modelo_directo / 1000, 1)} TWh vs ${fmt.n(e.suma_comunidades / 1000, 1)} TWh. The Spain forecast is now ${fmt.n(e.reconciliada / 1000, 1)} TWh and matches the sum of the regions.`,
            )}
          </li>
          <li>
            {t(
              `El método se elige como los modelos: con ${s0}–${s1} (menor error medio de las 20 series) y se mide en ${anioTest}. ${s0 - 1} no entra porque el método ponderado necesita errores de años anteriores.`,
              `The method is chosen like the models: on ${s0}–${s1} (lowest mean error over the 20 series) and measured on ${anioTest}. ${s0 - 1} is left out because the weighted method needs errors from earlier years.`,
            )}
          </li>
          <li>
            {rc.test[rc.metodo].mape_medio_todas > mejorTest('mape_medio_todas')
              ? t(
                  `En ${anioTest} el elegido no es el mejor (${fmt.pct(rc.test[rc.metodo].mape_medio_todas, 2)} frente a ${fmt.pct(mejorTest('mape_medio_todas'), 2)} de media en las 20 series). Las diferencias son de décimas, así que ningún método es claramente superior.`,
                  `In ${anioTest} the chosen method is not the best (${fmt.pct(rc.test[rc.metodo].mape_medio_todas, 2)} vs ${fmt.pct(mejorTest('mape_medio_todas'), 2)} mean over the 20 series). The differences are tenths of a point, so no method is clearly superior.`,
                )
              : t(`En ${anioTest} el método elegido también es el mejor.`, `In ${anioTest} the chosen method is also the best.`)}
          </li>
        </ul>
      </div>
    </>
  )
}

function RevisionA3({ r }: { r: ResultadoA3 }) {
  const { t } = useIdioma()
  const tr = useTraducciones()
  const [h, setH] = useState(1)
  const clave = h === 1 ? '1_año' : `${h}_años`
  const bt = r.backtest[clave]
  const cortes = r.cortes.filter((c) => c.horizonte === h)
  const p = r.parametros
  const pc = r.periodo_completo

  return (
    <section className="tarjeta revision">
      <div>
        <h2>A3 · {t('Precio de la luz a largo plazo, por escenarios (hasta 2045)', 'Long-term electricity price scenarios (to 2045)')}</h2>
        <p className="ayuda">
          {tr.modelo(r.modelo.nombre)} · {t('Entrenado el', 'Trained on')} {r.fecha_entrenamiento} · {t('semilla', 'seed')} {r.semilla} · notebooks/A3_precio.ipynb
        </p>
      </div>

      <div className="kpis kpis-grandes">
        <div>
          <span>{t('Escenario bajo', 'Low scenario')} (P10)</span>
          <b>{fmt.n(pc.bajo_p10, 1)} €/MWh</b>
          <small>{t('media', 'mean')} {pc.anios}</small>
        </div>
        <div>
          <span>{t('Escenario medio', 'Central scenario')} (P50)</span>
          <b>{fmt.n(pc.medio_p50, 1)} €/MWh</b>
          <small>{t('media', 'mean')} {pc.anios}</small>
        </div>
        <div>
          <span>{t('Escenario alto', 'High scenario')} (P90)</span>
          <b>{fmt.n(pc.alto_p90, 1)} €/MWh</b>
          <small>{t('media', 'mean')} {pc.anios}</small>
        </div>
        <div>
          <span>{t('Mediana a largo plazo', 'Long-run median')}</span>
          <b>{fmt.n(p.mediana_largo_plazo_eur_mwh, 1)} €/MWh</b>
          <small>
            φ {fmt.n(p.phi, 2)} · Φ {fmt.n(p.phi_estacional, 2)} · σ {fmt.n(p.sigma_residuos, 2)}
          </small>
        </div>
      </div>

      <div className="tarjeta-cab">
        <h3 className="subtitulo">{t('Backtest con origen móvil', 'Rolling-origin backtest')}</h3>
        <div className="fila-botones">
          {[1, 2].map((x) => (
            <button key={x} className={h === x ? 'activo' : ''} onClick={() => setH(x)}>
              {x === 1 ? t('1 año vista', '1 year ahead') : t('2 años vista', '2 years ahead')}
            </button>
          ))}
        </div>
      </div>
      {bt && (
        <div className="kpis kpis-grandes">
          <div>
            <span>{t('Error del modelo (MAE)', 'Model error (MAE)')}</span>
            <b className="bien">{fmt.n(bt.mae_eur_mwh.sarima_mediana, 1)} €/MWh</b>
            <small>{bt.n_cortes} {t('años de prueba', 'test years')}</small>
          </div>
          <div>
            <span>{t('Repetir el último año', 'Repeat last year')}</span>
            <b>{fmt.n(bt.mae_eur_mwh.ingenuo_ultimo_anio, 1)} €/MWh</b>
          </div>
          <div>
            <span>{t('Media de los 3 últimos años', 'Mean of last 3 years')}</span>
            <b>{fmt.n(bt.mae_eur_mwh.ingenuo_media_3a, 1)} €/MWh</b>
          </div>
          <div>
            <span>{t('Cobertura P10–P90', 'P10–P90 coverage')}</span>
            <b className={bt.cobertura_p10_p90_pct >= 70 ? 'bien' : 'mal'}>{fmt.pct(bt.cobertura_p10_p90_pct, 0)}</b>
            <small>{t('lo ideal ≈ 80 %', 'ideal ≈ 80 %')}</small>
          </div>
        </div>
      )}
      <div className="tabla-scroll">
        <table className="tabla">
          <thead>
            <tr>
              <th>{t('Entrenado hasta', 'Trained up to')}</th>
              <th>{t('Año predicho', 'Year forecast')}</th>
              <th>{t('Real', 'Actual')}</th>
              <th>P50</th>
              <th>P10 – P90</th>
              <th>{t('Último año', 'Last year')}</th>
              <th>{t('Media 3 años', '3-year mean')}</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {cortes.map((c) => (
              <tr key={c.anio}>
                <td>{c.anio - h}</td>
                <td>{c.anio}</td>
                <td>
                  <b>{fmt.n(c.real, 1)}</b>
                </td>
                <td>{fmt.n(c.p50, 1)}</td>
                <td>
                  {fmt.n(c.p10, 1)} – {fmt.n(c.p90, 1)}
                </td>
                <td className="tenue">{fmt.n(c.ingenuo, 1)}</td>
                <td className="tenue">{fmt.n(c.media_3a, 1)}</td>
                <td className={c.dentro ? 'bien' : 'mal'}>{c.dentro ? t('dentro', 'inside') : t('fuera', 'outside')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3 className="subtitulo">{t('Qué tener en cuenta', 'Caveats')}</h3>
      <ul className="lista-revision">
        <li>
          {t(
            'No anticipó la crisis del gas de 2021–2022: solo mira el histórico del precio. Desde 2022 el valor real cae siempre dentro de P10–P90.',
            'It did not anticipate the 2021–2022 gas crisis: it only sees price history. Since 2022 the actual value always falls within P10–P90.',
          )}
        </li>
        <li>
          {t(
            'A 2 años la cobertura baja: la banda es algo estrecha para choques tan grandes. El escenario alto es un «estrés», no el peor caso posible.',
            'At 2 years coverage drops: the band is a bit narrow for shocks this large. The high scenario is a stress case, not the worst possible case.',
          )}
        </li>
        <li>
          {t(
            'No incluye futuros de OMIP, gas, CO₂ ni la entrada de renovables. Es precio mayorista: un CPD paga además peajes, cargos e impuestos (A4).',
            'It excludes OMIP futures, gas, CO₂ and new renewables. It is the wholesale price: a data centre also pays network charges, levies and taxes (A4).',
          )}
        </li>
        <li>
          {t(
            'Datos: precio spot de REE (serie 600). Hasta este modelo la tabla tenía el PVPC desde junio de 2021; se corrigió en el ETL.',
            'Data: REE spot price (series 600). Until this model the table held the PVPC from June 2021; it was fixed in the ETL.',
          )}
        </li>
      </ul>
    </section>
  )
}

// Nombres de los modelos de A4 tal como los guarda metricas.json, en inglés
const MODELOS_A4_EN: Record<string, string> = {
  'Base: repetir el último precio': 'Baseline: repeat the last price',
  'Base: factor fijo precio/spot (el último)': 'Baseline: fixed price/spot factor (the last one)',
  'Regresión: a + b · spot': 'Regression: a + b · spot',
  'Regresión: a + b1 · spot + b2 · spot del semestre anterior': 'Regression: a + b1 · spot + b2 · previous-half spot',
}

// Tipo de CPD que suele caer en cada banda de consumo anual (orientativo)
const TIPO_BANDA: Record<string, [string, string]> = {
  '2-20 GWh/año': ['Edge', 'Edge'],
  '20-70 GWh/año': ['Empresa', 'Enterprise'],
  '70-150 GWh/año': ['Colocation', 'Colocation'],
  '≥150 GWh/año': ['Hyperscale, campus IA', 'Hyperscale, AI campus'],
}

function RevisionA4({ r }: { r: ResultadoA4 }) {
  const { t, idioma } = useIdioma()
  const nombre = (n: string) => (idioma === 'en' ? (MODELOS_A4_EN[n] ?? n) : n)
  const banda = (b: string) => (idioma === 'en' ? b.replace('/año', '/year') : b)
  const mejorBase = Math.min(...Object.values(r.linea_base.test).map((m) => m.mae))
  const mejora = (1 - r.modelo.test.mae / mejorBase) * 100
  const fr = r.factor_referencia
  const spot = fr.spot_a3_media_2026_2045

  return (
    <section className="tarjeta revision">
      <div>
        <h2>A4 · {t('Precio industrial real de la electricidad', 'Real industrial electricity price')}</h2>
        <p className="ayuda">
          {nombre(r.modelo.nombre)} · {t('Entrenado el', 'Trained on')} {r.fecha_entrenamiento.slice(0, 10)} · {t('semilla', 'seed')} {r.semilla} ·
          proyecto_3_cpd/modelos/a4_precio_industrial.py
        </p>
      </div>

      <div className="kpis kpis-grandes">
        <div>
          <span>{t('Error del modelo en test (MAE)', 'Model test error (MAE)')}</span>
          <b className="bien">{fmt.n(r.modelo.test.mae, 1)} €/MWh</b>
          <small>MAPE {fmt.pct(r.modelo.test.mape_pct, 1)}</small>
        </div>
        <div>
          <span>{t('Mejor línea base', 'Best baseline')}</span>
          <b>{fmt.n(mejorBase, 1)} €/MWh</b>
          <small>{fmt.n(mejora, 0)} % {t('menos error', 'less error')}</small>
        </div>
        <div>
          <span>{t('Factor CPD grande (central)', 'Large data centre factor (central)')}</span>
          <b>×{fmt.n(fr.factor_p50, 2)}</b>
          <small>
            {banda(fr.banda)} · {t('bajo', 'low')} ×{fmt.n(fr.factor_p10, 2)} · {t('alto', 'high')} ×{fmt.n(fr.factor_p90, 2)}
          </small>
        </div>
        <div>
          <span>{t('Spot de A3, media 2026–2045', 'A3 spot, 2026–2045 mean')}</span>
          <b>{fmt.n(spot.p50, 1)} €/MWh</b>
          <small>P10 {fmt.n(spot.p10, 1)} · P90 {fmt.n(spot.p90, 1)}</small>
        </div>
      </div>

      <h3 className="subtitulo">{t('Cómo se valida', 'How it is validated')}</h3>
      <p className="ayuda">
        {t(
          `60/20/20 temporal por semestres: se ajusta con ${r.tramos.train}, se elige el modelo con ${r.tramos.val} y el test (${r.tramos.test}) se mira una sola vez, reajustando con entrenamiento + validación. ${r.n.bandas} bandas de consumo; error en €/MWh.`,
          `Time-ordered 60/20/20 by half-years: fit on ${r.tramos.train}, choose the model on ${r.tramos.val}, and look at the test (${r.tramos.test}) once, refitting on train + validation. ${r.n.bandas} consumption bands; error in €/MWh.`,
        )}
      </p>
      <div className="tabla-scroll">
        <table className="tabla">
          <thead>
            <tr>
              <th>{t('Modelo', 'Model')}</th>
              <th>{t('MAE validación', 'Validation MAE')}</th>
              <th>{t('MAE test', 'Test MAE')}</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(r.comparacion).map(([n, m]) => (
              <tr key={n} className={n === r.modelo.nombre ? 'activo' : ''}>
                <td className={n.startsWith('Base') ? 'tenue' : ''}>
                  {nombre(n)}
                  {n === r.modelo.nombre && ` · ${t('elegido', 'chosen')}`}
                </td>
                <td>{fmt.n(m.val_mae, 1)}</td>
                <td>{fmt.n(m.test_mae, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3 className="subtitulo">{t('Precio que paga cada banda, 2026–2045', 'Price paid by each band, 2026–2045')}</h3>
      <p className="ayuda">
        {t(
          'Precio sin IVA = a + (b1 + b2) · spot, con el spot medio 2026–2045 de cada escenario de A3. «a» es la parte que no depende del mercado: peajes y cargos.',
          'Price excl. VAT = a + (b1 + b2) · spot, with the 2026–2045 mean spot of each A3 scenario. "a" is the part that does not depend on the market: network charges and levies.',
        )}
      </p>
      <div className="tabla-scroll">
        <table className="tabla">
          <thead>
            <tr>
              <th>{t('Banda de consumo', 'Consumption band')}</th>
              <th>{t('Tipo de CPD', 'Data centre type')}</th>
              <th>a (€/MWh)</th>
              <th>b1 + b2</th>
              <th>{t('Precio central', 'Central price')}</th>
              <th>{t('Factor bajo / central / alto', 'Factor low / central / high')}</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(r.por_banda).map(([b, v]) => (
              <tr key={b} className={b === fr.banda ? 'activo' : ''}>
                <td>{banda(b)}</td>
                <td className="tenue">{TIPO_BANDA[b]?.[idioma === 'en' ? 1 : 0] ?? '—'}</td>
                <td>{fmt.n(v.a_eur_mwh, 1)}</td>
                <td>{fmt.n(v.b_spot + (v.b_spot_ant ?? 0), 2)}</td>
                <td>{fmt.n(v.precio_eur_mwh_p50, 1)} €/MWh</td>
                <td>
                  ×{fmt.n(v.factor_p10, 2)} / <b>×{fmt.n(v.factor_p50, 2)}</b> / ×{fmt.n(v.factor_p90, 2)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3 className="subtitulo">{t('Qué tener en cuenta', 'Caveats')}</h3>
      <ul className="lista-revision">
        <li>
          {t(
            'El factor no es fijo: la parte fija pesa más con el spot barato. Por eso el escenario alto tiene el factor más bajo, aunque el precio sea más alto.',
            'The factor is not fixed: the fixed part weighs more when the spot is cheap. That is why the high scenario has the lowest factor even though its price is higher.',
          )}
        </li>
        <li>
          {t(
            'El precio no depende del municipio sino de la banda de consumo. La tabla final lleva el factor de la banda ≥150 GWh; el motor usará el de cada tipo de CPD.',
            'The price depends on the consumption band, not the municipality. The final table holds the ≥150 GWh factor; the engine will use the one for each data centre type.',
          )}
        </li>
        <li>
          {t(
            `Pocos datos: ${r.n.periodos}, y el test son ${r.n.test} semestres por banda. La validación cae en la crisis del gas, por eso su error es mucho mayor.`,
            `Little data: ${r.n.periodos}, and the test is ${r.n.test} half-years per band. Validation falls in the gas crisis, which is why its error is much larger.`,
          )}
        </li>
        <li>
          {t(
            'Supone que peajes, cargos e impuestos siguen como en 2015–2025. El impuesto eléctrico se rebajó varias veces entre 2021 y 2024. El tipo de CPD de cada banda es orientativo.',
            'It assumes network charges, levies and taxes stay as in 2015–2025. The electricity tax was cut several times between 2021 and 2024. The data centre type per band is indicative.',
          )}
        </li>
      </ul>
    </section>
  )
}

export default function RevisionModelos({ r }: { r: ResultadosModelos | null }) {
  const { t } = useIdioma()
  const [elegido, setElegido] = useState<'A1' | 'A3' | 'A4' | null>(null)
  if (r === null) return <div className="esqueleto" style={{ height: 300 }} />
  const disponibles = (['A1', 'A3', 'A4'] as const).filter((id) => r[id])
  if (disponibles.length === 0)
    return (
      <section className="tarjeta">
        <p className="ayuda">
          {t(
            'Todavía no hay modelos entrenados en este equipo. Ejecuta: uv run python -m proyecto_3_cpd.modelos.entrenar',
            'No models trained on this machine yet. Run: uv run python -m proyecto_3_cpd.modelos.entrenar',
          )}
        </p>
      </section>
    )
  const id = elegido && disponibles.includes(elegido) ? elegido : disponibles[0]
  const titulo = {
    A1: t('A1 · Demanda eléctrica', 'A1 · Electricity demand'),
    A3: t('A3 · Escenarios de precio', 'A3 · Price scenarios'),
    A4: t('A4 · Precio industrial', 'A4 · Industrial price'),
  }
  return (
    <>
      <div className="pestanas" role="tablist">
        {disponibles.map((m) => (
          <button key={m} role="tab" aria-selected={m === id} className={m === id ? 'activo' : ''} onClick={() => setElegido(m)}>
            {titulo[m]}
          </button>
        ))}
      </div>
      {id === 'A1' && r.A1 && <RevisionA1 r={r.A1} />}
      {id === 'A3' && r.A3 && <RevisionA3 r={r.A3} />}
      {id === 'A4' && r.A4 && <RevisionA4 r={r.A4} />}
    </>
  )
}
