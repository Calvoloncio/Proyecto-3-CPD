// Capas de puntos opcionales del mapa (color, tamaño y texto). Van aparte del mapa
// para que la leyenda del Explorador no obligue a cargar MapLibre y deck.gl.
import { fmt } from '../api'
import type { PuntoCapa } from '../api'
import type { RGB } from './color'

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
