// Modo daltónico: paleta sin pares rojo/verde (ver componentes/color.ts).
// Se guarda en localStorage y marca <html data-daltonico> para el CSS.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { setModoDaltonico } from './componentes/color'
import { useIdioma } from './idioma'

const CLAVE = 'atlas-cpd-daltonico'

function inicial(): boolean {
  try {
    return localStorage.getItem(CLAVE) === '1'
  } catch {
    return false
  }
}

interface Ctx {
  daltonico: boolean
  setDaltonico: (v: boolean) => void
}

const Contexto = createContext<Ctx | null>(null)

export function ProveedorDaltonico({ children }: { children: ReactNode }) {
  const [daltonico, setBase] = useState<boolean>(() => {
    const v = inicial()
    setModoDaltonico(v)
    return v
  })
  const setDaltonico = useCallback((v: boolean) => {
    // La paleta se cambia antes de pintar para que todo salga ya con los colores nuevos
    setModoDaltonico(v)
    setBase(v)
    try {
      localStorage.setItem(CLAVE, v ? '1' : '0')
    } catch {
      /* sin persistencia */
    }
  }, [])
  useEffect(() => {
    if (daltonico) document.documentElement.dataset.daltonico = ''
    else delete document.documentElement.dataset.daltonico
  }, [daltonico])
  const valor = useMemo(() => ({ daltonico, setDaltonico }), [daltonico, setDaltonico])
  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>
}

export function useDaltonico(): Ctx {
  const v = useContext(Contexto)
  if (!v) throw new Error('useDaltonico fuera de ProveedorDaltonico')
  return v
}

export function BotonDaltonico() {
  const { daltonico, setDaltonico } = useDaltonico()
  const { t } = useIdioma()
  return (
    <button
      className={`boton-daltonico ${daltonico ? 'activo' : ''}`}
      aria-pressed={daltonico}
      onClick={() => setDaltonico(!daltonico)}
      title={t(
        'Modo daltónico: colores que se distinguen con cualquier tipo de daltonismo',
        'Colour-blind mode: colours that stay distinguishable with any type of colour blindness',
      )}
    >
      <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" />
        <circle cx="12" cy="12" r="3" />
      </svg>
      {t('Daltónico', 'Colour-blind')}
    </button>
  )
}
