// Idioma de la web (español / inglés). Los textos se escriben en el propio
// componente como t('español', 'english'); los que vienen de la API (tipos de CPD,
// variables, partidas de gasto) se traducen aquí con tablas por clave.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import type { Dimension, Perfil, Rasgo } from './api'

export type Idioma = 'es' | 'en'

// Idioma actual a nivel de módulo: lo usa fmt (api.ts), que no es un componente
let actual: Idioma = 'es'
export const idiomaActual = () => actual

const CLAVE = 'atlas-cpd-idioma'

function inicial(): Idioma {
  try {
    const guardado = localStorage.getItem(CLAVE)
    if (guardado === 'es' || guardado === 'en') return guardado
  } catch {
    /* localStorage no disponible */
  }
  return 'es'
}

interface Ctx {
  idioma: Idioma
  setIdioma: (i: Idioma) => void
  t: (es: string, en: string) => string
}

const Contexto = createContext<Ctx | null>(null)

export function ProveedorIdioma({ children }: { children: ReactNode }) {
  const [idioma, setIdiomaBase] = useState<Idioma>(() => {
    actual = inicial()
    return actual
  })
  const setIdioma = useCallback((i: Idioma) => {
    actual = i
    setIdiomaBase(i)
    try {
      localStorage.setItem(CLAVE, i)
    } catch {
      /* sin persistencia */
    }
  }, [])
  useEffect(() => {
    document.documentElement.lang = idioma
    document.title =
      idioma === 'en' ? 'Atlas CPD · Data centre viability in Spain' : 'Atlas CPD · Viabilidad de centros de datos en España'
  }, [idioma])
  const valor = useMemo<Ctx>(() => ({ idioma, setIdioma, t: (es, en) => (idioma === 'en' ? en : es) }), [idioma, setIdioma])
  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>
}

export function useIdioma(): Ctx {
  const v = useContext(Contexto)
  if (!v) throw new Error('useIdioma fuera de ProveedorIdioma')
  return v
}

// --- Textos que llegan de la API -------------------------------------------------

const EN_DIMENSION: Record<Dimension, string> = {
  energia: 'Energy',
  conectividad: 'Connectivity',
  clima: 'Climate',
  agua: 'Water',
  riesgos: 'Risks',
  talento: 'Talent',
  logistica: 'Logistics',
  coste: 'Cost',
}
const ES_DIMENSION: Record<Dimension, string> = {
  energia: 'Energía',
  conectividad: 'Conectividad',
  clima: 'Clima',
  agua: 'Agua',
  riesgos: 'Riesgos',
  talento: 'Talento',
  logistica: 'Logística',
  coste: 'Coste',
}

const EN_TIPO: Record<string, { nombre: string; descripcion: string }> = {
  edge: {
    nombre: 'Edge',
    descripcion: 'Small and close to users: low latency for 5G, IoT and content. Connectivity and proximity to population matter most.',
  },
  empresa: {
    nombre: 'Enterprise',
    descripcion: 'In-house data centre of a medium or large company. A balance between cost, connectivity and available technical staff.',
  },
  colocation: {
    nombre: 'Colocation',
    descripcion: 'Rents space and power to many customers. Needs to be close to Internet exchange points and other data centres.',
  },
  hyperscale: {
    nombre: 'Hyperscale',
    descripcion: 'Large facility of a cloud provider. Grid capacity, cheap land, climate and water drive the decision.',
  },
  campus_ia: {
    nombre: 'AI campus',
    descripcion: 'Campus for training AI models on very high-density GPUs. Needs hundreds of MW, liquid cooling and renewable energy.',
  },
}

const EN_REFRIGERACION: Record<string, string> = {
  aire: 'air',
  evaporativa: 'evaporative',
  adiabatica: 'adiabatic',
  inmersion: 'immersion',
}

const EN_VARIABLE: Record<string, string> = {
  capacidad_max_nudo_50km_mw: 'Free grid capacity (≤50 km)',
  dist_subestacion_400kv_km: 'Distance to 400 kV substation',
  dist_subestacion_220kv_km: 'Distance to 220 kV substation',
  n_centrales_renovables_25km: 'Renewable plants (≤25 km)',
  pct_renovable_ccaa: '% renewable in the region',
  pct_ftth: '% fibre to the home',
  pct_5g: '% 5G coverage',
  dist_ixp_km: 'Distance to Internet exchange (IXP)',
  dist_amarre_cable_km: 'Distance to submarine cable',
  n_cpd_existente_50km: 'Existing data centres (≤50 km)',
  dias_media_bajo_18c_normal: 'Free-cooling days',
  dias_max_35c_normal: 'Days above 35 °C',
  temp_media_corr_c_normal: 'Mean temperature',
  estres_hidrico_score: 'Current water stress (0-5)',
  estres_hidrico_tendencial_2050_score: 'Water stress 2050 (0-5)',
  riesgo_sequia_score: 'Drought risk (0-5)',
  n_terremotos_m4_50km: 'M≥4 earthquakes (≤50 km)',
  riesgo_inundacion_fluvial_score: 'Flood risk (0-5)',
  pct_superficie_natura: '% land in Natura 2000',
  ocupados_cualificados_60km: 'Technicians and professionals (≤60 km)',
  pct_estudios_superiores: '% with higher education',
  parados_60km: 'Unemployed (≤60 km)',
  dist_salida_autopista_km: 'Distance to motorway',
  dist_aeropuerto_km: 'Distance to airport',
  dist_ferrocarril_mercancias_km: 'Distance to freight rail',
  precio_suelo_eur_m2: 'Land price (€/m²)',
  alquiler_mensual_eur: 'Housing rent (€/month)',
  coste_agua_eur_m3: 'Water cost (€/m³)',
  // Variables que solo usa E1
  capacidad_max_nudo_25km_mw: 'Free grid capacity (≤25 km)',
  dist_subestacion_132kv_km: 'Distance to 132 kV substation',
  n_subestaciones_220kv_25km: '220 kV substations (≤25 km)',
  n_subestaciones_400kv_25km: '400 kV substations (≤25 km)',
  dist_nudo_ree_km: 'Distance to REE grid node',
  temp_max_abs_corr_c_normal: 'Maximum temperature',
  humedad_media_pct_normal: 'Mean humidity',
  pct_cobertura_1gbps: '1 Gbps coverage',
  dist_puerto_km: 'Distance to port',
  poblacion: 'Population',
  densidad_hab_km2: 'Population density',
  renta_neta_media_persona: 'Mean income',
  ocupados_cualificados_30km: 'Qualified workers (≤30 km)',
  pct_ocupados_industria: '% employed in industry',
  trabajadores_habituales_zona: 'Workers commuting into the area',
  dist_cpd_existente_km: 'Distance to an existing data centre',
  lat: 'Latitude',
  lon: 'Longitude',
}

const EN_PARTIDA: Record<string, string> = {
  electricidad: 'electricity',
  agua: 'water',
  personal: 'staff',
  mantenimiento: 'maintenance',
}

export function useTraducciones() {
  const { idioma } = useIdioma()
  return useMemo(() => {
    const en = idioma === 'en'
    return {
      dimension: (d: Dimension) => (en ? EN_DIMENSION[d] : ES_DIMENSION[d]),
      tipoNombre: (p: Pick<Perfil, 'clave' | 'nombre'>) => (en ? EN_TIPO[p.clave]?.nombre : undefined) ?? p.nombre,
      tipoDescripcion: (p: Pick<Perfil, 'clave' | 'descripcion'>) => (en ? EN_TIPO[p.clave]?.descripcion : undefined) ?? p.descripcion,
      refrigeracion: (r: string) => (en ? EN_REFRIGERACION[r] : undefined) ?? r,
      variable: (columna: string, etiqueta: string) => (en ? EN_VARIABLE[columna] : undefined) ?? etiqueta,
      partida: (k: string) => (en ? EN_PARTIDA[k] : undefined) ?? k,
      // Descripción del modelo de series que manda la API (p. ej. "Holt-Winters amortiguado")
      modelo: (m: string | undefined) =>
        m && en
          ? m
              .replace('amortiguado', 'damped')
              .replace('estacionalidad 12 meses', '12-month seasonality')
              .replace('con constante sobre', 'with constant on')
              .replace('log(precio)', 'log(price)')
              .replace('log(demanda)', 'log(demand)')
              .replace(' sobre ', ' on ')
              .replace('grados-día, laborables y COVID', 'degree days, working days and COVID')
              .replace('Gradient boosting on la variación interanual', 'Gradient boosting on the year-on-year change')
              .replace('Ingenuo estacional (mismo mes del año anterior)', 'Seasonal naive (same month last year)')
              .replace('Suma de las previsiones de las comunidades', 'Sum of the regional forecasts')
              .replace('reconciliado', 'reconciled')
          : m,
      // La frase de un punto fuerte/débil viene en español de la API; en inglés se
      // compone con el nombre de la variable y su valor
      rasgo: (r: Rasgo, fmtN: (v: number | null, d?: number) => string) =>
        en && EN_VARIABLE[r.variable] ? `${EN_VARIABLE[r.variable]}: ${fmtN(r.valor, Math.abs(r.valor ?? 0) < 10 ? 1 : 0)}` : r.texto,
    }
  }, [idioma])
}
