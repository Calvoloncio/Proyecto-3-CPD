// Estado global de la web: tipo de CPD, parámetros, filtros, escenario y resultados.
import { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { api } from './api'
import type { Cambios, Escenario, Evaluacion, Ficha, Filtros, TiposCPD } from './api'

export const FILTROS_INICIALES: Filtros = {
  ccaa: [],
  provincias: [],
  exigir_capacidad_red: true,
}
export const ESCENARIO_INICIAL: Escenario = { factor_precio_luz: 1, incremento_temp_c: 0, usar_modelos: true }

interface Estado {
  tipos: TiposCPD | null
  tipo: string
  setTipo: (t: string) => void
  cambios: Cambios
  setCambios: (c: Cambios) => void
  filtros: Filtros
  setFiltros: (f: Filtros) => void
  escenario: Escenario
  setEscenario: (e: Escenario) => void
  evaluacion: Evaluacion | null
  cargando: boolean
  error: string | null
  seleccionado: string | null
  setSeleccionado: (code: string | null) => void
  ficha: Ficha | null
  cargandoFicha: boolean
}

const Ctx = createContext<Estado | null>(null)

export function ProveedorEstado({ children }: { children: ReactNode }) {
  const [tipos, setTipos] = useState<TiposCPD | null>(null)
  const [tipo, setTipoBase] = useState('hyperscale')
  const [cambios, setCambios] = useState<Cambios>({})
  const [filtros, setFiltros] = useState<Filtros>(FILTROS_INICIALES)
  const [escenario, setEscenario] = useState<Escenario>(ESCENARIO_INICIAL)
  const [evaluacion, setEvaluacion] = useState<Evaluacion | null>(null)
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [seleccionado, setSeleccionado] = useState<string | null>(null)
  const [ficha, setFicha] = useState<Ficha | null>(null)
  const [cargandoFicha, setCargandoFicha] = useState(false)

  useEffect(() => {
    api.tipos().then(setTipos).catch((e: Error) => setError(e.message))
  }, [])

  // Al cambiar de tipo se descartan los ajustes del tipo anterior
  const setTipo = (t: string) => {
    setTipoBase(t)
    setCambios({})
  }

  // Evaluación con espera de 250 ms para no lanzar una petición por cada tecla
  const peticion = useRef(0)
  useEffect(() => {
    const id = ++peticion.current
    setCargando(true)
    const t = setTimeout(() => {
      api
        .evaluar({ tipo, cambios, filtros, escenario, limite: 100 })
        .then((r) => {
          if (id === peticion.current) {
            setEvaluacion(r)
            setError(null)
          }
        })
        .catch((e: Error) => id === peticion.current && setError(e.message))
        .finally(() => id === peticion.current && setCargando(false))
    }, 250)
    return () => clearTimeout(t)
  }, [tipo, cambios, filtros, escenario])

  const peticionFicha = useRef(0)
  useEffect(() => {
    if (!seleccionado) {
      setFicha(null)
      return
    }
    const id = ++peticionFicha.current
    setCargandoFicha(true)
    const t = setTimeout(() => {
      api
        .ficha({ tipo, cambios, escenario, mun_code: seleccionado })
        .then((f) => id === peticionFicha.current && setFicha(f))
        .catch((e: Error) => id === peticionFicha.current && setError(e.message))
        .finally(() => id === peticionFicha.current && setCargandoFicha(false))
    }, 150)
    return () => clearTimeout(t)
  }, [seleccionado, tipo, cambios, escenario])

  const valor = useMemo<Estado>(
    () => ({
      tipos,
      tipo,
      setTipo,
      cambios,
      setCambios,
      filtros,
      setFiltros,
      escenario,
      setEscenario,
      evaluacion,
      cargando,
      error,
      seleccionado,
      setSeleccionado,
      ficha,
      cargandoFicha,
    }),
    [tipos, tipo, cambios, filtros, escenario, evaluacion, cargando, error, seleccionado, ficha, cargandoFicha],
  )
  return <Ctx.Provider value={valor}>{children}</Ctx.Provider>
}

export function useEstado(): Estado {
  const v = useContext(Ctx)
  if (!v) throw new Error('useEstado fuera de ProveedorEstado')
  return v
}
