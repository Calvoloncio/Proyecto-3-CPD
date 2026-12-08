// Revisión detallada de los modelos del plan ya entrenados (A1, A3): métricas,
// comparación con la línea base, resultados por comunidad y backtest.
import { useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmt } from '../api'
import type { ResultadoA1, ResultadoA3, ResultadosModelos } from '../api'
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
          <b>{fmt.pct(r.por_ccaa[ESPANA]?.mape_test, 2)}</b>
          <small>
            {t('ingenuo', 'naive')} {fmt.pct(r.por_ccaa[ESPANA]?.mape_test_ingenuo, 2)} · {tr.modelo(nombreCorto[r.por_ccaa[ESPANA]?.modelo ?? ''])}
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
          {tr.modelo(r.modelo)} · {t('Entrenado el', 'Trained on')} {r.fecha_entrenamiento} · {t('semilla', 'seed')} {r.semilla} · notebooks/A3_precio.ipynb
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

export default function RevisionModelos({ r }: { r: ResultadosModelos | null }) {
  const { t } = useIdioma()
  if (r === null) return <div className="esqueleto" style={{ height: 300 }} />
  if (!r.A1 && !r.A3)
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
  return (
    <>
      {r.A1 && <RevisionA1 r={r.A1} />}
      {r.A3 && <RevisionA3 r={r.A3} />}
    </>
  )
}
