"""Prueba de escala: cuánto tarda todo el proceso con más hogares sintéticos.

Uso:  uv run python -m ice.escala --hogares 22 110 220 [--meses 18]

Genera los hogares en memoria, corre el pipeline completo (limpieza, variables, perfiles, usos, modelo de
mora con sus validaciones, ICE, portafolio, prepago, capa digital y El Niño) y escribe en una carpeta
temporal, nunca en salidas/. Imprime segundos y hogares por minuto. Con datos sintéticos: se puede pegar.

Ojo al leerlo: el pipeline entrena y valida el modelo cada vez. En producción se entrena una vez y cada
hogar nuevo solo se puntúa, que es mucho más rápido; y los hogares son independientes, así que se reparten
entre máquinas.
"""
from __future__ import annotations

import argparse
import tempfile
import time
from pathlib import Path

from ice import pipeline, sintetico
from ice.cargar import normalizar


def medir(n_hogares: int, meses: int = 18, semilla: int = 3) -> dict:
    t0 = time.perf_counter()
    tablas = normalizar(sintetico.generar_tablas(n_hogares=n_hogares, meses=meses, semilla=semilla, sucio=True))
    generar = time.perf_counter() - t0
    with tempfile.TemporaryDirectory() as carpeta:
        t1 = time.perf_counter()
        pipeline.correr_tablas(tablas, Path(carpeta), verbose=False)
        proceso = time.perf_counter() - t1
    filas_ami = int(len(tablas["ami"]))
    return {"hogares": n_hogares, "meses": meses, "lecturas_horarias": filas_ami,
            "segundos_generar": round(generar, 1), "segundos_proceso": round(proceso, 1),
            "hogares_por_minuto": round(n_hogares / proceso * 60)}


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--hogares", type=int, nargs="+", default=[22, 110, 220])
    a.add_argument("--meses", type=int, default=18)
    args = a.parse_args()
    for n in args.hogares:
        r = medir(n, args.meses)
        print(f"{r['hogares']} hogares × {r['meses']} meses ({r['lecturas_horarias']:,} lecturas horarias): "
              f"{r['segundos_proceso']} s de proceso → {r['hogares_por_minuto']:,} hogares por minuto".replace(",", "."))


if __name__ == "__main__":
    main()
