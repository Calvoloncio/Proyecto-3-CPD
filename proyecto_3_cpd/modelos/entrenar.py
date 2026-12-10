"""Entrena los modelos y guarda sus resultados en data/gold/modelos/<id>/.

Como data/ no se sube a git, cada uno regenera los resultados en su equipo:

    uv run python -m proyecto_3_cpd.modelos.entrenar          # todos
    uv run python -m proyecto_3_cpd.modelos.entrenar A1 A3    # solo algunos
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable
from typing import Any

from proyecto_3_cpd.modelos import (
    a1_demanda,
    a3_precio,
    a4_precio_industrial,
    d6_montecarlo,
)

MODELOS: dict[str, Callable[..., dict[str, Any]]] = {
    "A1": a1_demanda.entrenar,
    "A3": a3_precio.entrenar,
    "D6": d6_montecarlo.entrenar,
    "A4": a4_precio_industrial.entrenar,  # necesita A3 entrenado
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
