// Panel izquierdo del explorador: tipo de CPD, parámetros, filtros y escenario.
import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { api, DIMENSIONES, fmt, NOMBRE_DIMENSION } from '../api'
import type { Filtros } from '../api'
import { ESCENARIO_INICIAL, FILTROS_INICIALES, useEstado } from '../estado'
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
  if (!tipos) return <div className="esqueleto" style={{ height: 120 }} />
  return (
    <div className="tipos">
      {tipos.tipos.map((p) => (
        <button
          key={p.clave}
          className={`tipo ${p.clave === tipo ? 'activo' : ''}`}
          onClick={() => setTipo(p.clave)}
          title={p.descripcion}
        >
          <span className="tipo-icono">{ICONO[p.clave] ?? '■'}</span>
          <span className="tipo-nombre">{p.nombre}</span>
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
  const base = tipos?.tipos.find((p) => p.clave === tipo)
  const perfil = evaluacion?.perfil.clave === tipo ? evaluacion.perfil : base
  if (!base || !perfil) return null
  const v = <K extends keyof typeof cambios>(k: K, defecto: number) => (cambios[k] as number | undefined) ?? defecto
  const pesos = cambios.pesos ?? base.pesos
  const sumaPesos = Object.values(pesos).reduce((a, b) => a + b, 0) || 1

  return (
    <>
      <p className="descripcion">{base.descripcion}</p>
      <div className="mini-kpis">
        <div><b>{fmt.n(perfil.n_racks)}</b><span>racks</span></div>
        <div><b>{fmt.n(perfil.superficie_parcela_m2 / 10000, 1)} ha</b><span>parcela</span></div>
        <div><b>{fmt.n(perfil.personal)}</b><span>empleos</span></div>
        <div><b>Tier {perfil.tier}</b><span>{perfil.refrigeracion}</span></div>
      </div>
      <Deslizador
        etiqueta="Potencia TI"
        valor={v('potencia_ti_mw', base.potencia_ti_mw)}
        min={base.rango_mw[0]}
        max={base.rango_mw[1]}
        paso={base.rango_mw[1] > 20 ? 1 : 0.1}
        formato={(x) => `${fmt.n(x, 1)} MW`}
        onChange={(x) => setCambios({ ...cambios, potencia_ti_mw: x })}
      />
      <label className="campo">
        <span>Refrigeración</span>
        <select
          value={cambios.refrigeracion ?? base.refrigeracion}
          onChange={(e) => setCambios({ ...cambios, refrigeracion: e.target.value })}
        >
          {tipos?.refrigeraciones.map((r) => (
            <option key={r.clave} value={r.clave}>
              {r.clave} · PUE {r.pue_min}–{r.pue_max} · WUE {r.wue_l_kwh} l/kWh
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
        etiqueta="Renovable contratada (PPA)"
        valor={v('pct_renovable_objetivo', base.pct_renovable_objetivo)}
        min={0}
        max={100}
        paso={5}
        formato={(x) => fmt.pct(x)}
        onChange={(x) => setCambios({ ...cambios, pct_renovable_objetivo: x })}
      />
      <Deslizador
        etiqueta="Precio de venta"
        valor={v('ingreso_eur_kw_mes', base.ingreso_eur_kw_mes)}
        min={50}
        max={400}
        paso={5}
        formato={(x) => `${fmt.n(x)} €/kW·mes`}
        onChange={(x) => setCambios({ ...cambios, ingreso_eur_kw_mes: x })}
      />
      <Deslizador
        etiqueta="Ocupación"
        valor={v('ocupacion', base.ocupacion)}
        min={0.3}
        max={1}
        paso={0.05}
        formato={(x) => fmt.pct(x * 100)}
        onChange={(x) => setCambios({ ...cambios, ocupacion: x })}
      />
      <Seccion titulo="Pesos de la puntuación" abierta={false}>
        <p className="ayuda">Cuánto importa cada dimensión para este tipo de CPD. Se normalizan para sumar 100 %.</p>
        {DIMENSIONES.map((d) => (
          <Deslizador
            key={d}
            etiqueta={NOMBRE_DIMENSION[d]}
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
            <span key={d} style={{ flex: pesos[d] ?? 0, background: COLOR_DIMENSION[d] }} title={NOMBRE_DIMENSION[d]} />
          ))}
        </div>
      </Seccion>
      {Object.keys(cambios).length > 0 && (
        <button className="enlace" onClick={() => setCambios({})}>
          Volver a los valores de {base.nombre}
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
  return (
    <label className="campo campo-numero">
      <span>{etiqueta}</span>
      <div>
        <input
          type="number"
          placeholder="sin límite"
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
  const [territorios, setTerritorios] = useState<Awaited<ReturnType<typeof api.territorios>> | null>(null)
  useEffect(() => {
    api.territorios().then(setTerritorios).catch(console.error)
  }, [])
  const f = <K extends keyof Filtros>(k: K, v: Filtros[K]) => setFiltros({ ...filtros, [k]: v })
  const provincias = territorios?.provincias.filter((p) => !filtros.ccaa.length || filtros.ccaa.includes(p.ccaa_code)) ?? []

  return (
    <>
      <label className="campo">
        <span>Comunidad autónoma</span>
        <select value={filtros.ccaa[0] ?? ''} onChange={(e) => setFiltros({ ...filtros, ccaa: e.target.value ? [e.target.value] : [], provincias: [] })}>
          <option value="">Toda España</option>
          {territorios?.ccaa.map((c) => (
            <option key={c.ccaa_code} value={c.ccaa_code}>{c.ccaa_name}</option>
          ))}
        </select>
      </label>
      <label className="campo">
        <span>Provincia</span>
        <select value={filtros.provincias[0] ?? ''} onChange={(e) => f('provincias', e.target.value ? [e.target.value] : [])}>
          <option value="">Todas</option>
          {provincias.map((p) => (
            <option key={p.prov_code} value={p.prov_code}>{p.prov_name}</option>
          ))}
        </select>
      </label>
      <label className="interruptor">
        <input type="checkbox" checked={filtros.exigir_capacidad_red} onChange={(e) => f('exigir_capacidad_red', e.target.checked)} />
        <span>Exigir capacidad libre en la red eléctrica (≤50 km)</span>
      </label>
      <CampoNumero etiqueta="Presupuesto máximo" valor={filtros.presupuesto_max_eur} escala={1e6} sufijo="M€" onChange={(v) => f('presupuesto_max_eur', v)} />
      <CampoNumero etiqueta="Gasto mensual máximo" valor={filtros.gasto_mensual_max_eur} escala={1e3} sufijo="k€/mes" onChange={(v) => f('gasto_mensual_max_eur', v)} />
      <CampoNumero etiqueta="Retorno máximo" valor={filtros.retorno_max_anios} sufijo="años" onChange={(v) => f('retorno_max_anios', v)} />
      <CampoNumero etiqueta="Talento mínimo a 60 km" valor={filtros.min_cualificados_60km} escala={1e3} sufijo="mil ocupados cualif." onChange={(v) => f('min_cualificados_60km', v)} />
      <CampoNumero etiqueta="Alquiler máximo (vivienda)" valor={filtros.alquiler_max_eur} sufijo="€/mes" onChange={(v) => f('alquiler_max_eur', v)} />
      <CampoNumero etiqueta="Fibra FTTH mínima" valor={filtros.ftth_min_pct} sufijo="%" onChange={(v) => f('ftth_min_pct', v)} />
      <CampoNumero etiqueta="Estrés hídrico máximo" valor={filtros.estres_hidrico_max} sufijo="(0–5)" onChange={(v) => f('estres_hidrico_max', v)} />
      <CampoNumero etiqueta="Población mínima" valor={filtros.poblacion_min} sufijo="hab." onChange={(v) => f('poblacion_min', v)} />
      <button className="enlace" onClick={() => setFiltros(FILTROS_INICIALES)}>Quitar filtros</button>
    </>
  )
}

export function PanelEscenario() {
  const { escenario, setEscenario } = useEstado()
  return (
    <>
      <Deslizador
        etiqueta="Precio de la luz"
        valor={escenario.factor_precio_luz}
        min={0.5}
        max={2.5}
        paso={0.05}
        formato={(x) => `${x >= 1 ? '+' : ''}${fmt.n((x - 1) * 100)} %`}
        onChange={(x) => setEscenario({ ...escenario, factor_precio_luz: x })}
      />
      <Deslizador
        etiqueta="Calentamiento"
        valor={escenario.incremento_temp_c}
        min={0}
        max={4}
        paso={0.5}
        formato={(x) => `+${fmt.n(x, 1)} °C`}
        ayuda="Cada °C quita ~12 días de free cooling y añade ~4 días por encima de 35 °C"
        onChange={(x) => setEscenario({ ...escenario, incremento_temp_c: x })}
      />
      <button className="enlace" onClick={() => setEscenario(ESCENARIO_INICIAL)}>Escenario actual</button>
    </>
  )
}
