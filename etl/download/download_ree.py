"""Red Eléctrica (REData): demanda y generación por CCAA, y precio spot nacional.

- Demanda mensual por CCAA  -> serie temporal para el forecasting a 10 años.
- Estructura de generación renovable anual por CCAA -> % renovable.
- Generación mensual por tecnología por CCAA -> producción eléctrica disponible.
- Precio mercado spot horario (nacional) -> coste operativo (OPEX).
- Emisiones de CO2 y factor de emisión mensuales (nacional) -> huella de carbono.
Granularidad: CCAA (REE no publica datos por municipio).
"""

import calendar

from config.enums import Fuente
from config.settings import REE_ANIOS, REE_API_URL, REE_CCAA, REE_PENINSULAR_ID
from etl.download.http_utils import get_json, raw_dir, register, save_json


def _ree(categoria, widget, inicio, fin, trunc, geo_id=None):
    params = {"start_date": inicio, "end_date": fin, "time_trunc": trunc}
    if geo_id is not None:
        params.update(geo_trunc="electric_system", geo_limit="ccaa", geo_ids=geo_id)
    return get_json(REE_API_URL.format(categoria=categoria, widget=widget), params)


def main():
    out = raw_dir(Fuente.REE)
    files = []
    geo_ids = {**REE_CCAA, REE_PENINSULAR_ID: "Peninsular"}

    for anio in REE_ANIOS:
        ini, fin = f"{anio}-01-01T00:00", f"{anio}-12-31T23:59"
        for geo_id, nombre in geo_ids.items():
            for widget, cat, trunc in [
                ("evolucion", "demanda", "month"),
                ("estructura-renovables", "generacion", "year"),
                # producción por tecnología (todas): "producción eléctrica
                # disponible" y base para la huella de carbono por CCAA
                ("estructura-generacion", "generacion", "month"),
            ]:
                dest = out / cat / f"{widget}_{anio}_{geo_id}.json"
                if not dest.exists():
                    try:
                        save_json(
                            {
                                "geo_id": geo_id,
                                "ccaa": nombre,
                                "data": _ree(cat, widget, ini, fin, trunc, geo_id),
                            },
                            dest,
                        )
                    except Exception as e:  # p.ej. años sin datos para una CCAA
                        print(f"  ! {cat}/{widget} {anio} {nombre}: {e}")
                        continue
                files.append(dest)
        print(f"[ree] {anio}: demanda + renovables + generación por CCAA OK")

        # Emisiones de CO2 y factor de emisión (tCO2/MWh): REE solo lo da a nivel nacional
        # (por CCAA responde 502). Sirve para la huella de carbono del CPD.
        dest = out / "emisiones" / f"co2_{anio}.json"
        if not dest.exists():
            try:
                save_json(
                    _ree(
                        "generacion",
                        "no-renovables-detalle-emisiones-CO2",
                        ini,
                        fin,
                        "month",
                    ),
                    dest,
                )
            except Exception as e:
                print(f"  ! emisiones {anio}: {e}")
        if dest.exists():
            files.append(dest)

        # Precio spot: la API solo da resolución horaria y como máximo un mes natural
        # (el fin debe ser el último día a las 23:59; si cruza al mes siguiente da 400).
        for mes in range(1, 13):
            dest = out / "precios" / f"spot_{anio}_{mes:02d}.json"
            if not dest.exists():
                ini_m = f"{anio}-{mes:02d}-01T00:00"
                fin_m = f"{anio}-{mes:02d}-{calendar.monthrange(anio, mes)[1]}T23:59"
                try:
                    save_json(
                        _ree(
                            "mercados",
                            "precios-mercados-tiempo-real",
                            ini_m,
                            fin_m,
                            "hour",
                        ),
                        dest,
                    )
                except Exception as e:
                    print(f"  ! precios {anio}-{mes:02d}: {e}")
                    continue
            files.append(dest)

    register(
        Fuente.REE,
        REE_API_URL,
        files,
        "Demanda mensual, renovables anuales y generación mensual por tecnología por CCAA; "
        "precio spot horario y emisiones CO2 mensuales nacionales",
    )


if __name__ == "__main__":
    main()
