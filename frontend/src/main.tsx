import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// Inter va empaquetada: así la web y los rótulos del mapa se ven igual en cualquier equipo
import '@fontsource-variable/inter'
import './index.css'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
