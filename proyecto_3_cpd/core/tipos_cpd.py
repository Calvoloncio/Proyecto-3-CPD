"""Tipos (tamaños) de CPD y sus parámetros por defecto.

Cada perfil fija valores de partida para el simulador y los pesos con los que se
puntúa un municipio. El usuario puede cambiar cualquier parámetro desde la web.

Los valores son supuestos de referencia del sector (informes públicos de Uptime
Institute, JLL, CBRE y Spain DC); están documentados en docs/modelo_costes.md y se
pueden ajustar aquí sin tocar el resto del código.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from enum import StrEnum
from typing import Any


class Refrigeracion(StrEnum):
    """Tipos de refrigeración que pide el enunciado."""

    AIRE = "aire"
    EVAPORATIVA = "evaporativa"
    ADIABATICA = "adiabatica"
    INMERSION = "inmersion"


class Dimension(StrEnum):
    """Dimensiones con las que se puntúa un municipio (0-100 cada una)."""

    ENERGIA = "energia"
    CONECTIVIDAD = "conectividad"
    CLIMA = "clima"
    AGUA = "agua"
    RIESGOS = "riesgos"
    TALENTO = "talento"
    LOGISTICA = "logistica"
    COSTE = "coste"


@dataclass(frozen=True)
class PerfilCPD:
    """Parámetros de un CPD. Son la entrada del simulador."""

    clave: str
    nombre: str
    descripcion: str
    # --- Infraestructura ---
    potencia_ti_mw: float  # potencia de los equipos de TI
    rango_mw: tuple[float, float]  # rango razonable para este tipo
    densidad_kw_rack: float  # kW por rack
    m2_parcela_por_mw: float  # superficie de parcela necesaria por MW de TI
    tier: int  # nivel de redundancia (I-IV)
    refrigeracion: Refrigeracion
    # --- Energía ---
    pct_renovable_objetivo: float  # % de energía renovable que se exige
    # --- Economía ---
    capex_meur_por_mw: float  # inversión en edificio + equipos por MW de TI (M€)
    personal_por_mw: float  # trabajadores por MW de TI
    personal_minimo: int  # plantilla mínima (turnos 24x7)
    ingreso_eur_kw_mes: float  # ingreso por kW de TI y mes (precio de mercado)
    ocupacion: float  # fracción de la capacidad vendida/usada
    vida_util_anios: int
    # Parte del coste eléctrico que se cobra a los clientes aparte del alquiler
    # (en colocation la energía se factura por separado, casi a coste).
    repercusion_energia: float = 0.9
    # --- Pesos de la puntuación (suman 1) ---
    pesos: dict[Dimension, float] = field(default_factory=dict)

    @property
    def n_racks(self) -> int:
        return max(1, round(self.potencia_ti_mw * 1000 / self.densidad_kw_rack))

    @property
    def superficie_parcela_m2(self) -> float:
        return self.potencia_ti_mw * self.m2_parcela_por_mw

    @property
    def personal(self) -> int:
        return max(
            self.personal_minimo, round(self.potencia_ti_mw * self.personal_por_mw)
        )

    def con_cambios(self, **cambios: Any) -> PerfilCPD:
        """Devuelve una copia con los parámetros indicados cambiados."""
        validos = {k: v for k, v in cambios.items() if v is not None}
        if "refrigeracion" in validos:
            validos["refrigeracion"] = Refrigeracion(validos["refrigeracion"])
        if "pesos" in validos:
            validos["pesos"] = normalizar_pesos(
                {Dimension(k): float(v) for k, v in validos["pesos"].items()}
            )
        return replace(self, **validos)

    def a_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["refrigeracion"] = self.refrigeracion.value
        d["pesos"] = {k.value: v for k, v in self.pesos.items()}
        d["rango_mw"] = list(self.rango_mw)
        d["n_racks"] = self.n_racks
        d["superficie_parcela_m2"] = self.superficie_parcela_m2
        d["personal"] = self.personal
        return d


def normalizar_pesos(pesos: dict[Dimension, float]) -> dict[Dimension, float]:
    """Completa las dimensiones que falten con 0 y hace que los pesos sumen 1."""
    completos = {d: max(0.0, pesos.get(d, 0.0)) for d in Dimension}
    total = sum(completos.values())
    if total <= 0:
        return {d: 1 / len(Dimension) for d in Dimension}
    return {d: v / total for d, v in completos.items()}


def _pesos(**p: float) -> dict[Dimension, float]:
    return normalizar_pesos({Dimension(k): v for k, v in p.items()})


PERFILES: dict[str, PerfilCPD] = {
    p.clave: p
    for p in [
        PerfilCPD(
            clave="edge",
            nombre="Edge",
            descripcion=(
                "Pequeño y cerca de los usuarios: baja latencia para 5G, IoT y "
                "contenidos. Lo que más pesa es la conectividad y estar cerca de la "
                "población."
            ),
            potencia_ti_mw=0.5,
            rango_mw=(0.1, 1.0),
            densidad_kw_rack=6,
            m2_parcela_por_mw=600,
            tier=2,
            refrigeracion=Refrigeracion.AIRE,
            pct_renovable_objetivo=50,
            capex_meur_por_mw=12.0,
            personal_por_mw=4.0,
            personal_minimo=3,
            ingreso_eur_kw_mes=260,
            ocupacion=0.75,
            vida_util_anios=15,
            pesos=_pesos(
                energia=0.10,
                conectividad=0.25,
                clima=0.05,
                agua=0.05,
                riesgos=0.10,
                talento=0.15,
                logistica=0.10,
                coste=0.20,
            ),
        ),
        PerfilCPD(
            clave="empresa",
            nombre="Empresa",
            descripcion=(
                "CPD propio de una empresa mediana o grande. Equilibrio entre coste, "
                "conectividad y personal técnico disponible."
            ),
            potencia_ti_mw=3,
            rango_mw=(1, 5),
            densidad_kw_rack=8,
            m2_parcela_por_mw=900,
            tier=3,
            refrigeracion=Refrigeracion.AIRE,
            pct_renovable_objetivo=60,
            capex_meur_por_mw=10.0,
            personal_por_mw=2.5,
            personal_minimo=6,
            ingreso_eur_kw_mes=190,
            ocupacion=0.80,
            vida_util_anios=20,
            pesos=_pesos(
                energia=0.15,
                conectividad=0.20,
                clima=0.10,
                agua=0.10,
                riesgos=0.10,
                talento=0.15,
                logistica=0.05,
                coste=0.15,
            ),
        ),
        PerfilCPD(
            clave="colocation",
            nombre="Colocation",
            descripcion=(
                "Alquila espacio y energía a muchos clientes. Necesita estar cerca de "
                "puntos neutros de Internet y de otros CPD."
            ),
            potencia_ti_mw=12,
            rango_mw=(5, 20),
            densidad_kw_rack=10,
            m2_parcela_por_mw=1500,
            tier=3,
            refrigeracion=Refrigeracion.ADIABATICA,
            pct_renovable_objetivo=80,
            capex_meur_por_mw=9.0,
            personal_por_mw=1.5,
            personal_minimo=12,
            ingreso_eur_kw_mes=170,
            ocupacion=0.85,
            vida_util_anios=20,
            pesos=_pesos(
                energia=0.20,
                conectividad=0.25,
                clima=0.10,
                agua=0.10,
                riesgos=0.10,
                talento=0.10,
                logistica=0.05,
                coste=0.10,
            ),
        ),
        PerfilCPD(
            clave="hyperscale",
            nombre="Hyperscale",
            descripcion=(
                "Gran centro de un proveedor de nube. Manda la capacidad eléctrica, el "
                "suelo barato, el clima y el agua."
            ),
            potencia_ti_mw=50,
            rango_mw=(20, 100),
            densidad_kw_rack=15,
            m2_parcela_por_mw=2500,
            tier=3,
            refrigeracion=Refrigeracion.ADIABATICA,
            pct_renovable_objetivo=100,
            capex_meur_por_mw=8.0,
            personal_por_mw=0.8,
            personal_minimo=30,
            ingreso_eur_kw_mes=125,
            ocupacion=0.90,
            vida_util_anios=25,
            pesos=_pesos(
                energia=0.30,
                conectividad=0.10,
                clima=0.15,
                agua=0.15,
                riesgos=0.10,
                talento=0.05,
                logistica=0.05,
                coste=0.10,
            ),
        ),
        PerfilCPD(
            clave="campus_ia",
            nombre="Campus IA",
            descripcion=(
                "Campus para entrenar modelos de IA con GPU de muy alta densidad. "
                "Necesita cientos de MW, refrigeración líquida y energía renovable."
            ),
            potencia_ti_mw=150,
            rango_mw=(100, 300),
            densidad_kw_rack=60,
            m2_parcela_por_mw=1800,
            tier=3,
            refrigeracion=Refrigeracion.INMERSION,
            pct_renovable_objetivo=100,
            capex_meur_por_mw=11.0,
            personal_por_mw=0.5,
            personal_minimo=50,
            ingreso_eur_kw_mes=150,
            ocupacion=0.90,
            vida_util_anios=20,
            pesos=_pesos(
                energia=0.35,
                conectividad=0.05,
                clima=0.20,
                agua=0.15,
                riesgos=0.10,
                talento=0.05,
                logistica=0.02,
                coste=0.08,
            ),
        ),
    ]
}


def obtener_perfil(clave: str, **cambios: Any) -> PerfilCPD:
    """Perfil por clave, con los cambios del usuario aplicados."""
    if clave not in PERFILES:
        raise KeyError(f"Tipo de CPD desconocido: {clave}. Opciones: {list(PERFILES)}")
    return PERFILES[clave].con_cambios(**cambios)
