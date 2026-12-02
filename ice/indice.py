"""ICE: Índice de Comportamiento Energético, de 0 a 100 por hogar (alto = mejor).

- Subíndices con umbrales FIJOS, no comparando contra los otros 21: el ICE de un hogar no
  cambia cuando entra otro, y se calcula igual para un hogar nuevo (escalable).
- Pesos por impacto: cada palanca energética pesa según los kWh recuperables que tiene en la
  muestra; la salud de pago pesa una proporción fija y explícita (config.PESO_FINANCIERO).
- Sensibilidad: si los pesos se mueven ±20 %, ¿cambia el orden de los hogares? (tau de Kendall)

Se descartan pesos por PCA o entropía: premian lo que más varía, no lo que más importa, y con
22 hogares son inestables.
"""
from __future__ import annotations

import pandas as pd
from scipy.stats import kendalltau

from ice import config
from ice.features import HORAS_MES

SUBINDICES = ["s_base", "s_punta", "s_nivel", "s_tendencia", "s_pago"]
NOMBRES = {
    "s_base": "Consumo permanente",
    "s_punta": "Consumo en hora pico",
    "s_nivel": "Nivel frente a la subsistencia",
    "s_tendencia": "Tendencia anual",
    "s_pago": "Salud de pago",
}


def _escala(x: pd.Series, bueno: float, malo: float) -> pd.Series:
    """100 en el valor bueno, 0 en el malo, lineal en medio."""
    return (100 * (malo - x) / (malo - bueno)).clip(0, 100)


def subindices(variables: pd.DataFrame, prob_mora: pd.Series) -> pd.DataFrame:
    a = config.ANCLAS
    s = pd.DataFrame(index=variables.index)
    s["s_base"] = _escala(variables["base_w"], *a["s_base"])
    s["s_punta"] = _escala(variables["pct_punta"], *a["s_punta"])
    s["s_nivel"] = _escala(variables["kwh_mes"], *a["s_nivel"])
    s["s_tendencia"] = _escala(variables["tendencia"], *a["s_tendencia"]).fillna(50.0)   # sin año de historia: neutro
    p = prob_mora.reindex(s.index)
    s["s_pago"] = 100 * (1 - p.fillna(p.mean()))
    return s.round(1)


def potencial(variables: pd.DataFrame) -> pd.DataFrame:
    """kWh/mes recuperables por hogar con cada palanca energética (base de los pesos)."""
    a, fr, v = config.ANCLAS, config.FACTOR_RECUPERABLE, variables
    return pd.DataFrame({
        "s_base": (v["base_w"] - a["s_base"][0]).clip(lower=0) * HORAS_MES / 1000 * fr["s_base"],
        "s_punta": (v["pct_punta"] - a["s_punta"][0]).clip(lower=0) * v["kwh_mes"] * fr["s_punta"],
        "s_nivel": (v["kwh_mes"] - a["s_nivel"][0]).clip(lower=0) * fr["s_nivel"],
        "s_tendencia": ((v["tendencia"] - 1).clip(lower=0) * v["kwh_mes"]).fillna(0) * fr["s_tendencia"],
    })


def pesos_por_impacto(variables: pd.DataFrame) -> pd.Series:
    pot = potencial(variables).sum()
    energia = 1 - config.PESO_FINANCIERO
    pesos = energia * pot / pot.sum() if pot.sum() > 0 else pd.Series(energia / len(pot), index=pot.index)
    pesos["s_pago"] = config.PESO_FINANCIERO
    return pesos.round(4)


def calcular(sub: pd.DataFrame, pesos: pd.Series) -> pd.Series:
    return (sub[pesos.index] * pesos).sum(axis=1) / pesos.sum()


def sensibilidad(sub: pd.DataFrame, pesos: pd.Series, delta: float = config.SENSIBILIDAD_PESOS) -> tuple[pd.DataFrame, float]:
    """Mueve cada peso ±delta y mide cuánto cambia el orden de los hogares (1 = no cambia)."""
    base = calcular(sub, pesos)
    filas = []
    for k in pesos.index:
        for signo in (1, -1):
            w = pesos.copy()
            w[k] *= 1 + signo * delta
            tau = kendalltau(base, calcular(sub, w / w.sum())).statistic
            filas.append({"subindice": k, "cambio": f"{signo * delta:+.0%}", "kendall_tau": round(float(tau), 3)})
    tabla = pd.DataFrame(filas)
    return tabla, float(tabla["kendall_tau"].min())


def con_peso(sub: pd.DataFrame, pesos: pd.Series, subindice: str = "s_punta", peso: float = 0.20) -> dict:
    """¿Y si un subíndice pesara `peso`? Los demás se reparten el resto en la misma proporción. Devuelve cuánto
    cambia el orden de los hogares (tau de Kendall: 1 = igual) y el hogar que más puestos se mueve."""
    w = pesos.drop(subindice)
    w = w / w.sum() * (1 - peso)
    w[subindice] = peso
    base, nuevo = calcular(sub, pesos), calcular(sub, w[pesos.index])
    puestos = (base.rank(ascending=False) - nuevo.rank(ascending=False)).abs()
    return {"subindice": subindice, "peso_hoy": round(float(pesos[subindice]), 3), "peso_probado": peso,
            "kendall_tau": round(float(kendalltau(base, nuevo).statistic), 3),
            "max_puestos": int(puestos.max()), "hogares_que_se_mueven_mas_de_2": int((puestos > 2).sum())}


def tabla_ice(sub: pd.DataFrame, pesos: pd.Series, segmentos: pd.DataFrame) -> pd.DataFrame:
    """Entregable 2 del reto: ICE, subíndices y segmento por hogar."""
    t = sub.assign(ice=calcular(sub, pesos).round(1)).join(segmentos[["segmento"]])
    t["posicion"] = t["ice"].rank(ascending=False, method="min").astype(int)
    return t[["ice", "posicion", "segmento", *SUBINDICES]].sort_values("ice", ascending=False)
