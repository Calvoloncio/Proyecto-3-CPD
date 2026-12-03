import { lazy, Suspense } from 'react'
import { BrowserRouter, NavLink, Route, Routes } from 'react-router-dom'
import { ProveedorEstado, useEstado } from './estado'
import Explorador from './paginas/Explorador'

// El resto de páginas se cargan al abrirlas (el mapa es lo primero que se ve)
const Simulador = lazy(() => import('./paginas/Simulador'))
const Formulas = lazy(() => import('./paginas/Formulas'))
const Previsiones = lazy(() => import('./paginas/Previsiones'))
const DatosModelos = lazy(() => import('./paginas/DatosModelos'))

function Cabecera() {
  const { evaluacion } = useEstado()
  return (
    <header className="cabecera">
      <NavLink to="/" className="marca">
        <span className="logo" aria-hidden>
          <i /><i /><i />
        </span>
        <span>
          <b>Atlas CPD</b>
          <em>Viabilidad de centros de datos en España</em>
        </span>
      </NavLink>
      <nav>
        <NavLink to="/" end>Explorador</NavLink>
        <NavLink to="/simulador">Simulador</NavLink>
        <NavLink to="/previsiones">Previsiones</NavLink>
        <NavLink to="/formulas">Fórmulas</NavLink>
        <NavLink to="/datos">Modelos y datos</NavLink>
      </nav>
      <div className="cabecera-dato">
        {evaluacion && (
          <>
            <b>{evaluacion.perfil.nombre}</b> · {evaluacion.resumen.evaluados.toLocaleString('es-ES')} municipios
          </>
        )}
      </div>
    </header>
  )
}

export default function App() {
  return (
    <BrowserRouter>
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
    </BrowserRouter>
  )
}
