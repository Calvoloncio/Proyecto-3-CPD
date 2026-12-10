// Mapa real de España sobre MapLibre con las capas de deck.gl encima. De lejos se
// pintan las 52 provincias (ligero); al acercarse, los municipios de las provincias
// que hay en pantalla (IGN/CNIG).
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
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
import { useIdioma } from '../idioma'
import { colorCapa, GRIS_DESCARTADO, rampa } from './color'
import type { RGB } from './color'

// Mapa base sin etiquetas: los nombres de las ciudades se pintan con deck.gl por
// encima de los municipios, así se leen sobre el color.
setWorkerUrl(urlWorker)

const ESTILO = 'https://basemaps.cartocdn.com/gl/dark-matter-nolabels-gl-style/style.json'
const VISTA_PENINSULA = { longitude: -3.6, latitude: 40.1, zoom: 5.35, pitch: 0, bearing: 0 }
const VISTA_CANARIAS = { longitude: -15.7, latitude: 28.4, zoom: 6.8, pitch: 0, bearing: 0 }
// Del mapa base solo se quedan el fondo, el agua y las fronteras: carreteras,
// edificios y usos del suelo quedan tapados por los colores y solo gastan GPU
const CAPAS_BASE = new Set(['background', 'water', 'water_shadow', 'boundary_country_outline', 'boundary_country_inner'])

const FUENTE = '"Inter Variable", Inter, "Segoe UI", system-ui, sans-serif'

type Traductor = (es: string, en: string) => string

// Capas de puntos opcionales: color y tamaño de cada una
export const CAPAS_PUNTOS: {
  nombre: string
  titulo: string
  tituloEn: string
  color: RGB
  radio: (p: PuntoCapa) => number
  texto: (p: PuntoCapa, t: Traductor) => string
}[] = [
  {
    nombre: 'nudos_ree',
    titulo: 'Nudos REE con capacidad',
    tituloEn: 'REE nodes with capacity',
    color: [250, 204, 21],
    radio: (p) => 2 + Math.sqrt(Number(p.disponible_demanda_rdd_mw) || 0) / 6,
    texto: (p, t) =>
      `${t('Nudo', 'Node')} ${p.nudo} (${p.tension_kv} kV)\n${fmt.n(Number(p.disponible_demanda_rdd_mw))} ${t('MW libres para demanda', 'MW free for demand')}`,
  },
  {
    nombre: 'cpd_existentes',
    titulo: 'CPD existentes',
    tituloEn: 'Existing data centres',
    color: [56, 189, 248],
    radio: () => 5,
    texto: (p) => `${p.nombre}\n${p.operador ?? ''} · ${p.ciudad ?? ''}`,
  },
  {
    nombre: 'ixp',
    titulo: 'Puntos neutros (IXP)',
    tituloEn: 'Internet exchanges (IXP)',
    color: [167, 139, 250],
    radio: (p) => 5 + Math.sqrt(Number(p.n_redes) || 0) / 2,
    texto: (p, t) => `${p.nombre} · ${p.ciudad}\n${p.n_redes ?? '?'} ${t('redes conectadas', 'connected networks')}`,
  },
  {
    nombre: 'cables_submarinos',
    titulo: 'Amarres de cables submarinos',
    tituloEn: 'Submarine cable landings',
    color: [45, 212, 191],
    radio: () => 5,
    texto: (p, t) => `${t('Cable submarino', 'Submarine cable')}\n${p.nombre}`,
  },
  {
    nombre: 'subestaciones',
    titulo: 'Subestaciones ≥220 kV',
    tituloEn: 'Substations ≥220 kV',
    color: [251, 146, 60],
    radio: (p) => (Number(p.tension_max_kv) >= 400 ? 3.5 : 2.2),
    texto: (p, t) => `${p.nombre ?? t('Subestación', 'Substation')}\n${p.tension_max_kv} kV`,
  },
  {
    nombre: 'renovables',
    titulo: 'Centrales renovables',
    tituloEn: 'Renewable plants',
    color: [74, 222, 128],
    radio: (p) => 1.5 + Math.sqrt(Number(p.potencia_mw) || 1) / 4,
    texto: (p, t) => `${p.nombre ?? t('Central', 'Plant')} (${p.fuente})\n${fmt.n(Number(p.potencia_mw))} MW`,
  },
  {
    nombre: 'terremotos',
    titulo: 'Terremotos M≥4',
    tituloEn: 'Earthquakes M≥4',
    color: [248, 113, 113],
    radio: (p) => Math.pow(1.8, Number(p.magnitud) - 3) * 3,
    texto: (p, t) => `${t('Terremoto', 'Earthquake')} M${p.magnitud}\n${String(p.fecha_hora_utc ?? '').slice(0, 10)} · ${p.region ?? ''}`,
  },
  {
    nombre: 'aeropuertos',
    titulo: 'Aeropuertos',
    tituloEn: 'Airports',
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
type FeatureProv = GeoJSON.Feature<GeoJSON.Geometry, { prov_code: string; prov_name: string }>

// Por debajo de este zoom se pintan las 52 provincias; por encima, los municipios de
// las provincias en pantalla (las más cercanas al centro, hasta un tope de polígonos)
const ZOOM_MUNICIPIOS = 7
const TOPE_MUNICIPIOS = 1500
const MAX_PROVINCIAS = 8
type Caja = [number, number, number, number]

function cajaDe(geom: GeoJSON.Geometry): Caja {
  const c: Caja = [Infinity, Infinity, -Infinity, -Infinity]
  const recorre = (x: unknown): void => {
    if (Array.isArray(x) && typeof x[0] === 'number') {
      const [lon, lat] = x as number[]
      c[0] = Math.min(c[0], lon)
      c[1] = Math.min(c[1], lat)
      c[2] = Math.max(c[2], lon)
      c[3] = Math.max(c[3], lat)
    } else if (Array.isArray(x)) x.forEach(recorre)
  }
  if ('coordinates' in geom) recorre(geom.coordinates)
  return c
}
const DURACION_ANIMACION = 6
// Escalones de zoom: cada uno con el zoom mínimo y la población mínima para rotular
const ESCALONES = [
  { zoom: 0, poblacion: 300_000 },
  { zoom: 5.5, poblacion: 100_000 },
  { zoom: 6.5, poblacion: 50_000 },
  { zoom: ZOOM_MUNICIPIOS, poblacion: 20_000 },
  { zoom: 8.5, poblacion: 20_000 },
]
const escalonZoom = (z: number) => ESCALONES.findLastIndex((e) => z >= e.zoom)
// Ciudades grandes: rótulo más grande y en negrita
const GRANDE = 300_000

// Quita rótulos que se pisarían: coloca primero las ciudades grandes y descarta
// las que caen demasiado cerca de una ya colocada (en píxeles a ese zoom).
function sinSolapes(ciudades: Ciudad[], zoom: number, poblacionMin: number): Ciudad[] {
  const pxGrado = (512 * 2 ** zoom) / 360
  const colocadas: Ciudad[] = []
  const orden = ciudades.filter((c) => c.poblacion >= poblacionMin).sort((a, b) => b.poblacion - a.poblacion)
  for (const c of orden) {
    const ancho = c.poblacion >= GRANDE ? 95 : 80
    const choca = colocadas.some(
      (o) =>
        Math.abs(o.lon - c.lon) * pxGrado < ancho &&
        (Math.abs(o.lat - c.lat) * pxGrado) / Math.cos((c.lat * Math.PI) / 180) < 22,
    )
    if (!choca) colocadas.push(c)
  }
  return colocadas
}

// Atlas de la fuente más grande y con más margen: letras nítidas y halo limpio
const AJUSTES_FUENTE = { sdf: true, fontSize: 96, buffer: 10, radius: 18, cutoff: 0.22, smoothing: 0.12 }

// Capas que se mueven (pulso del top 10 y onda del seleccionado). Viven en su
// propio componente: el reloj de la animación solo re-renderiza esto, no el mapa entero.
const Superposicion = memo(function Superposicion({
  fijas,
  top,
  coordSel,
  reloj,
  getTooltip,
  onClick,
}: {
  fijas: Layer[]
  top: FilaRanking[]
  coordSel: [number, number] | null
  reloj: unknown
  getTooltip: MapboxOverlayProps['getTooltip']
  onClick: MapboxOverlayProps['onClick']
}) {
  const [t, setT] = useState(-1)

  // Solo unos segundos tras un cambio y a ~30 fps; nada si se pide menos movimiento
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return setT(-1)
    let id = 0
    let ultimo = 0
    const inicio = performance.now()
    const paso = (ahora: number) => {
      const s = (ahora - inicio) / 1000
      if (s > DURACION_ANIMACION) return setT(-1)
      if (ahora - ultimo > 33) {
        ultimo = ahora
        setT(s)
      }
      id = requestAnimationFrame(paso)
    }
    id = requestAnimationFrame(paso)
    return () => cancelAnimationFrame(id)
  }, [reloj, coordSel])

  const animadas = useMemo(() => {
    const ls: Layer[] = []
    if (t >= 0 && top.length) {
      const fase = (t % 2) / 2
      ls.push(
        new ScatterplotLayer<FilaRanking>({
          id: 'pulso-top',
          data: top.slice(0, 10),
          getPosition: (f) => [f.lon, f.lat],
          getRadius: 3000 + fase * 14000,
          getFillColor: [45, 212, 191, Math.round(70 * (1 - fase))],
          getLineColor: [45, 212, 191, Math.round(255 * (1 - fase))],
          stroked: true,
          lineWidthMinPixels: 1.5,
          radiusMinPixels: 4,
          updateTriggers: { getRadius: fase, getFillColor: fase, getLineColor: fase },
        }),
      )
    }
    // Anillos de 25 y 50 km alrededor del seleccionado, con una onda mientras dura la animación
    if (coordSel) {
      const onda = t >= 0 ? (t % 2.5) / 2.5 : 1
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
          updateTriggers: { getRadius: onda, getLineColor: onda, getPosition: coordSel },
        }),
      )
    }
    return ls
  }, [t, top, coordSel])

  const capas = useMemo(() => [...fijas, ...animadas], [fijas, animadas])

  return (
    <DeckOverlay
      layers={capas}
      getTooltip={getTooltip}
      onClick={onClick}
      getCursor={({ isHovering }) => (isHovering ? 'pointer' : 'grab')}
    />
  )
})

interface Props {
  capasActivas: string[]
  modo3d: boolean
  // Píxeles que tapan los paneles a cada lado, para encuadrar sin quedar debajo
  margenIzq?: number
  margenDer?: number
}

export default function Mapa({ capasActivas, modo3d, margenIzq = 380, margenDer = 420 }: Props) {
  const { evaluacion, seleccionado, setSeleccionado } = useEstado()
  const { t } = useIdioma()
  const mapa = useRef<MapRef>(null)
  const [geoProv, setGeoProv] = useState<GeoJSON.FeatureCollection | null>(null)
  // Montes compartidos entre pueblos, que no son de ningún municipio
  const [geoSinMun, setGeoSinMun] = useState<GeoJSON.FeatureCollection | null>(null)
  // Municipios descargados por provincia (caché en memoria) y provincias que se muestran
  const [munProv, setMunProv] = useState<Record<string, Feature[]>>({})
  const [enVista, setEnVista] = useState<string[]>([])
  const pedidas = useRef(new Set<string>())
  const [capas, setCapas] = useState<Record<string, Capa>>({})
  const [movilidad, setMovilidad] = useState<Movilidad | null>(null)
  const [ciudades, setCiudades] = useState<Ciudad[]>([])
  // Los rótulos esperan a que Inter esté cargada; si no, el atlas se haría con otra fuente
  const [fuenteLista, setFuenteLista] = useState(false)
  // Solo guardamos el "escalón" de zoom: así React no re-renderiza en cada frame del zoom
  const [nivel, setNivel] = useState(0)

  useEffect(() => {
    api.geoProvincias().then(setGeoProv).catch(console.error)
    api.geoSinMunicipio().then(setGeoSinMun).catch(console.error)
    api.ciudades().then((r) => setCiudades(r.ciudades)).catch(console.error)
    Promise.all([document.fonts.load('600 16px "Inter Variable"'), document.fonts.load('700 16px "Inter Variable"')])
      .catch(() => undefined)
      .finally(() => setFuenteLista(true))
  }, [])

  // Caja de cada provincia, para saber cuáles caen en pantalla
  const cajas = useMemo(() => {
    const m = new Map<string, { caja: Caja; n: number }>()
    for (const f of (geoProv?.features ?? []) as FeatureProv[]) m.set(f.properties.prov_code, { caja: cajaDe(f.geometry), n: 0 })
    return m
  }, [geoProv])

  // Al terminar cada movimiento: provincias visibles, de la más cercana al centro a
  // la más lejana, hasta MAX_PROVINCIAS o TOPE_MUNICIPIOS polígonos.
  const actualizarVista = useCallback(() => {
    const m = mapa.current
    if (!m || m.getZoom() < ZOOM_MUNICIPIOS) return setEnVista((v) => (v.length ? [] : v))
    const b = m.getBounds()
    const [cx, cy] = [m.getCenter().lng, m.getCenter().lat]
    const visibles = [...cajas.entries()]
      .filter(([, { caja }]) => caja[0] < b.getEast() && caja[2] > b.getWest() && caja[1] < b.getNorth() && caja[3] > b.getSouth())
      .map(([prov, { caja }]) => {
        // Distancia del centro de la pantalla a la caja (0 si está dentro)
        const dx = Math.max(caja[0] - cx, 0, cx - caja[2])
        const dy = Math.max(caja[1] - cy, 0, cy - caja[3])
        return { prov, d: Math.hypot(dx, dy) }
      })
      .sort((a, z) => a.d - z.d)
    const elegidas: string[] = []
    let total = 0
    for (const { prov } of visibles) {
      const n = munProv[prov]?.length ?? 160
      if (elegidas.length >= MAX_PROVINCIAS || (elegidas.length && total + n > TOPE_MUNICIPIOS)) break
      elegidas.push(prov)
      total += n
    }
    elegidas.sort()
    setEnVista((v) => (v.join() === elegidas.join() ? v : elegidas))
  }, [cajas, munProv])

  // La provincia del municipio elegido también, para poder resaltarlo
  const provSel = seleccionado?.slice(0, 2)
  const aMostrar = useMemo(
    () => (provSel && !enVista.includes(provSel) && enVista.length ? [...enVista, provSel] : enVista),
    [enVista, provSel],
  )

  // Descarga de las provincias que falten (cada una una sola vez)
  useEffect(() => {
    for (const prov of aMostrar) {
      if (pedidas.current.has(prov)) continue
      pedidas.current.add(prov)
      api
        .geoMunicipiosProvincia(prov)
        .then((r) => setMunProv((prev) => ({ ...prev, [prov]: r.features as Feature[] })))
        .catch((e) => {
          pedidas.current.delete(prov)
          console.error(e)
        })
    }
  }, [aMostrar])

  const listas = useMemo(() => aMostrar.filter((p) => munProv[p]), [aMostrar, munProv])
  const conMunicipios = useMemo(() => new Set(listas), [listas])
  const geoMun = useMemo<GeoJSON.FeatureCollection | null>(
    () => (listas.length ? { type: 'FeatureCollection', features: listas.flatMap((p) => munProv[p]) } : null),
    [listas, munProv],
  )
  const cargandoMun = aMostrar.length > listas.length

  // Polígono del municipio elegido (para su contorno, en una capa aparte)
  const geoSel = useMemo(() => {
    if (!seleccionado) return null
    const f = munProv[seleccionado.slice(0, 2)]?.find((x) => x.properties.mun_code === seleccionado)
    return f ? [f] : null
  }, [seleccionado, munProv])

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

  // Resumen por provincia: mejor nota y cuántos municipios cumplen los filtros
  const porProvincia = useMemo(() => {
    const m = new Map<string, { mejor: number; cumplen: number; total: number }>()
    if (!evaluacion) return m
    const { mun_code, puntuacion, cumple } = evaluacion.mapa
    for (let i = 0; i < mun_code.length; i++) {
      const p = mun_code[i].slice(0, 2)
      const d = m.get(p) ?? { mejor: -Infinity, cumplen: 0, total: 0 }
      d.mejor = Math.max(d.mejor, puntuacion[i])
      d.cumplen += cumple[i] === 1 ? 1 : 0
      d.total += 1
      m.set(p, d)
    }
    return m
  }, [evaluacion])

  const [minProv, maxProv] = useMemo(() => {
    const v = [...porProvincia.values()].map((d) => d.mejor)
    if (v.length < 2) return [0, 100]
    return [Math.min(...v), Math.max(...v)]
  }, [porProvincia])

  const colorProvincia = useCallback(
    (f: FeatureProv): [number, number, number, number] => {
      const d = porProvincia.get(f.properties.prov_code)
      if (!d) return [30, 36, 50, 90]
      const c = rampa((d.mejor - minProv) / Math.max(1e-6, maxProv - minProv))
      return d.cumplen > 0 || evaluacion?.resumen.modo === 'mas_cercanos'
        ? [c[0], c[1], c[2], 205]
        : GRIS_DESCARTADO
    },
    [porProvincia, minProv, maxProv, evaluacion],
  )

  const ciudadesVisibles = useMemo(() => {
    const e = ESCALONES[Math.max(0, nivel)]
    return sinSolapes(ciudades, Math.max(e.zoom, 5.2), e.poblacion)
  }, [ciudades, nivel])
  const [ciudadesGrandes, ciudadesPequenas] = useMemo(
    () => [ciudadesVisibles.filter((c) => c.poblacion >= GRANDE), ciudadesVisibles.filter((c) => c.poblacion < GRANDE)],
    [ciudadesVisibles],
  )

  const alCargar = useCallback(() => {
    const m = mapa.current?.getMap()
    if (!m) return
    for (const capa of m.getStyle().layers ?? []) if (!CAPAS_BASE.has(capa.id)) m.removeLayer(capa.id)
    m.flyTo({ ...VISTA_PENINSULA, center: [VISTA_PENINSULA.longitude, VISTA_PENINSULA.latitude], duration: 2500 })
  }, [])

  const colorMunicipio = useCallback(
    (f: Feature): [number, number, number, number] => {
      const d = indice.get(f.properties.mun_code)
      if (!d) return [30, 36, 50, 90]
      const c = rampa((d.nota - minimo) / Math.max(1e-6, maximo - minimo))
      return d.cumple || evaluacion?.resumen.modo === 'mas_cercanos'
        ? [c[0], c[1], c[2], 215]
        : GRIS_DESCARTADO
    },
    [indice, minimo, maximo, evaluacion],
  )

  // Polígonos: cambian poco (al evaluar o al cargar provincias). Separados del resto
  // para que activar una capa de puntos o elegir un municipio no los recalcule.
  const capasPoligonos = useMemo(() => {
    const ls: Layer[] = []
    // Debajo de todo: rellena los huecos que dejan los terrenos sin municipio
    if (geoSinMun) {
      ls.push(
        new GeoJsonLayer({
          id: 'sin-municipio',
          data: geoSinMun,
          pickable: true,
          stroked: false,
          filled: true,
          getFillColor: [92, 98, 112, 235],
        }),
      )
    }
    if (geoProv) {
      ls.push(
        new GeoJsonLayer<FeatureProv['properties']>({
          id: 'provincias',
          data: geoProv as GeoJSON.FeatureCollection<GeoJSON.Geometry, FeatureProv['properties']>,
          // Las provincias ya desglosadas en municipios se vuelven transparentes; las
          // demás (y las que aún se descargan) siguen pintadas, así no hay huecos
          pickable: true,
          autoHighlight: true,
          highlightColor: [255, 255, 255, 70],
          stroked: true,
          filled: true,
          getFillColor: (f) =>
            conMunicipios.has((f as FeatureProv).properties.prov_code) ? [0, 0, 0, 0] : colorProvincia(f as FeatureProv),
          getLineColor: [8, 10, 16, 200],
          getLineWidth: 1,
          lineWidthUnits: 'pixels',
          updateTriggers: { getFillColor: [colorProvincia, conMunicipios] },
          transitions: { getFillColor: { duration: 500 } },
        }),
      )
    }
    if (geoMun) {
      ls.push(
        new GeoJsonLayer<Feature['properties']>({
          id: 'municipios',
          data: geoMun as GeoJSON.FeatureCollection<GeoJSON.Geometry, Feature['properties']>,
          pickable: true,
          autoHighlight: true,
          highlightColor: [255, 255, 255, 90],
          stroked: true,
          filled: true,
          getFillColor: (f) => colorMunicipio(f as Feature),
          getLineColor: [8, 10, 16, 110],
          getLineWidth: 0.4,
          lineWidthUnits: 'pixels',
          updateTriggers: { getFillColor: [colorMunicipio] },
        }),
      )
      if (geoProv) {
        ls.push(
          new GeoJsonLayer({
            id: 'bordes-provincia',
            data: geoProv,
            filled: false,
            stroked: true,
            getLineColor: [226, 232, 240, 90],
            getLineWidth: 1.2,
            lineWidthUnits: 'pixels',
          }),
        )
      }
    }
    return ls
  }, [geoSinMun, geoProv, geoMun, conMunicipios, colorProvincia, colorMunicipio])

  // Resto de capas fijas (no dependen del reloj de la animación)
  const capasFijas = useMemo(() => {
    const ls: Layer[] = [...capasPoligonos]
    // Contorno del municipio elegido: una capa de un solo polígono en vez de
    // recalcular los bordes de todos los municipios al cambiar de selección
    if (geoSel) {
      ls.push(
        new GeoJsonLayer<Feature['properties']>({
          id: 'municipio-elegido',
          data: geoSel,
          filled: false,
          stroked: true,
          getLineColor: [255, 255, 255, 255],
          getLineWidth: 3,
          lineWidthUnits: 'pixels',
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
          getFillColor: [...colorCapa(def.nombre, def.color), 120],
          getLineColor: [...colorCapa(def.nombre, def.color), 230],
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

    ls.push(
      new ScatterplotLayer<FilaRanking>({
        id: 'top',
        data: top.slice(0, 10),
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

    if (fuenteLista) {
      // Punto de cada ciudad rotulada: ata el nombre a su sitio en el mapa
      ls.push(
        new ScatterplotLayer<Ciudad>({
          id: 'ciudades-punto',
          data: ciudadesVisibles,
          getPosition: (c) => [c.lon, c.lat],
          getRadius: (c) => (c.poblacion >= GRANDE ? 3 : 2.2),
          radiusUnits: 'pixels',
          getFillColor: [248, 250, 252, 240],
          getLineColor: [5, 7, 13, 220],
          stroked: true,
          lineWidthUnits: 'pixels',
          getLineWidth: 1.2,
        }),
        // Nombres: las ciudades grandes en negrita y más grandes; el resto, seminegrita
        new TextLayer<Ciudad>({
          id: 'ciudades-grandes',
          data: ciudadesGrandes,
          getPosition: (c) => [c.lon, c.lat],
          getText: (c) => c.mun_name,
          getSize: (c) => (c.poblacion > 1e6 ? 17 : 15),
          getColor: [255, 255, 255, 250],
          fontFamily: FUENTE,
          fontWeight: 700,
          outlineWidth: 5,
          outlineColor: [4, 6, 12, 235],
          fontSettings: AJUSTES_FUENTE,
          characterSet: 'auto',
          getTextAnchor: 'middle',
          getAlignmentBaseline: 'bottom',
          getPixelOffset: [0, -6],
        }),
        new TextLayer<Ciudad>({
          id: 'ciudades',
          data: ciudadesPequenas,
          getPosition: (c) => [c.lon, c.lat],
          getText: (c) => c.mun_name,
          getSize: (c) => (c.poblacion > 100_000 ? 13 : 12),
          getColor: [226, 232, 240, 240],
          fontFamily: FUENTE,
          fontWeight: 600,
          outlineWidth: 4.5,
          outlineColor: [4, 6, 12, 225],
          fontSettings: AJUSTES_FUENTE,
          characterSet: 'auto',
          getTextAnchor: 'middle',
          getAlignmentBaseline: 'bottom',
          getPixelOffset: [0, -5],
        }),
      )
    }
    return ls
  }, [capasPoligonos, geoSel, capas, capasActivas, movilidad, modo3d, top, minimo, maximo, fuenteLista, ciudadesVisibles, ciudadesGrandes, ciudadesPequenas])

  const tooltip = useCallback(
    (info: PickingInfo) => {
      const o = info.object as Record<string, unknown> | undefined
      if (!o) return null
      const lid = info.layer?.id ?? ''
      let texto = ''
      if (lid === 'sin-municipio') {
        texto = t(
          'Terreno compartido entre varios pueblos\n(no pertenece a ningún municipio)',
          'Land shared by several villages\n(not part of any municipality)',
        )
      } else if (lid === 'provincias') {
        const p = (o as unknown as FeatureProv).properties
        const d = porProvincia.get(p.prov_code)
        texto = d
          ? `${p.prov_name}\n${t('Mejor nota', 'Best score')} ${fmt.n(d.mejor, 1)} · ${fmt.n(d.cumplen)} ${t('de', 'of')} ${fmt.n(d.total)} ${t('municipios cumplen', 'municipalities pass')}\n${t('Clic para ver sus municipios', 'Click to see its municipalities')}`
          : `${p.prov_name}\n${t('Fuera del ámbito elegido', 'Outside the selected area')}`
      } else if (lid === 'municipios') {
        const p = (o as unknown as Feature).properties
        const d = indice.get(p.mun_code)
        texto = d
          ? `${p.mun_name}\n${t('Nota', 'Score')} ${fmt.n(d.nota, 1)} · ${t('puesto', 'rank')} ${fmt.n(d.puesto)}${d.cumple ? '' : `\n${t('No cumple todos los filtros', 'Does not pass every filter')}`}`
          : `${p.mun_name}\n${t('Fuera del ámbito elegido', 'Outside the selected area')}`
      } else if (lid === 'top' || lid === 'columnas') {
        const f = o as unknown as FilaRanking
        texto = `#${f.ranking} ${f.mun_name}\n${t('Nota', 'Score')} ${fmt.n(f.puntuacion, 1)} · ${t('retorno', 'payback')} ${fmt.anios(f.retorno_anios)}`
      } else if (lid === 'movilidad') {
        const m = o as unknown as Movilidad['origenes'][number]
        texto = `${m.nombre}\n${fmt.n(m.personas)} ${t('trabajadores', 'workers')} (${fmt.pct(m.pct, 1)})`
      } else if (lid.startsWith('capa-')) {
        const def = CAPAS_PUNTOS.find((c) => `capa-${c.nombre}` === lid)
        texto = def ? def.texto(o as unknown as PuntoCapa, t) : ''
      }
      return texto ? { text: texto, className: 'tooltip-mapa' } : null
    },
    [indice, porProvincia, t],
  )

  const alHacerClic = useCallback(
    (info: PickingInfo) => {
      const o = info.object as Record<string, unknown> | undefined
      if (!o) return
      if (info.layer?.id === 'provincias') {
        // Encuadra la provincia entera (sin tapar los paneles), al menos a zoom de municipios
        const caja = cajas.get((o as unknown as FeatureProv).properties.prov_code)?.caja
        const m = mapa.current
        if (!caja || !m) return
        const cam = m.cameraForBounds(caja, { padding: { top: 60, bottom: 60, left: margenIzq, right: margenDer }, maxZoom: 8.6 })
        if (cam?.center) m.flyTo({ center: cam.center, zoom: Math.max(cam.zoom ?? 0, ZOOM_MUNICIPIOS + 0.2), duration: 1400 })
      } else if (info.layer?.id === 'municipios') setSeleccionado((o as unknown as Feature).properties.mun_code)
      else if (info.layer?.id === 'top' || info.layer?.id === 'columnas') setSeleccionado((o as unknown as FilaRanking).mun_code)
    },
    [setSeleccionado, cajas, margenIzq, margenDer],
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
        renderWorldCopies={false}
        fadeDuration={0}
        onLoad={alCargar}
        onZoom={(e) => setNivel(escalonZoom(e.viewState.zoom))}
        onMoveEnd={actualizarVista}
        attributionControl={{ compact: true }}
      >
        <Superposicion fijas={capasFijas} top={top} coordSel={coordSel} reloj={evaluacion} getTooltip={tooltip} onClick={alHacerClic} />
        <NavigationControl position="bottom-right" visualizePitch />
      </MapGL>
      <div className="mapa-vistas">
        <button onClick={() => mapa.current?.flyTo({ center: [VISTA_PENINSULA.longitude, VISTA_PENINSULA.latitude], zoom: VISTA_PENINSULA.zoom, duration: 1500 })}>
          {t('Península', 'Mainland')}
        </button>
        <button onClick={() => mapa.current?.flyTo({ center: [VISTA_CANARIAS.longitude, VISTA_CANARIAS.latitude], zoom: VISTA_CANARIAS.zoom, duration: 1500 })}>
          {t('Canarias', 'Canary Islands')}
        </button>
      </div>
      {!geoProv && <div className="mapa-cargando">{t('Cargando el mapa…', 'Loading the map…')}</div>}
      {cargandoMun && <div className="mapa-cargando mapa-cargando-esquina">{t('Cargando municipios…', 'Loading municipalities…')}</div>}
    </div>
  )
}
