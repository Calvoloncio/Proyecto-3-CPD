// Pestaña «Modelos» de la ficha: qué cambia cada modelo del grupo en este municipio.
// La API calcula el motor base y el motor con modelos con el mismo escenario.
import { fmt } from '../api'
import type { AporteModelos as Aporte } from '../api'
import { useIdioma, useTraducciones } from '../idioma'

type Sentido = 'menos' | 'mas'

export default function AporteModelos({ a, tipo }: { a: Aporte; tipo: string }) {
  const { t } = useIdioma()
  const tr = useTraducciones()

  // Etiqueta, unidad, decimales y qué es mejor (menos o más)
  const FILAS: Record<string, [string, string, number, Sentido]> = {
    pue: [t('PUE', 'PUE'), '', 3, 'menos'],
    precio_luz_eur_mwh: [t('Precio de la luz', 'Electricity price'), '€/MWh', 1, 'menos'],
    alquiler_mensual_eur: [t('Alquiler de vivienda', 'Housing rent'), t('€/mes', '€/month'), 0, 'menos'],
    riesgo_sequia_score: [t('Riesgo de sequía', 'Drought risk'), '(0–5)', 2, 'menos'],
    opex_mensual_eur: [t('Gasto mensual', 'Monthly cost'), '€', 0, 'menos'],
    van_eur: [t('VAN', 'NPV'), '€', 0, 'mas'],
    retorno_anios: [t('Retorno', 'Payback'), t('años', 'years'), 1, 'menos'],
    puntuacion: [t('Puntuación', 'Score'), '/100', 1, 'mas'],
  }
  const valor = (clave: string, v: number | null) => {
    if (v == null) return '—'
    const [, u, d] = FILAS[clave] ?? ['', '', 2]
    return u === '€' ? fmt.eur(v) : `${fmt.n(v, d)}${u && u !== '€' ? ` ${u}` : ''}`
  }

  const NIVEL: Record<string, string> = { bajo: t('bajo', 'low'), medio: t('medio', 'medium'), alto: t('alto', 'high') }
  const RECOMENDACION: Record<string, string> = {
    'evaporativa viable': t('la refrigeración evaporativa es viable', 'evaporative cooling is viable'),
    'evaporativa con reserva o reutilización': t(
      'evaporativa, pero con reserva o agua reutilizada',
      'evaporative, but with storage or reused water',
    ),
    'evitar evaporativa (aire o circuito cerrado)': t(
      'mejor evitar la evaporativa (aire o circuito cerrado)',
      'better avoid evaporative cooling (air or closed loop)',
    ),
  }

  const d6 = a.d6
  // Rango de la barra del VAN: de P10 a P90 con margen; el 0 marca la frontera
  const escala = d6
    ? (() => {
        const lo = Math.min(d6.van_p10_eur, 0)
        const hi = Math.max(d6.van_p90_eur, 0)
        const pos = (v: number) => ((v - lo) / Math.max(hi - lo, 1)) * 100
        return { pos }
      })()
    : null

  return (
    <>
      {!a.activos && (
        <div className="aviso">
          {t(
            'Los modelos están apagados: el ranking y la ficha usan el motor base. Esta tabla enseña lo que cambiaría al activarlos.',
            'The models are off: the ranking and the card use the base engine. This table shows what would change if you turn them on.',
          )}
        </div>
      )}
      <h3 className="sub">{t('Motor base frente a motor con modelos', 'Base engine vs engine with models')}</h3>
      <table className="tabla-aporte">
        <thead>
          <tr>
            <th>{t('Dato', 'Value')}</th>
            <th>{t('Sin modelos', 'Without')}</th>
            <th>{t('Con modelos', 'With models')}</th>
          </tr>
        </thead>
        <tbody>
          {a.comparacion.map((f) => {
            const [nombre, , , sentido] = FILAS[f.clave] ?? [f.clave, '', 2, 'menos']
            const cambia = f.base != null && f.con_modelos != null && Math.abs(f.con_modelos - f.base) > 1e-9
            const mejor =
              cambia && f.base != null && f.con_modelos != null
                ? sentido === 'menos'
                  ? f.con_modelos < f.base
                  : f.con_modelos > f.base
                : null
            return (
              <tr key={f.clave}>
                <td>
                  {nombre}
                  <span className="chip-modelo">{f.modelo}</span>
                </td>
                <td>{valor(f.clave, f.base)}</td>
                <td className={mejor == null ? '' : mejor ? 'cambio-bien' : 'cambio-mal'}>{valor(f.clave, f.con_modelos)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      {a.alquiler_nivel === 'modelo C1' && a.c1 && (
        <p className="ayuda">
          {t(
            'Este municipio no tiene alquiler publicado: el motor base usaba la mediana de la provincia y C1 lo estima',
            'This municipality has no published rent: the base engine used the provincial median and C1 estimates it',
          )}{' '}
          (±{fmt.n((a.c1.error_log_sd ?? 0) * 100, 0)} %).
        </p>
      )}

      {d6 && escala && (
        <div className="aporte">
          <h4>
            {t('Riesgo de la inversión', 'Investment risk')} <span className="chip-modelo">D6</span>
          </h4>
          <p>
            {t('10.000 simulaciones del VAN con la luz, el PUE, la ocupación y el CAPEX inciertos.', '10,000 NPV simulations with uncertain electricity, PUE, occupancy and CAPEX.')}{' '}
            {t('Probabilidad de ganar dinero', 'Probability of making money')}: <b>{fmt.pct(d6.prob_van_positivo * 100, 0)}</b>
          </p>
          <div className="rango-van" title="P10 – P90">
            <span style={{ left: `${escala.pos(d6.van_p10_eur)}%`, width: `${escala.pos(d6.van_p90_eur) - escala.pos(d6.van_p10_eur)}%` }} />
            <b style={{ left: `${escala.pos(0)}%` }} />
            <i style={{ left: `${escala.pos(d6.van_p50_eur)}%` }} />
          </div>
          <p>
            P10 {fmt.eur(d6.van_p10_eur)} · <b>P50 {fmt.eur(d6.van_p50_eur)}</b> · P90 {fmt.eur(d6.van_p90_eur)} · {t('retorno', 'payback')}{' '}
            {fmt.anios(d6.anios_retorno)}
          </p>
          {!d6.aplica && (
            <p className="ayuda">
              {t(
                `D6 está simulado para un CPD hyperscale; para «${tipo}» es orientativo.`,
                `D6 is simulated for a hyperscale data centre; for “${tipo}” it is only indicative.`,
              )}
            </p>
          )}
        </div>
      )}

      {a.e1 && (
        <div className="aporte">
          <h4>
            {t('Parecido con los sitios con CPD', 'Similarity to data centre sites')} <span className="chip-modelo">E1</span>
          </h4>
          <p>
            <b>{fmt.n(a.e1.prob_cpd_pu * 100, 0)} / 100</b> · {t('puesto', 'rank')} {fmt.n(a.e1.puesto)} {t('de', 'of')} {fmt.n(a.e1.de)} ·{' '}
            {t('CPD que ya hay', 'existing data centres')}: {a.e1.n_cpd_existentes}
          </p>
          <p>
            {t('Lo que más le acerca', 'What brings it closer')}:{' '}
            {a.e1.razones.filter((r) => r.shap > 0).map((r) => tr.variable(r.variable, r.etiqueta)).join(', ') || '—'}
          </p>
          <p className="ayuda">
            {t(
              'Segunda opinión: no cambia la nota. Si la nota es alta y el parecido bajo, es un sitio nuevo que el mercado aún no ha elegido.',
              'Second opinion: it does not change the score. A high score with low similarity is a new site the market has not chosen yet.',
            )}
          </p>
        </div>
      )}

      {a.b1 && (
        <div className="aporte">
          <h4>
            {t('Agua y sequía', 'Water and drought')} <span className="chip-modelo">B1</span>
          </h4>
          <p>
            {t('Cuenca', 'Basin')} <b>{a.b1.cuenca}</b>
            {a.b1.pct_llenado_ultimo != null && <> · {t('embalses al', 'reservoirs at')} {fmt.pct(a.b1.pct_llenado_ultimo, 0)}</>} ·{' '}
            {t('prob. de bajar del 40 % en 12 meses', 'prob. of falling below 40 % within 12 months')}: <b>{fmt.pct(a.b1.prob_sequia * 100, 0)}</b>
          </p>
          <p>
            {t('Riesgo hídrico', 'Water risk')} {fmt.n(a.b1.riesgo_hidrico, 0)}/100 ({NIVEL[a.b1.nivel] ?? a.b1.nivel}):{' '}
            {RECOMENDACION[a.b1.recomendacion] ?? a.b1.recomendacion}.
          </p>
        </div>
      )}

      {a.b3 && (
        <div className="aporte">
          <h4>
            {t('Clima y eficiencia', 'Climate and efficiency')} <span className="chip-modelo">B3</span>
          </h4>
          <p>
            {t('PUE con refrigeración por aire', 'PUE with air cooling')}: {t('hoy', 'today')} {fmt.n(a.b3.pue_aire_actual, 3)} → 2026–2040{' '}
            <b>{fmt.n(a.b3.pue_aire_vida_util, 3)}</b> → 2050 {fmt.n(a.b3.pue_aire_2050, 3)}
          </p>
          <p>
            {t('Calentamiento previsto', 'Projected warming')} +{fmt.n(a.b3.calentamiento_c, 2)} °C · {fmt.n(a.b3.dias_free_cooling)}{' '}
            {t('días de free cooling al año', 'free-cooling days a year')}
          </p>
        </div>
      )}

      {a.c1 && (
        <div className="aporte">
          <h4>
            {t('Alquiler para la plantilla', 'Rent for the staff')} <span className="chip-modelo">C1</span>
          </h4>
          <p>
            <b>{fmt.n(a.c1.alquiler_eur_m2, 2)} €/m²</b> ·{' '}
            {a.c1.es_real
              ? t('dato real del Mitma', 'actual Mitma data')
              : `${t('estimado por el modelo', 'estimated by the model')} (±${fmt.n((a.c1.error_log_sd ?? 0) * 100, 0)} %)`}
          </p>
        </div>
      )}

      {a.a1 && (
        <div className="aporte">
          <h4>
            {t('Demanda eléctrica de la comunidad', 'Regional electricity demand')} <span className="chip-modelo">A1</span>
          </h4>
          <p>
            {a.a1.ccaa}: {fmt.n(a.a1.demanda_inicio_twh, 1)} TWh ({a.a1.anio_inicio}) → <b>{fmt.n(a.a1.demanda_fin_twh, 1)} TWh</b> ({a.a1.anio_fin}),{' '}
            {a.a1.crecimiento_pct >= 0 ? '+' : ''}
            {fmt.n(a.a1.crecimiento_pct, 1)} %
          </p>
          <p className="ayuda">
            {t(
              'Contexto: un CPD grande añade consumo a una red cuya demanda ya está prevista.',
              'Context: a large data centre adds load to a grid whose demand is already forecast.',
            )}
          </p>
        </div>
      )}
    </>
  )
}
