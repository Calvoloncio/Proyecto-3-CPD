// Escalas de color compartidas por el mapa, la leyenda y los gráficos.
export type RGB = [number, number, number]

// Rampa secuencial (oscuro = peor, claro = mejor), pensada para fondo oscuro.
const RAMPA: RGB[] = [
  [42, 21, 84],
  [88, 28, 135],
  [157, 46, 124],
  [219, 80, 90],
  [247, 137, 74],
  [252, 200, 96],
  [240, 249, 170],
]

export function rampa(t: number): RGB {
  const x = Math.min(1, Math.max(0, t)) * (RAMPA.length - 1)
  const i = Math.min(RAMPA.length - 2, Math.floor(x))
  const f = x - i
  const a = RAMPA[i]
  const b = RAMPA[i + 1]
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]
}

export const rgb = (c: RGB, a = 1) => `rgba(${c.map(Math.round).join(',')},${a})`

export const GRADIENTE_CSS = `linear-gradient(90deg, ${RAMPA.map((c) => rgb(c)).join(', ')})`

// Color por dimensión (radar, barras y chips)
export const COLOR_DIMENSION: Record<string, string> = {
  energia: '#fbbf24',
  conectividad: '#38bdf8',
  clima: '#67e8f9',
  agua: '#60a5fa',
  riesgos: '#f87171',
  talento: '#a78bfa',
  logistica: '#34d399',
  coste: '#f472b6',
}

// Municipios/provincias que no pasan los filtros: gris neutro y opaco, para que no
// se confunda con un hueco del mapa (fondo negro) ni con una nota baja (morado)
export const GRIS_DESCARTADO: [number, number, number, number] = [124, 130, 142, 215]
