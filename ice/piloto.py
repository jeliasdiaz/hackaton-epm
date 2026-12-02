"""Piloto con grupo de control para comprobar el ahorro y el efecto del prepago (propuesta para EPM).

Diseño (docs/01, sección 14):
- Coach hídrico: hogares con medidor inteligente, sorteados en dos grupos del mismo tamaño. Uno recibe el
  coach y el otro no. Se comparan sus 3 meses del piloto contra sus 3 meses anteriores (diferencia en
  diferencias): así lo que cambia para todos (clima, tarifa, El Niño) se cancela.
- Prepago con crédito: hogares de riesgo alto que aceptan, sorteados en dos grupos; se compara la parte de
  facturas con mora de más de 15 días.

El tamaño de muestra sale de la fórmula clásica para dos grupos (alfa 5 %, potencia 80 %) con la variación
que tienen los propios hogares: el ahorro tiene que destacarse sobre ese ruido.
"""
from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd

from ice import config

ALFA, POTENCIA = 0.05, 0.80
MESES_PILOTO = 3
EFECTOS_COACH = (0.02, 0.05)       # 2 %: lo de Opower; 5 %: si el semáforo y la alerta suman más
REDUCCION_MORA_BUSCADA = 0.5       # ⚠️ supuesto: que el prepago con crédito baje a la mitad la mora de más de 15 días
EFECTO_DISENO_FACTURAS = 1.5       # ⚠️ las facturas de un mismo hogar se parecen: se infla la muestra


def _z(p: float) -> float:
    return NormalDist().inv_cdf(p)


def variacion_trimestral(mensual: pd.DataFrame, meses: int = MESES_PILOTO) -> float | None:
    """Desviación del cambio de consumo de cada hogar entre dos trimestres seguidos (log del cociente de su
    kWh/día promedio). Es el ruido contra el que tiene que destacarse el ahorro del coach."""
    cambios = []
    for _, g in mensual.sort_values(["id_hogar", "mes"]).groupby("id_hogar"):
        k = g["kwh_dia"].to_numpy(float)
        for i in range(meses, len(k) - meses + 1):
            antes, despues = k[i - meses:i].mean(), k[i:i + meses].mean()
            if antes > 0 and despues > 0:
                cambios.append(math.log(despues / antes))
    return float(np.std(cambios, ddof=1)) if len(cambios) > 2 else None


def hogares_por_grupo(sigma: float, efecto: float, alfa: float = ALFA, potencia: float = POTENCIA) -> int:
    """Hogares por grupo para ver un ahorro relativo `efecto` cuando el cambio de cada hogar varía `sigma`.
    Con control y diferencia en diferencias: n = 2 · (z_{1−α/2} + z_{potencia})² · σ² / efecto²."""
    return math.ceil(2 * (_z(1 - alfa / 2) + _z(potencia)) ** 2 * sigma ** 2 / efecto ** 2)


def facturas_por_grupo(p_base: float, reduccion: float, alfa: float = ALFA, potencia: float = POTENCIA) -> int:
    """Facturas por grupo para ver que la mora baja de p_base a p_base · (1 − reduccion) (dos proporciones)."""
    p1, p2 = p_base, p_base * (1 - reduccion)
    pm = (p1 + p2) / 2
    num = _z(1 - alfa / 2) * math.sqrt(2 * pm * (1 - pm)) + _z(potencia) * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    return math.ceil(num ** 2 / (p1 - p2) ** 2)


def tamano(mensual: pd.DataFrame, facturas: pd.DataFrame, en_riesgo) -> dict:
    """Cuántos hogares hacen falta en cada piloto (agregados: se pueden pegar en el chat)."""
    sigma = variacion_trimestral(mensual)
    salida: dict = {"meses": MESES_PILOTO, "alfa": ALFA, "potencia": POTENCIA}
    if sigma:
        salida["coach"] = {"sigma_cambio_trimestral": round(sigma, 3),
                           **{f"hogares_por_grupo_{round(e * 100)}pct": hogares_por_grupo(sigma, e)
                              for e in EFECTOS_COACH}}
    f = facturas.dropna(subset=["mora"])
    f = f[f["id_hogar"].isin(list(en_riesgo))]
    if len(f) and 0 < f["mora"].mean() < 1:
        p = float(f["mora"].mean())
        n_fact = facturas_por_grupo(p, REDUCCION_MORA_BUSCADA)
        salida["prepago"] = {"mora_base_riesgo_alto": round(p, 3), "reduccion_buscada": REDUCCION_MORA_BUSCADA,
                             "facturas_por_grupo": n_fact,
                             "hogares_por_grupo": math.ceil(n_fact / MESES_PILOTO * EFECTO_DISENO_FACTURAS)}
    return salida
