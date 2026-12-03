// Página principal: mapa a pantalla completa con paneles flotantes.
import { useState } from 'react'
import { fmt } from '../api'
import { useEstado } from '../estado'
import Mapa, { CAPAS_PUNTOS } from '../componentes/Mapa'
import { GRADIENTE_CSS, rgb } from '../componentes/color'
import { PanelEscenario, PanelFiltros, ParametrosCPD, Seccion, SelectorTipo } from '../componentes/Controles'
import { Buscador, PanelFicha, Ranking } from '../componentes/Resultados'

export default function Explorador() {
  const { evaluacion, seleccionado, cargando, filtros } = useEstado()
  const [capas, setCapas] = useState<string[]>([])
  const [modo3d, setModo3d] = useState(false)
  const [panelAbierto, setPanelAbierto] = useState(true)
  const nFiltros = [
    filtros.presupuesto_max_eur,
    filtros.retorno_max_anios,
    filtros.gasto_mensual_max_eur,
    filtros.min_cualificados_60km,
    filtros.alquiler_max_eur,
    filtros.estres_hidrico_max,
    filtros.ftth_min_pct,
    filtros.poblacion_min,
  ].filter((v) => v != null).length + (filtros.ccaa.length || filtros.provincias.length ? 1 : 0)

  const alternar = (c: string) => setCapas((p) => (p.includes(c) ? p.filter((x) => x !== c) : [...p, c]))

  return (
    <div className="explorador">
      <Mapa capasActivas={capas} modo3d={modo3d} />

      <aside className={`panel panel-izq ${panelAbierto ? '' : 'plegado'}`}>
        <button className="plegar" onClick={() => setPanelAbierto(!panelAbierto)} title="Plegar panel">
          {panelAbierto ? '‹' : '›'}
        </button>
        <div className="panel-scroll">
          <h3 className="titulo-panel">Tipo de centro de datos</h3>
          <SelectorTipo />
          <Seccion titulo="Parámetros del CPD">
            <ParametrosCPD />
          </Seccion>
          <Seccion titulo="Filtros" abierta={false} extra={nFiltros > 0 ? <span className="chip">{nFiltros}</span> : null}>
            <PanelFiltros />
          </Seccion>
          <Seccion titulo="Escenario futuro" abierta={false}>
            <PanelEscenario />
          </Seccion>
        </div>
      </aside>

      <aside className="panel panel-der">
        <Buscador />
        <div className="panel-scroll">{seleccionado ? <PanelFicha /> : <Ranking />}</div>
      </aside>

      <div className="leyenda">
        <div className="leyenda-titulo">
          Puntuación de viabilidad {cargando && <span className="punto-carga" />}
        </div>
        <div className="leyenda-barra" style={{ background: GRADIENTE_CSS }} />
        <div className="leyenda-escala">
          <span>peor</span>
          <span>media {fmt.n(evaluacion?.resumen.puntuacion_media, 1)}</span>
          <span>mejor</span>
        </div>
        <div className="leyenda-capas">
          {CAPAS_PUNTOS.map((c) => (
            <button key={c.nombre} className={capas.includes(c.nombre) ? 'activo' : ''} onClick={() => alternar(c.nombre)}>
              <i style={{ background: rgb(c.color) }} />
              {c.titulo}
            </button>
          ))}
        </div>
        <label className="interruptor">
          <input type="checkbox" checked={modo3d} onChange={(e) => setModo3d(e.target.checked)} />
          <span>Vista 3D: columnas del top 25</span>
        </label>
      </div>
    </div>
  )
}
