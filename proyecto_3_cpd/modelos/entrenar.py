"""Entrena los modelos y guarda sus resultados en data/gold/modelos/<id>/.

Se entrenan en orden de dependencias (A4 usa A3; D6 usa A3, A4, B3 y C1):

    uv run python -m proyecto_3_cpd.modelos.entrenar          # todos
    uv run python -m proyecto_3_cpd.modelos.entrenar A1 A3    # solo algunos

C1 se entrena con notebooks/C1_alquiler.ipynb.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable

from proyecto_3_cpd.modelos import (
    a1_demanda,
    a3_precio,
    a4_precio_industrial,
    b1_sequia,
    b3_pue,
    d6_montecarlo,
    e1_pu,
)

MODELOS: dict[str, Callable[[], object]] = {
    "A1": a1_demanda.entrenar,
    "A3": a3_precio.entrenar,
    "A4": a4_precio_industrial.entrenar,  # necesita A3 entrenado
    "B1": b1_sequia.main,
    "B3": b3_pue.main,  # ~2 min
    "E1": e1_pu.main,
    "D6": d6_montecarlo.entrenar,  # necesita A3, A4, B3 y C1
}


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("ids", nargs="*", help=f"modelos a entrenar ({', '.join(MODELOS)})")
    ids = [i.upper() for i in p.parse_args(argv).ids] or list(MODELOS)
    for i in ids:
        if i not in MODELOS:
            p.error(f"modelo desconocido: {i}")
    for i in ids:
        t = time.time()
        print(f"[{i}] entrenando...")
        MODELOS[i]()
        print(f"[{i}] listo en {time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
