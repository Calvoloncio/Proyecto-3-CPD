// Mapa real de España: polígonos de los 8.131 municipios (IGN/CNIG) sobre MapLibre,
// con las capas de deck.gl encima.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import MapGL, { NavigationControl, useControl } from 'react-map-gl/maplibre'
import type { MapRef } from 'react-map-gl/maplibre'
import { MapboxOverlay } from '@deck.gl/mapbox'
import type { MapboxOverlayProps } from '@deck.gl/mapbox'
import { ArcLayer, ColumnLayer, GeoJsonLayer, ScatterplotLayer, TextLayer } from '@deck.gl/layers'
import type { Layer, PickingInfo } from '@deck.gl/core'
import 'maplibre-gl/dist/maplibre-gl.css'
import { setWorkerUrl } from 'maplibre-gl'
// Vite empaqueta el worker de MapLibre (con sus imports) y nos da su URL final
import urlWorker from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { api, fmt } from '../api'
import type { Capa, FilaRanking, Movilidad, PuntoCapa } from '../api'
import { useEstado } from '../estado'
import { rampa } from './color'
import type { RGB } from './color'

// Mapa base sin etiquetas: los nombres de las ciudades se pintan con deck.gl por
// encima de los municipios, así se leen sobre el color.
setWorkerUrl(urlWorker)

const ESTILO = 'https://basemaps.cartocdn.com/gl/dark-matter-nolabels-gl-style/style.json'
const VISTA_PENINSULA = { longitude: -3.6, latitude: 40.1, zoom: 5.35, pitch: 0, bearing: 0 }
const VISTA_CANARIAS = { longitude: -15.7, latitude: 28.4, zoom: 6.8, pitch: 0, bearing: 0 }

// Capas de puntos opcionales: color y tamaño de cada una
export const CAPAS_PUNTOS: {
  nombre: string
  titulo: string
  color: RGB
  radio: (p: PuntoCapa) => number
  texto: (p: PuntoCapa) => string
}[] = [
  {
    nombre: 'nudos_ree',
    titulo: 'Nudos REE con capacidad',
    color: [250, 204, 21],
    radio: (p) => 2 + Math.sqrt(Number(p.disponible_demanda_rdd_mw) || 0) / 6,
    texto: (p) => `Nudo ${p.nudo} (${p.tension_kv} kV)\n${fmt.n(Number(p.disponible_demanda_rdd_mw))} MW libres para demanda`,
  },
  {
    nombre: 'cpd_existentes',
    titulo: 'CPD existentes',
    color: [56, 189, 248],
    radio: () => 5,
    texto: (p) => `${p.nombre}\n${p.operador ?? ''} · ${p.ciudad ?? ''}`,
  },
  {
    nombre: 'ixp',
    titulo: 'Puntos neutros (IXP)',
    color: [167, 139, 250],
    radio: (p) => 5 + Math.sqrt(Number(p.n_redes) || 0) / 2,
    texto: (p) => `${p.nombre} · ${p.ciudad}\n${p.n_redes ?? '?'} redes conectadas`,
  },
  {
    nombre: 'cables_submarinos',
    titulo: 'Amarres de cables submarinos',
    color: [45, 212, 191],
    radio: () => 5,
    texto: (p) => `Cable submarino\n${p.nombre}`,
  },
  {
    nombre: 'subestaciones',
    titulo: 'Subestaciones ≥220 kV',
    color: [251, 146, 60],
    radio: (p) => (Number(p.tension_max_kv) >= 400 ? 3.5 : 2.2),
    texto: (p) => `${p.nombre ?? 'Subestación'}\n${p.tension_max_kv} kV`,
  },
  {
    nombre: 'renovables',
    titulo: 'Centrales renovables',
    color: [74, 222, 128],
    radio: (p) => 1.5 + Math.sqrt(Number(p.potencia_mw) || 1) / 4,
    texto: (p) => `${p.nombre ?? 'Central'} (${p.fuente})\n${fmt.n(Number(p.potencia_mw))} MW`,
  },
  {
    nombre: 'terremotos',
    titulo: 'Terremotos M≥4',
    color: [248, 113, 113],
    radio: (p) => Math.pow(1.8, Number(p.magnitud) - 3) * 3,
    texto: (p) => `Terremoto M${p.magnitud}\n${String(p.fecha_hora_utc ?? '').slice(0, 10)} · ${p.region ?? ''}`,
  },
  {
    nombre: 'aeropuertos',
    titulo: 'Aeropuertos',
    color: [226, 232, 240],
    radio: () => 4,
    texto: (p) => `${p.nombre}${p.iata ? ` (${p.iata})` : ''}`,
  },
]

function DeckOverlay(props: MapboxOverlayProps) {
  const overlay = useControl(() => new MapboxOverlay(props))
  overlay.setProps(props)
  return null
}

type Ciudad = { mun_code: string; mun_name: string; lat: number; lon: number; poblacion: number }

type Feature = GeoJSON.Feature<GeoJSON.Geometry, { mun_code: string; mun_name: string }>

interface Props {
  capasActivas: string[]
  modo3d: boolean
}

export default function Mapa({ capasActivas, modo3d }: Props) {
  const { evaluacion, seleccionado, setSeleccionado } = useEstado()
  const mapa = useRef<MapRef>(null)
  const [geo, setGeo] = useState<GeoJSON.FeatureCollection | null>(null)
  const [capas, setCapas] = useState<Record<string, Capa>>({})
  const [movilidad, setMovilidad] = useState<Movilidad | null>(null)
  const [ciudades, setCiudades] = useState<Ciudad[]>([])
  const [zoom, setZoom] = useState(5.3)
  const [t, setT] = useState(0)

  useEffect(() => {
    api.geo().then(setGeo).catch(console.error)
    api.ciudades().then((r) => setCiudades(r.ciudades)).catch(console.error)
  }, [])

  // Descarga perezosa de las capas de puntos al activarlas
  useEffect(() => {
    for (const c of capasActivas) {
      if (!capas[c]) api.capa(c).then((r) => setCapas((prev) => ({ ...prev, [c]: r })))
    }
  }, [capasActivas, capas])

  useEffect(() => {
    if (!seleccionado) return setMovilidad(null)
    api.movilidad(seleccionado).then(setMovilidad).catch(() => setMovilidad(null))
  }, [seleccionado])

  // Reloj para las animaciones (pulso del top 10 y ondas del seleccionado)
  useEffect(() => {
    let id = 0
    const inicio = performance.now()
    const paso = (ahora: number) => {
      setT((ahora - inicio) / 1000)
      id = requestAnimationFrame(paso)
    }
    id = requestAnimationFrame(paso)
    return () => cancelAnimationFrame(id)
  }, [])

  // Índice municipio -> nota / cumple / puesto
  const indice = useMemo(() => {
    const m = new Map<string, { nota: number; cumple: boolean; puesto: number }>()
    if (!evaluacion) return m
    const { mun_code, puntuacion, cumple } = evaluacion.mapa
    for (let i = 0; i < mun_code.length; i++) {
      m.set(mun_code[i], { nota: puntuacion[i], cumple: cumple[i] === 1, puesto: i + 1 })
    }
    return m
  }, [evaluacion])

  // Dominio de color: percentiles 2–98 de las notas del ámbito evaluado
  const [minimo, maximo] = useMemo(() => {
    const v = [...(evaluacion?.mapa.puntuacion ?? [])].sort((a, b) => a - b)
    if (v.length < 2) return [0, 100]
    return [v[Math.floor(v.length * 0.02)], v[Math.floor(v.length * 0.98)]]
  }, [evaluacion])

  const top = useMemo<FilaRanking[]>(() => evaluacion?.ranking.slice(0, 25) ?? [], [evaluacion])
  const filaSel = useMemo(
    () => evaluacion?.ranking.find((f) => f.mun_code === seleccionado),
    [evaluacion, seleccionado],
  )
  const coordSel = useMemo<[number, number] | null>(() => {
    if (filaSel) return [filaSel.lon, filaSel.lat]
    if (movilidad) return [movilidad.destino.lon, movilidad.destino.lat]
    return null
  }, [filaSel, movilidad])

  // Vuelo hacia el municipio elegido
  useEffect(() => {
    if (!coordSel || !mapa.current) return
    mapa.current.flyTo({ center: coordSel, zoom: 8.2, duration: 1800, essential: true })
  }, [coordSel])

  useEffect(() => {
    mapa.current?.easeTo({ pitch: modo3d ? 50 : 0, bearing: modo3d ? -12 : 0, duration: 1200 })
  }, [modo3d])

  const alCargar = useCallback(() => {
    const m = mapa.current?.getMap()
    if (!m) return
    m.flyTo({ ...VISTA_PENINSULA, center: [VISTA_PENINSULA.longitude, VISTA_PENINSULA.latitude], duration: 2500 })
  }, [])

  const colorMunicipio = useCallback(
    (f: Feature): [number, number, number, number] => {
      const d = indice.get(f.properties.mun_code)
      if (!d) return [30, 36, 50, 90]
      const c = rampa((d.nota - minimo) / Math.max(1e-6, maximo - minimo))
      return d.cumple || evaluacion?.resumen.modo === 'mas_cercanos'
        ? [c[0], c[1], c[2], 215]
        : [c[0] * 0.35 + 20, c[1] * 0.35 + 24, c[2] * 0.35 + 34, 150]
    },
    [indice, minimo, maximo, evaluacion],
  )

  const capasDeck = useMemo(() => {
    const ls: Layer[] = []
    if (geo) {
      ls.push(
        new GeoJsonLayer<Feature['properties']>({
          id: 'municipios',
          data: geo as GeoJSON.FeatureCollection<GeoJSON.Geometry, Feature['properties']>,
          pickable: true,
          autoHighlight: true,
          highlightColor: [255, 255, 255, 90],
          stroked: true,
          filled: true,
          getFillColor: (f) => colorMunicipio(f as Feature),
          getLineColor: (f) =>
            (f as Feature).properties.mun_code === seleccionado ? [255, 255, 255, 255] : [8, 10, 16, 110],
          getLineWidth: (f) => ((f as Feature).properties.mun_code === seleccionado ? 3 : 0.4),
          lineWidthUnits: 'pixels',
          updateTriggers: { getFillColor: [colorMunicipio], getLineColor: [seleccionado], getLineWidth: [seleccionado] },
          transitions: { getFillColor: { duration: 900 } },
        }),
      )
    }

    for (const def of CAPAS_PUNTOS) {
      const capa = capas[def.nombre]
      if (!capasActivas.includes(def.nombre) || !capa) continue
      ls.push(
        new ScatterplotLayer<PuntoCapa>({
          id: `capa-${def.nombre}`,
          data: capa.puntos,
          pickable: true,
          getPosition: (p) => [p.lon, p.lat],
          getRadius: def.radio,
          radiusUnits: 'pixels',
          getFillColor: [...def.color, 120],
          getLineColor: [...def.color, 230],
          stroked: true,
          lineWidthMinPixels: 1,
        }),
      )
    }

    if (movilidad && movilidad.origenes.length) {
      const maxP = Math.max(...movilidad.origenes.map((o) => o.personas))
      ls.push(
        new ArcLayer<Movilidad['origenes'][number]>({
          id: 'movilidad',
          data: movilidad.origenes,
          pickable: true,
          getSourcePosition: (o) => [o.lon, o.lat],
          getTargetPosition: () => [movilidad.destino.lon, movilidad.destino.lat],
          getSourceColor: [167, 139, 250, 200],
          getTargetColor: [45, 212, 191, 255],
          getWidth: (o) => 1 + (o.personas / maxP) * 7,
          getHeight: 0.35,
          greatCircle: false,
        }),
      )
    }

    if (modo3d && top.length) {
      ls.push(
        new ColumnLayer<FilaRanking>({
          id: 'columnas',
          data: top,
          pickable: true,
          diskResolution: 24,
          radius: 2600,
          extruded: true,
          elevationScale: 1,
          getPosition: (f) => [f.lon, f.lat],
          getElevation: (f) => Math.pow(f.puntuacion / 100, 2) * 90000,
          getFillColor: (f) => [...rampa((f.puntuacion - minimo) / Math.max(1e-6, maximo - minimo)), 235] as [number, number, number, number],
          transitions: { getElevation: { duration: 1200 }, getFillColor: { duration: 900 } },
          updateTriggers: { getFillColor: [minimo, maximo] },
        }),
      )
    }

    // Pulso de los 10 mejores
    const fase = (t % 2) / 2
    const top10 = top.slice(0, 10)
    ls.push(
      new ScatterplotLayer<FilaRanking>({
        id: 'pulso-top',
        data: top10,
        getPosition: (f) => [f.lon, f.lat],
        getRadius: 3000 + fase * 14000,
        getFillColor: [45, 212, 191, Math.round(70 * (1 - fase))],
        getLineColor: [45, 212, 191, Math.round(255 * (1 - fase))],
        stroked: true,
        lineWidthMinPixels: 1.5,
        radiusMinPixels: 4,
        updateTriggers: { getRadius: fase, getFillColor: fase, getLineColor: fase },
      }),
      new ScatterplotLayer<FilaRanking>({
        id: 'top',
        data: top10,
        pickable: true,
        getPosition: (f) => [f.lon, f.lat],
        getRadius: 2200,
        radiusMinPixels: 4,
        getFillColor: [45, 212, 191, 255],
        getLineColor: [255, 255, 255, 255],
        stroked: true,
        lineWidthMinPixels: 1.5,
      }),
    )

    // Anillos de 25 y 50 km alrededor del seleccionado, con una onda que se expande
    if (coordSel) {
      const onda = (t % 2.5) / 2.5
      ls.push(
        new ScatterplotLayer<{ r: number; a: number }>({
          id: 'anillos',
          data: [
            { r: 25000, a: 200 },
            { r: 50000, a: 140 },
            { r: 50000 * onda, a: Math.round(220 * (1 - onda)) },
          ],
          getPosition: () => coordSel,
          getRadius: (d) => d.r,
          filled: false,
          stroked: true,
          getLineColor: (d) => [255, 255, 255, d.a],
          lineWidthMinPixels: 1.5,
          updateTriggers: { getRadius: onda, getLineColor: onda },
        }),
      )
    }
    // Nombres de ciudades: más pueblos cuanto más zoom
    const umbral = zoom < 5.5 ? 300_000 : zoom < 6.5 ? 100_000 : zoom < 7.5 ? 40_000 : 20_000
    ls.push(
      new TextLayer<Ciudad>({
        id: 'ciudades',
        data: ciudades.filter((c) => c.poblacion >= umbral),
        getPosition: (c) => [c.lon, c.lat],
        getText: (c) => c.mun_name,
        getSize: (c) => (c.poblacion > 1e6 ? 15 : c.poblacion > 3e5 ? 13 : 11.5),
        getColor: [241, 245, 249, 235],
        fontFamily: 'Inter, Segoe UI, system-ui, sans-serif',
        fontWeight: 600,
        outlineWidth: 3,
        outlineColor: [5, 7, 13, 230],
        fontSettings: { sdf: true },
        characterSet: 'auto',
        getPixelOffset: [0, -10],
        updateTriggers: { data: umbral },
      }),
    )
    return ls
  }, [ciudades, zoom, geo, colorMunicipio, seleccionado, capas, capasActivas, movilidad, modo3d, top, minimo, maximo, t, coordSel])

  const tooltip = useCallback(
    (info: PickingInfo) => {
      const o = info.object as Record<string, unknown> | undefined
      if (!o) return null
      const lid = info.layer?.id ?? ''
      let texto = ''
      if (lid === 'municipios') {
        const p = (o as unknown as Feature).properties
        const d = indice.get(p.mun_code)
        texto = d
          ? `${p.mun_name}\nNota ${fmt.n(d.nota, 1)} · puesto ${fmt.n(d.puesto)}${d.cumple ? '' : '\nNo cumple todos los filtros'}`
          : `${p.mun_name}\nFuera del ámbito elegido`
      } else if (lid === 'top' || lid === 'columnas') {
        const f = o as unknown as FilaRanking
        texto = `#${f.ranking} ${f.mun_name}\nNota ${fmt.n(f.puntuacion, 1)} · retorno ${fmt.anios(f.retorno_anios)}`
      } else if (lid === 'movilidad') {
        const m = o as unknown as Movilidad['origenes'][number]
        texto = `${m.nombre}\n${fmt.n(m.personas)} trabajadores (${fmt.pct(m.pct, 1)})`
      } else if (lid.startsWith('capa-')) {
        const def = CAPAS_PUNTOS.find((c) => `capa-${c.nombre}` === lid)
        texto = def ? def.texto(o as unknown as PuntoCapa) : ''
      }
      return texto ? { text: texto, className: 'tooltip-mapa' } : null
    },
    [indice],
  )

  const alHacerClic = useCallback(
    (info: PickingInfo) => {
      const o = info.object as Record<string, unknown> | undefined
      if (!o) return
      if (info.layer?.id === 'municipios') setSeleccionado((o as unknown as Feature).properties.mun_code)
      else if (info.layer?.id === 'top' || info.layer?.id === 'columnas') setSeleccionado((o as unknown as FilaRanking).mun_code)
    },
    [setSeleccionado],
  )

  return (
    <div className="mapa">
      <MapGL
        ref={mapa}
        initialViewState={{ longitude: -3.6, latitude: 39.5, zoom: 3.6 }}
        mapStyle={ESTILO}
        maxBounds={[-24, 24, 10, 47]}
        minZoom={3.5}
        maxZoom={13}
        onLoad={alCargar}
        onZoomEnd={(e) => setZoom(e.viewState.zoom)}
        attributionControl={{ compact: true }}
      >
        <DeckOverlay
          layers={capasDeck}
          getTooltip={tooltip}
          onClick={alHacerClic}
          getCursor={({ isHovering }) => (isHovering ? 'pointer' : 'grab')}
        />
        <NavigationControl position="bottom-right" visualizePitch />
      </MapGL>
      <div className="mapa-vistas">
        <button onClick={() => mapa.current?.flyTo({ center: [VISTA_PENINSULA.longitude, VISTA_PENINSULA.latitude], zoom: VISTA_PENINSULA.zoom, duration: 1500 })}>
          Península
        </button>
        <button onClick={() => mapa.current?.flyTo({ center: [VISTA_CANARIAS.longitude, VISTA_CANARIAS.latitude], zoom: VISTA_CANARIAS.zoom, duration: 1500 })}>
          Canarias
        </button>
      </div>
      {!geo && <div className="mapa-cargando">Cargando los 8.131 municipios…</div>}
    </div>
  )
}
