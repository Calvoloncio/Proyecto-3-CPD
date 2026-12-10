// Panel izquierdo del explorador: tipo de CPD, parámetros, filtros y escenario.
import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { api, DIMENSIONES, fmt } from '../api'
import type { Filtros, MotorModelos } from '../api'
import { ESCENARIO_INICIAL, FILTROS_INICIALES, useEstado } from '../estado'
import { useIdioma, useTraducciones } from '../idioma'
import { COLOR_DIMENSION } from './color'

const ICONO: Record<string, string> = {
  edge: '◇',
  empresa: '▣',
  colocation: '▦',
  hyperscale: '⬢',
  campus_ia: '✦',
}

export function SelectorTipo() {
  const { tipos, tipo, setTipo } = useEstado()
  const tr = useTraducciones()
  if (!tipos) return <div className="esqueleto" style={{ height: 120 }} />
  return (
    <div className="tipos">
      {tipos.tipos.map((p) => (
        <button
          key={p.clave}
          className={`tipo ${p.clave === tipo ? 'activo' : ''}`}
          onClick={() => setTipo(p.clave)}
          title={tr.tipoDescripcion(p)}
        >
          <span className="tipo-icono">{ICONO[p.clave] ?? '■'}</span>
          <span className="tipo-nombre">{tr.tipoNombre(p)}</span>
          <span className="tipo-mw">{fmt.n(p.potencia_ti_mw, 1)} MW</span>
        </button>
      ))}
    </div>
  )
}

export function Seccion({ titulo, children, abierta = true, extra }: { titulo: string; children: ReactNode; abierta?: boolean; extra?: ReactNode }) {
  const [abierto, setAbierto] = useState(abierta)
  return (
    <section className={`seccion ${abierto ? 'abierta' : ''}`}>
      <header onClick={() => setAbierto(!abierto)}>
        <span>{titulo}</span>
        {extra}
        <span className="flecha">{abierto ? '−' : '+'}</span>
      </header>
      <div className="seccion-cuerpo">
        <div>{children}</div>
      </div>
    </section>
  )
}

export function Deslizador({
  etiqueta,
  valor,
  min,
  max,
  paso,
  onChange,
  formato = (v: number) => fmt.n(v, 2),
  ayuda,
}: {
  etiqueta: string
  valor: number
  min: number
  max: number
  paso: number
  onChange: (v: number) => void
  formato?: (v: number) => string
  ayuda?: string
}) {
  const pct = ((valor - min) / (max - min)) * 100
  return (
    <label className="deslizador" title={ayuda}>
      <span className="deslizador-cab">
        <span>{etiqueta}</span>
        <b>{formato(valor)}</b>
      </span>
      <input
        type="range"
        min={min}
        max={max}
        step={paso}
        value={valor}
        style={{ '--pct': `${pct}%` } as React.CSSProperties}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </label>
  )
}

export function ParametrosCPD() {
  const { tipos, tipo, cambios, setCambios, evaluacion } = useEstado()
  const { t } = useIdioma()
  const tr = useTraducciones()
  const base = tipos?.tipos.find((p) => p.clave === tipo)
  const perfil = evaluacion?.perfil.clave === tipo ? evaluacion.perfil : base
  if (!base || !perfil) return null
  const v = <K extends keyof typeof cambios>(k: K, defecto: number) => (cambios[k] as number | undefined) ?? defecto
  const pesos = cambios.pesos ?? base.pesos
  const sumaPesos = Object.values(pesos).reduce((a, b) => a + b, 0) || 1

  return (
    <>
      <p className="descripcion">{tr.tipoDescripcion(base)}</p>
      <div className="mini-kpis">
        <div><b>{fmt.n(perfil.n_racks)}</b><span>racks</span></div>
        <div><b>{fmt.n(perfil.superficie_parcela_m2 / 10000, 1)} ha</b><span>{t('parcela', 'plot')}</span></div>
        <div><b>{fmt.n(perfil.personal)}</b><span>{t('empleos', 'jobs')}</span></div>
        <div><b>Tier {perfil.tier}</b><span>{tr.refrigeracion(perfil.refrigeracion)}</span></div>
      </div>
      <Deslizador
        etiqueta={t('Potencia TI', 'IT power')}
        valor={v('potencia_ti_mw', base.potencia_ti_mw)}
        min={base.rango_mw[0]}
        max={base.rango_mw[1]}
        paso={base.rango_mw[1] > 20 ? 1 : 0.1}
        formato={(x) => `${fmt.n(x, 1)} MW`}
        onChange={(x) => setCambios({ ...cambios, potencia_ti_mw: x })}
      />
      <label className="campo">
        <span>{t('Refrigeración', 'Cooling')}</span>
        <select
          value={cambios.refrigeracion ?? base.refrigeracion}
          onChange={(e) => setCambios({ ...cambios, refrigeracion: e.target.value })}
        >
          {tipos?.refrigeraciones.map((r) => (
            <option key={r.clave} value={r.clave}>
              {tr.refrigeracion(r.clave)} · PUE {r.pue_min}–{r.pue_max} · WUE {r.wue_l_kwh} l/kWh
            </option>
          ))}
        </select>
      </label>
      <div className="fila-botones">
        {[1, 2, 3, 4].map((n) => (
          <button
            key={n}
            className={(cambios.tier ?? base.tier) === n ? 'activo' : ''}
            onClick={() => setCambios({ ...cambios, tier: n })}
          >
            Tier {n}
          </button>
        ))}
      </div>
      <Deslizador
        etiqueta={t('Renovable contratada (PPA)', 'Contracted renewables (PPA)')}
        valor={v('pct_renovable_objetivo', base.pct_renovable_objetivo)}
        min={0}
        max={100}
        paso={5}
        formato={(x) => fmt.pct(x)}
        onChange={(x) => setCambios({ ...cambios, pct_renovable_objetivo: x })}
      />
      <Deslizador
        etiqueta={t('Precio de venta', 'Selling price')}
        valor={v('ingreso_eur_kw_mes', base.ingreso_eur_kw_mes)}
        min={50}
        max={400}
        paso={5}
        formato={(x) => `${fmt.n(x)} ${t('€/kW·mes', '€/kW·month')}`}
        onChange={(x) => setCambios({ ...cambios, ingreso_eur_kw_mes: x })}
      />
      <Deslizador
        etiqueta={t('Ocupación', 'Occupancy')}
        valor={v('ocupacion', base.ocupacion)}
        min={0.3}
        max={1}
        paso={0.05}
        formato={(x) => fmt.pct(x * 100)}
        onChange={(x) => setCambios({ ...cambios, ocupacion: x })}
      />
      <Seccion titulo={t('Pesos de la puntuación', 'Score weights')} abierta={false}>
        <p className="ayuda">
          {t(
            'Cuánto importa cada dimensión para este tipo de CPD. Se normalizan para sumar 100 %.',
            'How much each dimension matters for this data centre type. They are normalised to add up to 100 %.',
          )}
        </p>
        {DIMENSIONES.map((d) => (
          <Deslizador
            key={d}
            etiqueta={tr.dimension(d)}
            valor={pesos[d] ?? 0}
            min={0}
            max={0.5}
            paso={0.01}
            formato={(x) => fmt.pct((x / sumaPesos) * 100)}
            onChange={(x) => setCambios({ ...cambios, pesos: { ...pesos, [d]: x } })}
          />
        ))}
        <div className="barra-pesos">
          {DIMENSIONES.map((d) => (
            <span key={d} style={{ flex: pesos[d] ?? 0, background: COLOR_DIMENSION[d] }} title={tr.dimension(d)} />
          ))}
        </div>
      </Seccion>
      {Object.keys(cambios).length > 0 && (
        <button className="enlace" onClick={() => setCambios({})}>
          {t('Volver a los valores de', 'Reset to the defaults for')} {tr.tipoNombre(base)}
        </button>
      )}
    </>
  )
}

function CampoNumero({
  etiqueta,
  valor,
  onChange,
  sufijo,
  escala = 1,
}: {
  etiqueta: string
  valor: number | null | undefined
  onChange: (v: number | null) => void
  sufijo: string
  escala?: number
}) {
  const { t } = useIdioma()
  return (
    <label className="campo campo-numero">
      <span>{etiqueta}</span>
      <div>
        <input
          type="number"
          placeholder={t('sin límite', 'no limit')}
          value={valor == null ? '' : valor / escala}
          min={0}
          onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value) * escala)}
        />
        <em>{sufijo}</em>
      </div>
    </label>
  )
}

export function PanelFiltros() {
  const { filtros, setFiltros } = useEstado()
  const { t } = useIdioma()
  const [territorios, setTerritorios] = useState<Awaited<ReturnType<typeof api.territorios>> | null>(null)
  useEffect(() => {
    api.territorios().then(setTerritorios).catch(console.error)
  }, [])
  const f = <K extends keyof Filtros>(k: K, v: Filtros[K]) => setFiltros({ ...filtros, [k]: v })
  const provincias = territorios?.provincias.filter((p) => !filtros.ccaa.length || filtros.ccaa.includes(p.ccaa_code)) ?? []

  return (
    <>
      <label className="campo">
        <span>{t('Comunidad autónoma', 'Autonomous community')}</span>
        <select value={filtros.ccaa[0] ?? ''} onChange={(e) => setFiltros({ ...filtros, ccaa: e.target.value ? [e.target.value] : [], provincias: [] })}>
          <option value="">{t('Toda España', 'All of Spain')}</option>
          {territorios?.ccaa.map((c) => (
            <option key={c.ccaa_code} value={c.ccaa_code}>{c.ccaa_name}</option>
          ))}
        </select>
      </label>
      <label className="campo">
        <span>{t('Provincia', 'Province')}</span>
        <select value={filtros.provincias[0] ?? ''} onChange={(e) => f('provincias', e.target.value ? [e.target.value] : [])}>
          <option value="">{t('Todas', 'All')}</option>
          {provincias.map((p) => (
            <option key={p.prov_code} value={p.prov_code}>{p.prov_name}</option>
          ))}
        </select>
      </label>
      <label className="interruptor">
        <input type="checkbox" checked={filtros.exigir_capacidad_red} onChange={(e) => f('exigir_capacidad_red', e.target.checked)} />
        <span>{t('Exigir capacidad libre en la red eléctrica (≤50 km)', 'Require free grid capacity (≤50 km)')}</span>
      </label>
      <CampoNumero etiqueta={t('Nota mínima', 'Minimum score')} valor={filtros.nota_min} sufijo="/ 100" onChange={(v) => f('nota_min', v)} />
      <CampoNumero etiqueta={t('Presupuesto máximo', 'Maximum budget')} valor={filtros.presupuesto_max_eur} escala={1e6} sufijo="M€" onChange={(v) => f('presupuesto_max_eur', v)} />
      <CampoNumero etiqueta={t('Gasto mensual máximo', 'Maximum monthly cost')} valor={filtros.gasto_mensual_max_eur} escala={1e3} sufijo={t('k€/mes', 'k€/month')} onChange={(v) => f('gasto_mensual_max_eur', v)} />
      <CampoNumero etiqueta={t('Retorno máximo', 'Maximum payback')} valor={filtros.retorno_max_anios} sufijo={t('años', 'years')} onChange={(v) => f('retorno_max_anios', v)} />
      <CampoNumero etiqueta={t('Talento mínimo a 60 km', 'Minimum talent within 60 km')} valor={filtros.min_cualificados_60km} escala={1e3} sufijo={t('mil ocupados cualif.', 'k skilled workers')} onChange={(v) => f('min_cualificados_60km', v)} />
      <CampoNumero etiqueta={t('Alquiler máximo (vivienda)', 'Maximum housing rent')} valor={filtros.alquiler_max_eur} sufijo={t('€/mes', '€/month')} onChange={(v) => f('alquiler_max_eur', v)} />
      <CampoNumero etiqueta={t('Fibra FTTH mínima', 'Minimum FTTH fibre')} valor={filtros.ftth_min_pct} sufijo="%" onChange={(v) => f('ftth_min_pct', v)} />
      <CampoNumero etiqueta={t('Latencia máxima al IXP (ida y vuelta)', 'Maximum round-trip latency to IXP')} valor={filtros.latencia_max_ms} sufijo="ms" onChange={(v) => f('latencia_max_ms', v)} />
      <CampoNumero etiqueta={t('Estrés hídrico máximo', 'Maximum water stress')} valor={filtros.estres_hidrico_max} sufijo="(0–5)" onChange={(v) => f('estres_hidrico_max', v)} />
      <CampoNumero etiqueta={t('Población mínima', 'Minimum population')} valor={filtros.poblacion_min} sufijo={t('hab.', 'inhab.')} onChange={(v) => f('poblacion_min', v)} />
      <button className="enlace" onClick={() => setFiltros(FILTROS_INICIALES)}>{t('Quitar filtros', 'Clear filters')}</button>
    </>
  )
}

export function PanelEscenario() {
  const { escenario, setEscenario } = useEstado()
  const { t } = useIdioma()
  const [motor, setMotor] = useState<MotorModelos | null>(null)
  useEffect(() => {
    api.motor().then(setMotor).catch(() => setMotor(null))
  }, [])
  const precio = motor?.precio
  const clima = motor?.clima
  const cerca = (a: number, b: number) => Math.abs(a - b) < 0.01
  return (
    <>
      <label className="interruptor">
        <input
          type="checkbox"
          checked={escenario.usar_modelos}
          onChange={(e) => setEscenario({ ...escenario, usar_modelos: e.target.checked })}
        />
        {t('Usar los modelos del grupo', 'Use the group models')}
      </label>
      <p className="ayuda">
        {escenario.usar_modelos
          ? t(
              'PUE de B3, luz de A3 × A4, alquiler de C1 y sequía de B1. Apágalo para ver el motor base.',
              'PUE from B3, electricity from A3 × A4, rent from C1 and drought from B1. Turn it off to see the base engine.',
            )
          : t('Motor base: fórmulas y últimos datos publicados.', 'Base engine: formulas and latest published data.')}
      </p>
      {precio && (
        <>
          <span className="etiqueta-mini">{t('Escenarios de precio (A3)', 'Price scenarios (A3)')}</span>
          <div className="fila-botones">
            {(
              [
                ['bajo', t('Bajo', 'Low'), precio.bajo],
                ['medio', t('Medio', 'Central'), precio.medio],
                ['alto', t('Alto', 'High'), precio.alto],
              ] as const
            ).map(([k, nombre, f]) => (
              <button
                key={k}
                className={cerca(escenario.factor_precio_luz, f) ? 'activo' : ''}
                title={`× ${fmt.n(f, 2)}`}
                onClick={() => setEscenario({ ...escenario, factor_precio_luz: f })}
              >
                {nombre}
              </button>
            ))}
          </div>
        </>
      )}
      {clima && (
        <>
          <span className="etiqueta-mini">{t('Clima (B3)', 'Climate (B3)')}</span>
          <div className="fila-botones">
            {(
              [
                ['hoy', t('Hoy', 'Today'), 0],
                ['vida', '2026–2040', clima.vida_util],
                ['2050', '2050', clima.anio_2050],
              ] as const
            ).map(([k, nombre, c]) => (
              <button
                key={k}
                className={cerca(escenario.incremento_temp_c, c) ? 'activo' : ''}
                title={`+${fmt.n(c, 2)} °C`}
                onClick={() => setEscenario({ ...escenario, incremento_temp_c: c })}
              >
                {nombre}
              </button>
            ))}
          </div>
        </>
      )}
      <Deslizador
        etiqueta={t('Precio de la luz', 'Electricity price')}
        valor={escenario.factor_precio_luz}
        min={0.5}
        max={2.5}
        paso={0.05}
        formato={(x) => `${x >= 1 ? '+' : ''}${fmt.n((x - 1) * 100)} %`}
        onChange={(x) => setEscenario({ ...escenario, factor_precio_luz: x })}
      />
      <Deslizador
        etiqueta={t('Calentamiento', 'Warming')}
        valor={escenario.incremento_temp_c}
        min={0}
        max={4}
        paso={0.1}
        formato={(x) => `+${fmt.n(x, 1)} °C`}
        ayuda={t(
          'Cada °C quita ~12 días de free cooling y añade ~4 días por encima de 35 °C',
          'Each °C removes ~12 free-cooling days and adds ~4 days above 35 °C',
        )}
        onChange={(x) => setEscenario({ ...escenario, incremento_temp_c: x })}
      />
      <button className="enlace" onClick={() => setEscenario(ESCENARIO_INICIAL)}>{t('Escenario actual', 'Current scenario')}</button>
    </>
  )
}
