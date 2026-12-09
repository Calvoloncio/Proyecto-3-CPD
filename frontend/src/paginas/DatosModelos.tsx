// Modelos y datos: arquitectura, fichas de modelos, variables, catálogo y calidad.
import { useEffect, useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, DIMENSIONES, fmt, NOMBRE_DIMENSION } from '../api'
import type { PrevisionDemanda, PrevisionPrecio } from '../api'
import { COLOR_DIMENSION } from '../componentes/color'
import EntregasModelos from '../componentes/EntregasModelos'

const TT = { background: '#0f172a', border: '1px solid #1e293b', borderRadius: 8 }

type Catalogo = Awaited<ReturnType<typeof api.catalogo>>
type Variables = Awaited<ReturnType<typeof api.variables>>['variables']

const CARPETAS: Record<string, string> = {
  '00_maestro': 'Maestro de municipios',
  '01_demografia': 'Demografía',
  '02_socioeconomico': 'Socioeconomía',
  '03_energia': 'Energía',
  '04_agua': 'Agua',
  '05_clima': 'Clima',
  '06_telecomunicaciones': 'Telecomunicaciones',
  '07_logistica': 'Logística',
  '08_riesgos': 'Riesgos',
  '09_ambiental': 'Medio ambiente',
}

interface Modelo {
  nombre: string
  estado: 'produccion' | 'entrenado' | 'pendiente'
  tipo: string
  objetivo: string
  entrada: string
  validacion: string
  metrica?: string
}

export default function DatosModelos() {
  const [cat, setCat] = useState<Catalogo | null>(null)
  const [vars, setVars] = useState<Variables>([])
  const [demanda, setDemanda] = useState<PrevisionDemanda | null>(null)
  const [precio, setPrecio] = useState<PrevisionPrecio | null>(null)

  useEffect(() => {
    api.catalogo().then(setCat)
    api.variables().then((v) => setVars(v.variables))
    api.previsionDemanda('España').then(setDemanda)
    api.previsionPrecio().then(setPrecio)
  }, [])

  const totalPlata = useMemo(
    () => cat?.plata.reduce((a, t) => ({ filas: a.filas + t.filas, mb: a.mb + t.mb }), { filas: 0, mb: 0 }),
    [cat],
  )
  const nulos = useMemo(
    () =>
      Object.entries(cat?.calidad_municipios.pct_nulos ?? {})
        .slice(0, 15)
        .map(([col, pct]) => ({ col, pct })),
    [cat],
  )

  const modelos: Modelo[] = [
    {
      nombre: 'Puntuación de viabilidad',
      estado: 'produccion',
      tipo: 'Multicriterio ponderado (percentiles + pesos por tipo de CPD)',
      objetivo: 'Nota 0–100 de cada municipio para cada tipo de CPD',
      entrada: `${vars.length || 27} variables en 8 dimensiones`,
      validacion: 'Comprobación con los 106 CPD que ya existen (ver tarjeta del Random Forest)',
    },
    {
      nombre: 'Modelo económico',
      estado: 'produccion',
      tipo: 'Ecuaciones de costes: PUE, CAPEX, OPEX, VAN, TIR',
      objetivo: 'Inversión, gasto mensual y retorno por municipio',
      entrada: 'Clima, precio del suelo, agua y luz (Eurostat)',
      validacion: 'Retornos de 7–10 años, en línea con el sector',
    },
    {
      nombre: 'Demanda eléctrica',
      estado: 'entrenado',
      tipo: demanda?.modelo ?? 'ETS Holt-Winters',
      objetivo: 'Demanda mensual por comunidad a 10 años',
      entrada: 'REE, demanda mensual por CCAA 2015–2025',
      validacion: 'Backtest 24 meses frente a modelo ingenuo estacional',
      metrica: demanda ? `MAPE ${fmt.n(demanda.backtest.mape_modelo, 2)} % (ingenuo ${fmt.n(demanda.backtest.mape_ingenuo, 2)} %)` : undefined,
    },
    {
      nombre: 'Precio de la luz',
      estado: 'entrenado',
      tipo: precio?.modelo ?? 'SARIMA',
      objetivo: 'Precio mayorista mensual a 3 años',
      entrada: 'OMIE, precio medio mensual 2015–2025',
      validacion: 'Backtest de origen móvil (3 años)',
      metrica: precio ? `MAE ${fmt.n(precio.backtest.mae_modelo, 1)} €/MWh (ingenuo ${fmt.n(precio.backtest.mae_ingenuo, 1)})` : undefined,
    },
    {
      nombre: 'Random Forest PU',
      estado: 'pendiente',
      tipo: 'Positive-Unlabeled learning con Random Forest + SHAP',
      objetivo: 'Probabilidad de que un municipio «se parezca» a donde ya hay CPD',
      entrada: '106 CPD existentes como positivos, el resto sin etiqueta',
      validacion: 'Validación cruzada agrupada por provincia',
    },
    {
      nombre: 'Imputación del alquiler',
      estado: 'pendiente',
      tipo: 'Random Forest de regresión',
      objetivo: 'Alquiler de los municipios sin dato del Mitma',
      entrada: 'Renta, población, densidad, provincia',
      validacion: 'K-fold, MAE en €/mes',
    },
  ]

  return (
    <div className="pagina pagina-lectura">
      <header className="cab-lectura">
        <span className="antetitulo">Transparencia</span>
        <h1>Modelos y datos</h1>
        <p>De dónde sale cada número: la arquitectura del data lake, los modelos con su validación y la calidad de los datos.</p>
      </header>

      <section className="tarjeta">
        <h2>Arquitectura</h2>
        <div className="flujo">
          {[
            ['Fuentes', '~25 organismos', 'INE, REE, AEMET, CNMC, MITECO, Mitma, OSM, PeeringDB…'],
            ['Bronce', 'data/raw', 'Ficheros originales, nunca se modifican'],
            ['Plata', `${cat?.plata.length ?? '…'} tablas`, `${fmt.n(totalPlata?.filas)} filas limpias, parquet zstd`],
            ['Oro', `${fmt.n(cat?.calidad_municipios.filas)} × ${cat?.calidad_municipios.columnas ?? '…'}`, 'Una fila por municipio, lista para el modelo'],
            ['API', 'FastAPI', 'Puntuación, costes y previsiones al momento'],
            ['Web', 'React + deck.gl', 'Mapa, simulador y fórmulas'],
          ].map(([t, s, d], i) => (
            <div key={t} className="flujo-paso" style={{ animationDelay: `${i * 90}ms` }}>
              <b>{t}</b>
              <em>{s}</em>
              <span>{d}</span>
            </div>
          ))}
        </div>
      </section>

      <h2 className="titulo-seccion">Modelos</h2>
      <div className="modelos">
        {modelos.map((m) => (
          <article key={m.nombre} className={`modelo ${m.estado}`}>
            <header>
              <h3>{m.nombre}</h3>
              <span className={`estado ${m.estado}`}>
                {m.estado === 'produccion' ? 'En uso' : m.estado === 'entrenado' ? 'Entrenado' : 'Pendiente'}
              </span>
            </header>
            <dl>
              <dt>Tipo</dt><dd>{m.tipo}</dd>
              <dt>Objetivo</dt><dd>{m.objetivo}</dd>
              <dt>Datos</dt><dd>{m.entrada}</dd>
              <dt>Validación</dt><dd>{m.validacion}</dd>
              {m.metrica && (<><dt>Resultado</dt><dd className="metrica-modelo">{m.metrica}</dd></>)}
            </dl>
          </article>
        ))}
      </div>
      <EntregasModelos />
      <section className="tarjeta">
        <h2>Variables de la puntuación</h2>
        <div className="variables">
          {DIMENSIONES.map((d) => (
            <div key={d} className="dimension">
              <h4 style={{ color: COLOR_DIMENSION[d] }}>{NOMBRE_DIMENSION[d]}</h4>
              <ul>
                {vars.filter((v) => v.dimension === d).map((v) => (
                  <li key={v.columna} title={v.descripcion || v.columna}>
                    <span>{v.etiqueta}</span>
                    <em>{v.mas_es_mejor ? '↑ mejor' : '↓ mejor'}</em>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <div className="rejilla-2">
        <section className="tarjeta">
          <h2>Catálogo de la capa Plata</h2>
          {cat ? (
            <table className="tabla tabla-compacta">
              <thead>
                <tr><th>Tema</th><th>Tabla</th><th>Filas</th><th>Col.</th><th>MB</th></tr>
              </thead>
              <tbody>
                {cat.plata.map((t) => (
                  <tr key={t.carpeta + t.tabla}>
                    <td>{CARPETAS[t.carpeta] ?? t.carpeta}</td>
                    <td><code>{t.tabla}</code></td>
                    <td>{fmt.n(t.filas)}</td>
                    <td>{t.columnas}</td>
                    <td>{fmt.n(t.mb, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="esqueleto" style={{ height: 400 }} />
          )}
        </section>
        <section className="tarjeta">
          <h2>Calidad: datos que faltan</h2>
          <p className="ayuda">Porcentaje de municipios sin dato en cada columna de la tabla Oro (las 15 con más huecos). En la puntuación, un dato que falta cuenta como neutro (percentil 50).</p>
          <ResponsiveContainer width="100%" height={430}>
            <BarChart data={nulos} layout="vertical" margin={{ left: 10 }}>
              <CartesianGrid stroke="rgba(255,255,255,.06)" horizontal={false} />
              <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fill: '#64748b', fontSize: 11 }} />
              <YAxis type="category" dataKey="col" tick={{ fill: '#cbd5e1', fontSize: 10 }} width={190} />
              <Tooltip contentStyle={TT} formatter={(v) => fmt.pct(Number(v), 1)} />
              <Bar dataKey="pct" fill="#f472b6" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </section>
      </div>
    </div>
  )
}
