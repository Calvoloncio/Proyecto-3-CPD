// Escalas de color compartidas por el mapa, la leyenda y los gráficos.
//
// Hay dos paletas: la normal y la de daltonismo (modo daltónico, botón de la
// cabecera). La de daltonismo evita los pares rojo/verde: usa azul/naranja para
// bueno/malo (Okabe-Ito, legible con deuteranopía, protanopía y tritanopía) y la
// rampa cividis en el mapa. Al cambiar de modo, la web se vuelve a pintar entera
// (ver daltonico.tsx), así que basta con leer los colores de aquí.
export type RGB = [number, number, number]

let daltonico = false
export const modoDaltonico = () => daltonico

// Rampa secuencial (oscuro = peor, claro = mejor), pensada para fondo oscuro.
const RAMPA_NORMAL: RGB[] = [
  [42, 21, 84],
  [88, 28, 135],
  [157, 46, 124],
  [219, 80, 90],
  [247, 137, 74],
  [252, 200, 96],
  [240, 249, 170],
]
// Cividis: diseñada para que la vean igual personas con y sin daltonismo
const RAMPA_DALTONICO: RGB[] = [
  [0, 34, 78],
  [35, 62, 108],
  [84, 89, 109],
  [124, 123, 120],
  [166, 157, 116],
  [212, 193, 96],
  [253, 234, 69],
]
const rampaActual = () => (daltonico ? RAMPA_DALTONICO : RAMPA_NORMAL)

export function rampa(t: number): RGB {
  const r = rampaActual()
  const x = Math.min(1, Math.max(0, t)) * (r.length - 1)
  const i = Math.min(r.length - 2, Math.floor(x))
  const f = x - i
  const a = r[i]
  const b = r[i + 1]
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]
}

export const rgb = (c: RGB, a = 1) => `rgba(${c.map(Math.round).join(',')},${a})`

export const gradienteCss = () => `linear-gradient(90deg, ${rampaActual().map((c) => rgb(c)).join(', ')})`

// --- Colores con significado -------------------------------------------------------

const SEMANTICO_NORMAL = { bien: '#34d399', mal: '#f87171', aviso: '#fbbf24' }
const SEMANTICO_DALTONICO = { bien: '#56b4e9', mal: '#e69f00', aviso: '#f0e442' }
// Se modifica en el sitio al cambiar de modo: los componentes leen COLOR.bien, etc.
export const COLOR = { ...SEMANTICO_NORMAL }

// Color por dimensión (radar, barras y chips)
const DIMENSION_NORMAL: Record<string, string> = {
  energia: '#fbbf24',
  conectividad: '#38bdf8',
  clima: '#67e8f9',
  agua: '#60a5fa',
  riesgos: '#f87171',
  talento: '#a78bfa',
  logistica: '#34d399',
  coste: '#f472b6',
}
// Okabe-Ito (8 colores distinguibles con daltonismo), aclarados para fondo oscuro
const DIMENSION_DALTONICO: Record<string, string> = {
  energia: '#f0e442',
  conectividad: '#56b4e9',
  clima: '#2fbf9a',
  agua: '#3d8fe0',
  riesgos: '#ff7a1a',
  talento: '#cc79a7',
  logistica: '#e69f00',
  coste: '#e5e7eb',
}
export const COLOR_DIMENSION: Record<string, string> = { ...DIMENSION_NORMAL }

// Refrigeración (página Fórmulas)
const REFRI_NORMAL: Record<string, string> = { aire: '#f87171', evaporativa: '#60a5fa', adiabatica: '#fbbf24', inmersion: '#2dd4bf' }
const REFRI_DALTONICO: Record<string, string> = { aire: '#e69f00', evaporativa: '#56b4e9', adiabatica: '#f0e442', inmersion: '#cc79a7' }
export const COLOR_REFRIGERACION: Record<string, string> = { ...REFRI_NORMAL }

// Reparto del gasto (barra apilada de la ficha)
const REPARTO_NORMAL = ['#fbbf24', '#60a5fa', '#a78bfa', '#f472b6', '#34d399']
const REPARTO_DALTONICO = ['#f0e442', '#56b4e9', '#cc79a7', '#e69f00', '#2fbf9a']
export const COLORES_REPARTO = [...REPARTO_NORMAL]

// Capas de puntos del mapa: en modo daltónico se cambian las que chocan
// (renovables verdes frente a terremotos rojos y subestaciones naranjas)
const CAPA_DALTONICO: Record<string, RGB> = {
  nudos_ree: [240, 228, 66],
  cpd_existentes: [86, 180, 233],
  ixp: [204, 121, 167],
  cables_submarinos: [47, 191, 154],
  subestaciones: [230, 159, 0],
  renovables: [61, 143, 224],
  terremotos: [255, 122, 26],
  aeropuertos: [226, 232, 240],
}
export const colorCapa = (nombre: string, normal: RGB): RGB => (daltonico ? (CAPA_DALTONICO[nombre] ?? normal) : normal)

export function setModoDaltonico(activo: boolean) {
  daltonico = activo
  Object.assign(COLOR, activo ? SEMANTICO_DALTONICO : SEMANTICO_NORMAL)
  Object.assign(COLOR_DIMENSION, activo ? DIMENSION_DALTONICO : DIMENSION_NORMAL)
  Object.assign(COLOR_REFRIGERACION, activo ? REFRI_DALTONICO : REFRI_NORMAL)
  COLORES_REPARTO.splice(0, COLORES_REPARTO.length, ...(activo ? REPARTO_DALTONICO : REPARTO_NORMAL))
}

// Municipios/provincias que no pasan los filtros: gris neutro y opaco, para que no
// se confunda con un hueco del mapa (fondo negro) ni con una nota baja (morado)
export const GRIS_DESCARTADO: [number, number, number, number] = [124, 130, 142, 215]
