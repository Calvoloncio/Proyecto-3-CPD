import { lazy, Suspense } from 'react'
import { BrowserRouter, NavLink, Route, Routes } from 'react-router-dom'
import { ProveedorEstado, useEstado } from './estado'
import { ProveedorIdioma, useIdioma, useTraducciones } from './idioma'
import { fmt } from './api'
import Explorador from './paginas/Explorador'

// El resto de páginas se cargan al abrirlas (el mapa es lo primero que se ve)
const Simulador = lazy(() => import('./paginas/Simulador'))
const Formulas = lazy(() => import('./paginas/Formulas'))
const Previsiones = lazy(() => import('./paginas/Previsiones'))
const DatosModelos = lazy(() => import('./paginas/DatosModelos'))

function SelectorIdioma() {
  const { idioma, setIdioma, t } = useIdioma()
  return (
    <div className="selector-idioma" role="group" aria-label={t('Idioma', 'Language')}>
      {(['es', 'en'] as const).map((i) => (
        <button key={i} className={idioma === i ? 'activo' : ''} aria-pressed={idioma === i} onClick={() => setIdioma(i)}>
          {i.toUpperCase()}
        </button>
      ))}
    </div>
  )
}

function Cabecera() {
  const { evaluacion } = useEstado()
  const { t } = useIdioma()
  const tr = useTraducciones()
  return (
    <header className="cabecera">
      <NavLink to="/" className="marca">
        <span className="logo" aria-hidden>
          <i /><i /><i />
        </span>
        <span>
          <b>Atlas CPD</b>
          <em>{t('Viabilidad de centros de datos en España', 'Data centre viability in Spain')}</em>
        </span>
      </NavLink>
      <nav>
        <NavLink to="/" end>{t('Explorador', 'Explorer')}</NavLink>
        <NavLink to="/simulador">{t('Simulador', 'Simulator')}</NavLink>
        <NavLink to="/previsiones">{t('Previsiones', 'Forecasts')}</NavLink>
        <NavLink to="/formulas">{t('Fórmulas', 'Formulas')}</NavLink>
        <NavLink to="/datos">{t('Modelos y datos', 'Models and data')}</NavLink>
      </nav>
      <div className="cabecera-dato">
        {evaluacion && (
          <>
            <b>{tr.tipoNombre(evaluacion.perfil)}</b> · {fmt.n(evaluacion.resumen.evaluados)} {t('municipios', 'municipalities')}
          </>
        )}
      </div>
      <SelectorIdioma />
    </header>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <ProveedorIdioma>
        <ProveedorEstado>
          <div className="app">
            <Cabecera />
            <Suspense fallback={<div className="pagina"><div className="esqueleto" style={{ height: 400, margin: 24 }} /></div>}>
              <Routes>
                <Route path="/" element={<Explorador />} />
                <Route path="/simulador" element={<Simulador />} />
                <Route path="/previsiones" element={<Previsiones />} />
                <Route path="/formulas" element={<Formulas />} />
                <Route path="/datos" element={<DatosModelos />} />
              </Routes>
            </Suspense>
          </div>
        </ProveedorEstado>
      </ProveedorIdioma>
    </BrowserRouter>
  )
}
