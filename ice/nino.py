"""Estrategia ante El Niño: plan por hogar y aporte de todos los clientes, por escenarios.

Reglas para que las cifras aguanten a un jurado de generación:
- nunca una sola cifra: escenarios de adopción (config.ADOPCION);
- kW en la hora pico de todos a la vez, no picos individuales sumados;
- GWh con horizonte explícito (meses del episodio);
- sin la cifra real de clientes de EPM, todo se reporta por cada 100.000 hogares.
"""
from __future__ import annotations

import pandas as pd

from ice import config, pago

GRAVEDAD = 9.81
DENSIDAD_AGUA = 1000.0


def agua_m3(gwh: float) -> float:
    """Agua que se queda en el embalse: V = E / (ρ·g·H·η)."""
    julios = gwh * 1e6 * 3.6e6
    return julios / (DENSIDAD_AGUA * GRAVEDAD * config.CAIDA_M * config.EFICIENCIA_TURBINA)


def plan_por_hogar(recs: pd.DataFrame, hogares: pd.Index) -> pd.DataFrame:
    p = recs.groupby("id_hogar").agg(kwh_mes=("kwh_mes", "sum"), kw_punta=("kw_punta", "sum"),
                                     cop_mes=("cop_cliente_mes", "sum"), productos=("nombre", " · ".join))
    p = p.reindex(hogares)
    return p.fillna({"kwh_mes": 0.0, "kw_punta": 0.0, "cop_mes": 0.0, "productos": ""})


def promedio_por_cliente(plan: pd.DataFrame, estrato: pd.Series) -> dict:
    """Ahorro promedio por cliente (kW en punta y kWh/mes) sobre la base de clientes a la que se escala.

    Con la cifra de EPM por estrato, cada estrato pesa lo que pesa en EPM; sin ella, lo que pesa en
    la muestra. El tablero usa este promedio para recalcular los escenarios con otra adopción."""
    df = plan.join(estrato.rename("estrato")).assign(estrato=lambda d: d["estrato"].astype("Float64").fillna(-1))
    if config.CLIENTES_EPM_POR_ESTRATO:
        clientes = pd.Series(config.CLIENTES_EPM_POR_ESTRATO, dtype=float)
        base = "clientes residenciales de EPM, reponderados por estrato"
    else:
        total = config.CLIENTES_EPM_TOTAL or config.HOGARES_REFERENCIA
        clientes = df["estrato"].value_counts(normalize=True) * total
        base = ("clientes residenciales de EPM" if config.CLIENTES_EPM_TOTAL
                else f"por cada {config.HOGARES_REFERENCIA:,} hogares (falta la cifra de clientes de EPM)".replace(",", "."))
    medias = df.groupby("estrato")[["kwh_mes", "kw_punta"]].mean().reindex(clientes.index)
    medias = medias.fillna(df[["kwh_mes", "kw_punta"]].mean())   # estratos sin hogares en la muestra
    total = float(clientes.sum())
    return {"clientes": total, "base": base,
            "kw_punta": float((clientes * medias["kw_punta"]).sum() / total),
            "kwh_mes": float((clientes * medias["kwh_mes"]).sum() / total)}


def impacto(kw_punta: float, kwh_mes: float, clientes: float, adopcion: float,
            meses: int = config.MESES_EPISODIO) -> dict:
    """Un escenario: MW evitados en punta, GWh ahorrados en el episodio y agua que se queda en el embalse."""
    mw = clientes * kw_punta * adopcion / 1000
    gwh = clientes * kwh_mes * meses * adopcion / 1e6
    m3 = agua_m3(gwh)
    return {"adopcion": adopcion, "hogares_que_adoptan": round(clientes * adopcion),
            "mw_evitados_punta": round(mw, 2), "gwh_ahorrados": round(gwh, 3),
            "agua_m3": round(m3), "piscinas_olimpicas": round(m3 / config.PISCINA_OLIMPICA_M3)}


def escenarios(plan: pd.DataFrame, estrato: pd.Series) -> tuple[pd.DataFrame, str]:
    """MW evitados en punta, GWh ahorrados y agua, por escenario de adopción."""
    p = promedio_por_cliente(plan, estrato)
    filas = [impacto(p["kw_punta"], p["kwh_mes"], p["clientes"], a) for a in config.ADOPCION]
    return pd.DataFrame(filas), p["base"]


def consumo_hogar(v: pd.DataFrame) -> pd.DataFrame:
    """Consumo de cada hogar en las unidades del plan: kWh/mes y kW promedio en la hora pico."""
    return pd.DataFrame({"kwh_mes": v["kwh_mes"],
                         "kw_punta": v["kwh_dia"] * v["pct_punta"] / len(config.HORAS_PUNTA)}, index=v.index)


VARIANTES = ("Plan por hogar", "+ Coach hídrico para todos", "+ Efecto del prepago")


def variantes(plan: pd.DataFrame, consumo: pd.DataFrame, estrato: pd.Series, en_riesgo,
              efecto_coach: float = config.EFECTO_COACH, efecto_prepago: float = config.REDUCCION_PREPAGO_EVIDENCIA,
              adopciones=config.ADOPCION, meses: int = config.MESES_EPISODIO) -> tuple[pd.DataFrame, dict]:
    """El Niño en capas acumuladas, para que se vea de dónde sale cada MW:
    1. Plan por hogar: lo medido en las señales de cada hogar, en los que adoptan (adopción a).
    2. + Coach hídrico: le llega a TODOS sin pedirlo y baja `efecto_coach` del consumo que queda
       (Opower: 2 % en promedio).
    3. + Efecto del prepago: en los hogares de riesgo alto que adoptan, baja `efecto_prepago` de lo que queda
       (Ciudad del Cabo: ~13 %). Es el supuesto más lejano de estos datos: va de último.
    Cada capa se aplica sobre lo que dejó la anterior: el mismo kWh no se cuenta dos veces.
    Devuelve la tabla y los promedios por cliente con los que el tablero la recalcula con otra adopción."""
    s = promedio_por_cliente(plan, estrato)
    c = promedio_por_cliente(consumo, estrato)
    columnas = ["kwh_mes", "kw_punta"]
    resto = (consumo[columnas] - plan[columnas].reindex(consumo.index).fillna(0)).clip(lower=0)
    resto = resto.mul(consumo.index.isin(list(en_riesgo)).astype(float), axis=0)
    r = promedio_por_cliente(resto, estrato)
    efectos = {"coach": efecto_coach, "prepago": efecto_prepago, "clientes": s["clientes"], "base": s["base"],
               "ahorro_plan_por_cliente": {k: s[k] for k in columnas},
               "consumo_por_cliente": {k: c[k] for k in columnas},
               "consumo_restante_riesgo_alto_por_cliente": {k: r[k] for k in columnas}}
    filas = []
    for a in adopciones:
        capas = {k: capas_acumuladas(a, efectos, k) for k in columnas}
        for i, nombre in enumerate(VARIANTES):
            fila = impacto(capas["kw_punta"][i], capas["kwh_mes"][i], s["clientes"], 1.0, meses)
            fila.update({"adopcion": a, "variante": nombre, "hogares_que_adoptan": round(s["clientes"] * a)})
            filas.append(fila)
    return pd.DataFrame(filas)[["adopcion", "variante", "hogares_que_adoptan", "mw_evitados_punta", "gwh_ahorrados",
                                "agua_m3", "piscinas_olimpicas"]], efectos


def capas_acumuladas(adopcion: float, efectos: dict, columna: str) -> tuple[float, float, float]:
    """Ahorro promedio por cliente (kWh/mes o kW en punta) de cada capa acumulada, para una adopción."""
    plan = adopcion * efectos["ahorro_plan_por_cliente"][columna]
    coach = efectos["coach"] * (efectos["consumo_por_cliente"][columna] - plan)
    prepago = (adopcion * efectos["prepago"] * (1 - efectos["coach"])
               * efectos["consumo_restante_riesgo_alto_por_cliente"][columna])
    return plan, plan + coach, plan + coach + prepago


def riesgo_tarifario(modelo, sig: pd.DataFrame, f: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hogares en riesgo con cada alza: su P(mora) llega al doble de la mora promedio, o la factura
    nueva queda muy por encima de la más alta que han pagado a tiempo (señal de capacidad de pago).

    El margen evita confundir riesgo con inflación: las facturas recientes casi siempre son las más altas.

    Un alza nunca baja el riesgo de un hogar por debajo del que tiene sin alza. Si el modelo le da
    signo negativo al valor de la factura (pasa cuando se mueve junto con los kWh), su efecto no se
    usa y el riesgo por alza sale solo del criterio de capacidad de pago: no se inventa un efecto.
    """
    umbral = min(0.9, config.FACTOR_RIESGO_PREVALENCIA * float(f["mora"].mean()))
    max_a_tiempo = f[f["mora"] == 0].groupby("id_hogar")["valor_cop"].max().reindex(sig.index).fillna(0)
    sin_alza = pago.predecir(modelo, sig, 0.0)
    detalle, resumen = {}, []
    for alza in (0.0, *sorted(config.ALZAS_TARIFA)):   # sin alza: los que ya están en riesgo hoy
        p = pago.predecir(modelo, sig, alza).clip(lower=sin_alza)
        nuevo = sig["valor_ref_cop"] * (1 + alza)
        riesgo = (p >= umbral) | (nuevo > max_a_tiempo * (1 + config.MARGEN_CAPACIDAD))
        etiqueta = f"{alza:.0%}"
        detalle[f"prob_mora_alza_{etiqueta}"] = p.round(3)
        detalle[f"en_riesgo_alza_{etiqueta}"] = riesgo
        resumen.append({"alza_tarifa": alza, "hogares_en_riesgo": int(riesgo.sum()),
                        "pct_hogares": round(float(riesgo.mean()), 3)})
    return pd.DataFrame(detalle), pd.DataFrame(resumen)
