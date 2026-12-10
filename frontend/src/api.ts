// Tipos y llamadas a la API FastAPI (proyecto_3_cpd/api/main.py)
import { idiomaActual } from './idioma'

export const DIMENSIONES = [
  'energia',
  'conectividad',
  'clima',
  'agua',
  'riesgos',
  'talento',
  'logistica',
  'coste',
] as const
export type Dimension = (typeof DIMENSIONES)[number]

export const NOMBRE_DIMENSION: Record<Dimension, string> = {
  energia: 'Energía',
  conectividad: 'Conectividad',
  clima: 'Clima',
  agua: 'Agua',
  riesgos: 'Riesgos',
  talento: 'Talento',
  logistica: 'Logística',
  coste: 'Coste',
}

export interface Perfil {
  clave: string
  nombre: string
  descripcion: string
  potencia_ti_mw: number
  rango_mw: [number, number]
  densidad_kw_rack: number
  m2_parcela_por_mw: number
  tier: number
  refrigeracion: string
  pct_renovable_objetivo: number
  capex_meur_por_mw: number
  personal_por_mw: number
  personal_minimo: number
  ingreso_eur_kw_mes: number
  ocupacion: number
  vida_util_anios: number
  repercusion_energia: number
  pesos: Record<Dimension, number>
  n_racks: number
  superficie_parcela_m2: number
  personal: number
}

export interface Refrigeracion {
  clave: string
  pue_min: number
  pue_max: number
  wue_l_kwh: number
}

export interface TiposCPD {
  tipos: Perfil[]
  refrigeraciones: Refrigeracion[]
  dimensiones: Dimension[]
}

export type Cambios = Partial<{
  potencia_ti_mw: number
  densidad_kw_rack: number
  tier: number
  refrigeracion: string
  pct_renovable_objetivo: number
  capex_meur_por_mw: number
  ingreso_eur_kw_mes: number
  ocupacion: number
  vida_util_anios: number
  pesos: Record<string, number>
}>

export interface Filtros {
  ccaa: string[]
  provincias: string[]
  exigir_capacidad_red: boolean
  presupuesto_max_eur?: number | null
  retorno_max_anios?: number | null
  gasto_mensual_max_eur?: number | null
  min_cualificados_60km?: number | null
  alquiler_max_eur?: number | null
  estres_hidrico_max?: number | null
  ftth_min_pct?: number | null
  latencia_max_ms?: number | null
  poblacion_min?: number | null
  nota_min?: number | null // puntuación mínima 0-100
}

export interface Escenario {
  factor_precio_luz: number
  incremento_temp_c: number
  usar_modelos: boolean // modelos del grupo en el motor (B3, A3×A4, C1, B1)
}

// Lo que aportan los modelos del grupo a la ficha (core/modelos_grupo.py)
export interface AporteModelos {
  activos: boolean
  alquiler_nivel: string | null
  comparacion: { clave: string; modelo: string; base: number | null; con_modelos: number | null }[]
  disponibles: string[]
  d6?: {
    perfil: string
    aplica: boolean
    van_p10_eur: number
    van_p50_eur: number
    van_p90_eur: number
    prob_van_positivo: number
    anios_retorno: number
  }
  e1?: {
    prob_cpd_pu: number
    puesto: number
    de: number
    n_cpd_existentes: number
    razones: { variable: string; etiqueta: string; shap: number }[]
  }
  b1?: {
    cuenca: string
    prob_sequia: number
    pct_llenado_ultimo: number | null
    riesgo_hidrico: number
    nivel: string
    recomendacion: string
  }
  c1?: { alquiler_eur_m2: number; es_real: boolean; error_log_sd: number | null }
  b3?: {
    pue_aire_actual: number
    pue_aire_vida_util: number
    pue_aire_2050: number
    calentamiento_c: number
    dias_free_cooling: number
  }
  a1?: {
    ccaa: string
    anio_inicio: number
    anio_fin: number
    demanda_inicio_twh: number
    demanda_fin_twh: number
    crecimiento_pct: number
  }
}

export interface MotorModelos {
  disponibles: string[]
  precio: { bajo: number; medio: number; alto: number } | null
  clima: { vida_util: number; anio_2050: number } | null
}

export type FilaRanking = {
  ranking: number
  mun_code: string
  mun_name: string
  prov_name: string
  ccaa_name: string
  lat: number
  lon: number
  puntuacion: number
  pue: number
  potencia_red_mw: number
  capex_eur: number
  opex_mensual_eur: number
  retorno_anios: number | null
  van_eur: number
  cobertura_red: number
  n_filtros: number
  n_cumplidos: number
  cumple_todo: boolean
  filtros: Record<string, boolean>
} & Record<Dimension, number>

export interface Evaluacion {
  perfil: Perfil
  resumen: {
    evaluados: number
    cumplen_todo: number
    modo: 'cumplen' | 'mas_cercanos'
    filtros_activos: string[]
    puntuacion_media: number
    puntuacion_max: number
  }
  ranking: FilaRanking[]
  mapa: { mun_code: string[]; puntuacion: number[]; cumple: number[] }
}

export interface Rasgo {
  variable: string
  dimension: Dimension
  valor: number | null
  percentil: number
  texto: string
}

export interface Ficha {
  municipio: Record<string, string | number | null>
  puntuacion: number
  dimensiones: Record<Dimension, number>
  fortalezas: Rasgo[]
  debilidades: Rasgo[]
  costes: Record<string, unknown> & {
    pue: number
    energia_mwh: number
    potencia_red_mw: number
    agua_m3: number
    co2_t: number
    precio_kwh: number
    fuente_pue?: string
    fuente_precio?: string
    capex_eur: number
    opex_anual_eur: number
    opex_desglose: Record<string, number>
    ingresos_anual_eur: number
    flujo_anual_eur: number
    retorno_anios: number | null
    van_eur: number
    tir: number | null
    flujos: { anio: number; flujo: number; acumulado: number }[]
  }
  impacto: Record<string, number | null>
  perfil: Perfil
  modelos?: AporteModelos | null
}

export interface PuntoCapa {
  lat: number
  lon: number
  [k: string]: string | number | null
}
export interface Capa {
  nombre: string
  titulo: string
  n: number
  puntos: PuntoCapa[]
}

export interface Movilidad {
  zona: string
  destino: { lat: number; lon: number }
  origenes: { zona: string; nombre: string; lat: number; lon: number; personas: number; pct: number }[]
}

export interface SerieConIntervalo {
  fecha: string[]
  valor: number[]
  inferior: number[]
  superior: number[]
}

export interface PrevisionDemanda {
  ccaa: string
  modelo: string
  historico: { fecha: string[]; valor: number[] }
  prevision: SerieConIntervalo
  backtest: {
    meses: number
    fecha: string[]
    real: number[]
    prediccion: number[]
    mape_modelo: number
    mape_ingenuo: number
    mae_modelo: number
    mae_ingenuo: number
  }
  // Solo si viene del modelo A1 (varios modelos comparados por comunidad)
  fuente?: 'A1'
  comparativa?: {
    anios_seleccion: [number, number]
    anio_test: number
    ganador: string
    mape_por_modelo: Record<string, number>
    nombres: Record<string, string>
    // Error en el año de test del modelo antes de reconciliar, y método usado
    mape_test_sin_reconciliar?: number
    reconciliacion?: string | null
  }
  resumen: {
    ultimo_anio: number
    demanda_ultimo_anio_gwh: number
    demanda_final_gwh: number
    anio_final: number
    crecimiento_anual_pct: number
    aic: number | null
  }
}

export interface PrevisionPrecio {
  modelo: string
  historico: { fecha: string[]; valor: number[] }
  prevision: SerieConIntervalo
  backtest: {
    pliegues: { anio: number; fecha: string[]; real: number[]; prediccion: number[]; mae_modelo: number; mae_ingenuo: number }[]
    mae_modelo: number
    mae_ingenuo: number
  }
  resumen: { precio_medio_ultimo_anio: number; precio_medio_proximo_anio: number; aic: number }
}

export interface EscenariosPrecio {
  modelo: { nombre: string; test: { mae: number } }
  metodo: string
  historico: Record<string, number>
  escenarios: { anio: number[]; bajo: number[]; medio: number[]; alto: number[]; media: number[] }
  periodo_completo: { anios: string; bajo_p10: number; medio_p50: number; alto_p90: number }
  backtest: {
    resumen: Record<string, { n_cortes: number; mae_eur_mwh: Record<string, number>; cobertura_p10_p90_pct: number }>
    cortes: { anio: number; real: number; p10: number; p50: number; p90: number; ingenuo: number; dentro: boolean }[]
  }
}

// Resultados guardados de los modelos del plan (GET /api/modelos)
export interface ResultadoA1 {
  modelos: Record<string, string>
  test: { anio: number; mape_medio_ganadores: number; mape_medio_ingenuo: number; mejora_vs_ingenuo_pct: number }
  mape_seleccion_medio_por_modelo: Record<string, number>
  veces_ganador: Record<string, number>
  reconciliacion?: ReconciliacionA1
  por_ccaa: Record<
    string,
    {
      modelo: string
      mape_seleccion: number
      mape_test: number
      mape_test_reconciliado?: number
      mape_test_ingenuo: number
      mejora_vs_ingenuo_pct: number
      mape_seleccion_por_modelo: Record<string, number>
    }
  >
  semilla: number
  fecha_entrenamiento: string
}

export interface MapeReconciliacion {
  mape_espana: number
  mape_medio_comunidades: number
  mape_medio_todas: number
}

export interface ReconciliacionA1 {
  metodo: string
  nombre: string
  metodos: Record<string, string>
  regla: string
  anios_seleccion: [number, number]
  seleccion: Record<string, MapeReconciliacion>
  test: Record<string, MapeReconciliacion>
  anio_final: number
  espana_anio_final_gwh: { modelo_directo: number; suma_comunidades: number; reconciliada: number }
}

export interface ResultadoA3 {
  modelo: { nombre: string; test: { mae: number } }
  backtest: Record<string, { n_cortes: number; mae_eur_mwh: Record<string, number>; cobertura_p10_p90_pct: number }>
  parametros: { phi: number; phi_estacional: number; sigma_residuos: number; mediana_largo_plazo_eur_mwh: number; aic: number }
  periodo_completo: { anios: string; bajo_p10: number; medio_p50: number; alto_p90: number }
  cortes: { horizonte: number; anio: number; real: number; p10: number; p50: number; p90: number; ingenuo: number; media_3a: number; dentro: boolean }[]
  semilla: number
  fecha_entrenamiento: string
}

export interface MetricasA4 {
  mae: number
  rmse: number
  mape_pct: number
  r2: number
}

export interface ResultadoA4 {
  modelo: { nombre: string; val: MetricasA4; test: MetricasA4 }
  linea_base: { nombre: string; val: Record<string, MetricasA4>; test: Record<string, MetricasA4> }
  comparacion: Record<string, { val_mae: number; test_mae: number }>
  tramos: { train: string; val: string; test: string }
  n: { train: number; val: number; test: number; bandas: number; periodos: string }
  por_banda: Record<
    string,
    {
      a_eur_mwh: number
      b_spot: number
      b_spot_ant?: number
      precio_eur_mwh_p10: number
      precio_eur_mwh_p50: number
      precio_eur_mwh_p90: number
      factor_p10: number
      factor_p50: number
      factor_p90: number
    }
  >
  factor_referencia: {
    banda: string
    spot_a3_media_2026_2045: { p10: number; p50: number; p90: number }
    factor_p10: number
    factor_p50: number
    factor_p90: number
  }
  semilla: number
  fecha_entrenamiento: string
}

export interface ResultadosModelos {
  A1?: ResultadoA1
  A3?: ResultadoA3
  A4?: ResultadoA4
}

async function pedir<T>(url: string, cuerpo?: unknown): Promise<T> {
  const r = await fetch(url, {
    method: cuerpo === undefined ? 'GET' : 'POST',
    headers: cuerpo === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
  })
  if (!r.ok) {
    let detalle = r.statusText
    try {
      detalle = (await r.json()).detail ?? detalle
    } catch {
      /* respuesta sin JSON */
    }
    throw new Error(typeof detalle === 'string' ? detalle : JSON.stringify(detalle))
  }
  return r.json() as Promise<T>
}

export interface Peticion {
  tipo: string
  cambios: Cambios
  escenario: Escenario
}

export const api = {
  tipos: () => pedir<TiposCPD>('/api/tipos-cpd'),
  territorios: () =>
    pedir<{
      ccaa: { ccaa_code: string; ccaa_name: string }[]
      provincias: { prov_code: string; prov_name: string; ccaa_code: string }[]
    }>('/api/territorios'),
  variables: () =>
    pedir<{
      variables: {
        columna: string
        dimension: Dimension
        etiqueta: string
        mas_es_mejor: boolean
        descripcion: string
      }[]
    }>('/api/variables'),
  evaluar: (p: Peticion & { filtros: Filtros; limite: number }) =>
    pedir<Evaluacion>('/api/evaluar', p),
  // aporte_modelos: false se salta la comparación con/sin modelos (el simulador no la usa)
  ficha: (p: Peticion & { mun_code: string; aporte_modelos?: boolean }) => pedir<Ficha>('/api/ficha', p),
  motor: () => pedir<MotorModelos>('/api/modelos/motor'),
  comparar: (ps: (Peticion & { mun_code: string })[]) =>
    pedir<{ fichas: Ficha[] }>('/api/comparar', ps),
  buscar: (q: string) =>
    pedir<{
      resultados: {
        mun_code: string
        mun_name: string
        prov_name: string
        lat: number
        lon: number
        poblacion: number
      }[]
    }>(`/api/buscar?q=${encodeURIComponent(q)}`),
  geo: () => pedir<GeoJSON.FeatureCollection>('/api/geo/municipios'),
  geoMunicipiosProvincia: (prov: string) => pedir<GeoJSON.FeatureCollection>(`/api/geo/municipios/${prov}`),
  geoProvincias: () => pedir<GeoJSON.FeatureCollection>('/api/geo/provincias'),
  geoSinMunicipio: () => pedir<GeoJSON.FeatureCollection>('/api/geo/sin-municipio'),
  ciudades: () =>
    pedir<{ ciudades: { mun_code: string; mun_name: string; lat: number; lon: number; poblacion: number }[] }>('/api/ciudades'),
  capa: (nombre: string) => pedir<Capa>(`/api/capas/${nombre}`),
  movilidad: (code: string) => pedir<Movilidad>(`/api/movilidad/${code}`),
  precio: () =>
    pedir<{ fecha: string[]; medio: number[]; min: number[]; max: number[] }>(
      '/api/series/precio',
    ),
  demanda: (ccaa?: string) =>
    pedir<{ ccaa: string; comunidades: string[]; fecha: string[]; demanda_mwh: number[] }>(
      `/api/series/demanda${ccaa ? `?ccaa=${encodeURIComponent(ccaa)}` : ''}`,
    ),
  previsionDemanda: (ccaa: string) =>
    pedir<PrevisionDemanda>(`/api/previsiones/demanda?ccaa=${encodeURIComponent(ccaa)}`),
  previsionPrecio: () => pedir<PrevisionPrecio>('/api/previsiones/precio'),
  escenariosPrecio: () => pedir<EscenariosPrecio>('/api/previsiones/precio-escenarios'),
  modelos: () => pedir<ResultadosModelos>('/api/modelos'),
  catalogo: () =>
    pedir<{
      oro: Record<string, { archivo?: string; descripcion?: string; filas?: number; columnas?: Record<string, string> }>
      plata: { carpeta: string; tabla: string; filas: number; columnas: number; mb: number }[]
      calidad_municipios: { filas: number; columnas: number; pct_nulos: Record<string, number> }
    }>('/api/datos/catalogo'),
}

// --- Formato -------------------------------------------------------------------

// Los formateadores se crean una vez por idioma y número de decimales
const cacheNf = new Map<string, Intl.NumberFormat>()
const nf = (d: number) => {
  const en = idiomaActual() === 'en'
  const clave = `${en ? 'en' : 'es'}${d}`
  let f = cacheNf.get(clave)
  if (!f) {
    f = new Intl.NumberFormat(en ? 'en-GB' : 'es-ES', { maximumFractionDigits: d })
    cacheNf.set(clave, f)
  }
  return f
}

export const fmt = {
  n: (v: number | null | undefined, d = 0) => (v == null ? '—' : nf(d).format(v)),
  pct: (v: number | null | undefined, d = 0) => (v == null ? '—' : `${nf(d).format(v)} %`),
  eur: (v: number | null | undefined) => {
    if (v == null) return '—'
    const a = Math.abs(v)
    const en = idiomaActual() === 'en'
    if (a >= 1e9) return en ? `€${nf(2).format(v / 1e9)}bn` : `${nf(2).format(v / 1e9)} mil M€`
    if (a >= 1e6) return en ? `€${nf(1).format(v / 1e6)}M` : `${nf(1).format(v / 1e6)} M€`
    if (a >= 1e3) return en ? `€${nf(0).format(v / 1e3)}k` : `${nf(0).format(v / 1e3)} k€`
    return en ? `€${nf(0).format(v)}` : `${nf(0).format(v)} €`
  },
  anios: (v: number | null | undefined) => {
    const en = idiomaActual() === 'en'
    if (v == null) return en ? 'never' : 'nunca'
    return `${nf(1).format(v)} ${en ? 'years' : 'años'}`
  },
}
