// Página principal: mapa a pantalla completa con paneles flotantes.
import { lazy, Suspense, useEffect, useState } from 'react'
import { fmt } from '../api'
import { useEstado } from '../estado'
import { useIdioma } from '../idioma'
import { CAPAS_PUNTOS } from '../componentes/capasPuntos'
import { colorCapa, gradienteCss, GRIS_DESCARTADO, rgb } from '../componentes/color'
import { PanelEscenario, PanelFiltros, ParametrosCPD, Seccion, SelectorTipo } from '../componentes/Controles'
import { Buscador, PanelFicha, Ranking } from '../componentes/Resultados'

// El mapa (MapLibre + deck.gl, ~2 MB) se descarga aparte: los paneles salen antes
const Mapa = lazy(() => import('../componentes/Mapa'))

export default function Explorador() {
  const { evaluacion, seleccionado, cargando, filtros } = useEstado()
  const { t } = useIdioma()
  const [capas, setCapas] = useState<string[]>([])
  const [modo3d, setModo3d] = useState(false)
  const [panelAbierto, setPanelAbierto] = useState(true)
  const [derAbierto, setDerAbierto] = useState(true)
  const nFiltros = [
    filtros.presupuesto_max_eur,
    filtros.retorno_max_anios,
    filtros.gasto_mensual_max_eur,
    filtros.min_cualificados_60km,
    filtros.alquiler_max_eur,
    filtros.estres_hidrico_max,
    filtros.ftth_min_pct,
    filtros.latencia_max_ms,
    filtros.poblacion_min,
    filtros.nota_min,
  ].filter((v) => v != null).length + (filtros.ccaa.length || filtros.provincias.length ? 1 : 0)

  // Al elegir un municipio (en el mapa o el buscador) se vuelve a abrir su ficha
  useEffect(() => {
    if (seleccionado) setDerAbierto(true)
  }, [seleccionado])

  const alternar = (c: string) => setCapas((p) => (p.includes(c) ? p.filter((x) => x !== c) : [...p, c]))

  return (
    <div className={`explorador ${panelAbierto ? '' : 'izq-plegado'} ${derAbierto ? '' : 'der-plegado'}`}>
      <Suspense fallback={<div className="mapa-cargando" />}>
        <Mapa capasActivas={capas} modo3d={modo3d} margenIzq={panelAbierto ? 380 : 40} margenDer={derAbierto ? 420 : 60} />
      </Suspense>

      <aside className={`panel panel-izq ${panelAbierto ? '' : 'plegado'}`}>
        <button
          className="plegar"
          onClick={() => setPanelAbierto(!panelAbierto)}
          title={panelAbierto ? t('Ocultar panel', 'Hide panel') : t('Mostrar panel', 'Show panel')}
          aria-expanded={panelAbierto}
        >
          {panelAbierto ? '‹' : '›'}
        </button>
        <div className="panel-scroll">
          <h3 className="titulo-panel">{t('Tipo de centro de datos', 'Data centre type')}</h3>
          <SelectorTipo />
          <Seccion titulo={t('Parámetros del CPD', 'Data centre parameters')}>
            <ParametrosCPD />
          </Seccion>
          <Seccion
            titulo={t('Filtros', 'Filters')}
            abierta={false}
            extra={nFiltros > 0 ? <span className="chip">{nFiltros}</span> : null}
          >
            <PanelFiltros />
          </Seccion>
          <Seccion titulo={t('Escenario futuro', 'Future scenario')} abierta={false}>
            <PanelEscenario />
          </Seccion>
        </div>
      </aside>

      <aside className={`panel panel-der ${derAbierto ? '' : 'plegado'}`}>
        <button
          className="plegar plegar-der"
          onClick={() => setDerAbierto(!derAbierto)}
          title={derAbierto ? t('Ocultar ranking', 'Hide ranking') : t('Mostrar ranking', 'Show ranking')}
          aria-expanded={derAbierto}
        >
          {derAbierto ? '›' : '‹'}
        </button>
        <Buscador />
        <div className="panel-scroll">{seleccionado ? <PanelFicha /> : <Ranking />}</div>
      </aside>

      <div className="leyenda">
        <div className="leyenda-titulo">
          {t('Puntuación de viabilidad', 'Viability score')} {cargando && <span className="punto-carga" />}
        </div>
        <div className="leyenda-barra" style={{ background: gradienteCss() }} />
        <div className="leyenda-escala">
          <span>{t('peor', 'worse')}</span>
          <span>{t('media', 'mean')} {fmt.n(evaluacion?.resumen.puntuacion_media, 1)}</span>
          <span>{t('mejor', 'better')}</span>
        </div>
        {evaluacion?.resumen.modo === 'cumplen' && evaluacion.resumen.cumplen_todo < evaluacion.resumen.evaluados && (
          <div className="leyenda-descartado">
            <span className="muestra" style={{ background: `rgba(${GRIS_DESCARTADO.slice(0, 3).join(',')}, 0.85)` }} />
            {t('No cumple los filtros', "Doesn't meet the filters")}
          </div>
        )}
        <div className="leyenda-capas">
          {CAPAS_PUNTOS.map((c) => (
            <button key={c.nombre} className={capas.includes(c.nombre) ? 'activo' : ''} onClick={() => alternar(c.nombre)}>
              <i style={{ background: rgb(colorCapa(c.nombre, c.color)) }} />
              {t(c.titulo, c.tituloEn)}
            </button>
          ))}
        </div>
        <label className="interruptor">
          <input type="checkbox" checked={modo3d} onChange={(e) => setModo3d(e.target.checked)} />
          <span>{t('Vista 3D: columnas del top 25', '3D view: top 25 columns')}</span>
        </label>
      </div>
    </div>
  )
}
