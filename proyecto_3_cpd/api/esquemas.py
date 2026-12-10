"""Esquemas de entrada de la API (validados con Pydantic)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from proyecto_3_cpd.core import recomendador
from proyecto_3_cpd.core.tipos_cpd import PerfilCPD, obtener_perfil


class CambiosPerfil(BaseModel):
    """Parámetros del CPD que el usuario puede cambiar (todos opcionales)."""

    potencia_ti_mw: float | None = Field(None, gt=0, le=1000)
    densidad_kw_rack: float | None = Field(None, gt=0, le=200)
    tier: int | None = Field(None, ge=1, le=4)
    refrigeracion: str | None = None
    pct_renovable_objetivo: float | None = Field(None, ge=0, le=100)
    capex_meur_por_mw: float | None = Field(None, gt=0, le=50)
    ingreso_eur_kw_mes: float | None = Field(None, ge=0, le=1000)
    ocupacion: float | None = Field(None, gt=0, le=1)
    vida_util_anios: int | None = Field(None, ge=5, le=40)
    pesos: dict[str, float] | None = None


class FiltrosEntrada(BaseModel):
    ccaa: list[str] = []
    provincias: list[str] = []
    exigir_capacidad_red: bool = True
    presupuesto_max_eur: float | None = Field(None, gt=0)
    retorno_max_anios: float | None = Field(None, gt=0)
    gasto_mensual_max_eur: float | None = Field(None, gt=0)
    min_cualificados_60km: float | None = Field(None, ge=0)
    alquiler_max_eur: float | None = Field(None, gt=0)
    estres_hidrico_max: float | None = Field(None, ge=0, le=5)
    ftth_min_pct: float | None = Field(None, ge=0, le=100)
    latencia_max_ms: float | None = Field(None, gt=0, le=100)
    poblacion_min: float | None = Field(None, ge=0)
    nota_min: float | None = Field(None, ge=0, le=100)


class EscenarioEntrada(BaseModel):
    factor_precio_luz: float = Field(1.0, gt=0, le=5)
    incremento_temp_c: float = Field(0.0, ge=-3, le=6)
    usar_modelos: bool = True  # modelos del grupo (B3, A3×A4, C1, B1) en el motor


class PeticionBase(BaseModel):
    tipo: str = "hyperscale"
    cambios: CambiosPerfil = CambiosPerfil()
    escenario: EscenarioEntrada = EscenarioEntrada()

    def perfil(self) -> PerfilCPD:
        return obtener_perfil(self.tipo, **self.cambios.model_dump(exclude_none=True))

    def escenario_core(self) -> recomendador.Escenario:
        return recomendador.Escenario(**self.escenario.model_dump())


class PeticionEvaluar(PeticionBase):
    filtros: FiltrosEntrada = FiltrosEntrada()
    limite: int = Field(50, ge=1, le=500)

    def filtros_core(self) -> recomendador.Filtros:
        return recomendador.Filtros(**self.filtros.model_dump())


class PeticionFicha(PeticionBase):
    mun_code: str = Field(..., min_length=5, max_length=5)
    # False = sin la comparación «sin modelos / con modelos» (más rápido)
    aporte_modelos: bool = True


Json = dict[str, Any]
