"""Prepago con crédito para los hogares de riesgo alto: simulación con su consumo real, día a día.

El plan (propuesta del equipo, ajustada):
1. Al empezar el mes, el hogar recarga su meta: la mediana de su consumo diario en sus meses anteriores
   (como la meta del programa transitorio de la CREG, Res. 101 120 de 2026) por los días del mes.
2. Cuando el saldo le alcanza para pocos días, se le avisa por la app.
3. Si se queda sin saldo, recibe un crédito de energía para los días que faltan: hasta su meta menos el
   ahorro objetivo, y nunca menos que su consumo permanente (la nevera). El crédito se paga en las
   recargas siguientes; no es un regalo, para que no convenga recargar poco a propósito.
4. Lo que pase del crédito se paga a la tarifa por un factor (supuesto nuestro, inspirado en ese programa
   de la CREG, que cobra de más el consumo sobre la meta).
5. Si el mes siguiente cierra por debajo de la meta, se le perdona parte del crédito: el premio por ahorrar.
6. La primera vez que se queda sin saldo, se le ofrece el diagnóstico de eficiencia (ver ice/portafolio.py).

Lo que no se sabe y se supone (ice/config.py): cuánto recarga, la meta de ahorro y cuánto baja el consumo
con prepago. Caso base: no baja (así se prueba que el crédito funciona solo); la evidencia (~13 % en el
experimento de Ciudad del Cabo) va como escenario. Los datos no traen prepago: es una simulación.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ice import config, features


def consumo_diario(ami: pd.DataFrame) -> pd.DataFrame:
    """kWh de cada hogar en cada día válido (escalado a 24 horas si faltó alguna)."""
    d = features.dias_validos(ami)
    return d[["id_hogar", "fecha", "kwh_24"]].rename(columns={"kwh_24": "kwh"}).reset_index(drop=True)


def metas(diario: pd.DataFrame, minimo_meses: int = config.MESES_HISTORIA_META) -> pd.Series:
    """Meta diaria de cada hogar en cada mes: la mediana del consumo diario promedio de sus meses ANTERIORES
    completos (sin mirar el mes que se simula). Sin suficiente historia, no hay meta y el mes no se simula."""
    d = diario.assign(mes=pd.to_datetime(diario["fecha"]).dt.to_period("M"))
    g = d.groupby(["id_hogar", "mes"])["kwh"]
    m = g.mean()[g.size() >= config.MIN_DIAS_MES]          # solo meses completos (los únicos que se simulan)
    previa = m.groupby(level="id_hogar", group_keys=False).apply(
        lambda s: s.shift(1).expanding(min_periods=minimo_meses).median())
    return previa.rename("meta_kwh_dia")


def simular(diario: pd.DataFrame, base_w: pd.Series, precio: pd.Series,
            reduccion: float = config.REDUCCION_PREPAGO, recarga: float = config.RECARGA_SOBRE_META,
            objetivo: float = config.AHORRO_OBJETIVO, factor: float = config.FACTOR_EXCESO,
            condonacion: float = config.CONDONACION_CREDITO, dias_alerta: int = config.DIAS_ALERTA_SALDO,
            hogares=None) -> pd.DataFrame:
    """Una fila por hogar y mes: recarga, día en que se acaba el saldo, crédito, exceso y dinero.

    reduccion: cuánto baja el consumo con prepago. recarga: fracción de la meta que recarga al empezar.
    objetivo: ahorro pedido sobre la meta. factor: multiplicador de la tarifa para el exceso.
    condonacion: parte del crédito que se perdona si el mes siguiente cumple la meta."""
    d = diario.assign(fecha=pd.to_datetime(diario["fecha"]))
    if hogares is not None:
        d = d[d["id_hogar"].isin(list(hogares))]
    d = d.assign(mes=d["fecha"].dt.to_period("M")).sort_values(["id_hogar", "fecha"])
    meta = metas(diario)
    filas = []
    for (h, mes), g in d.groupby(["id_hogar", "mes"], sort=True):
        md = meta.get((h, mes), np.nan)
        n = len(g)
        if pd.isna(md) or n < config.MIN_DIAS_MES:
            continue
        real = g["kwh"].to_numpy(float)
        c = real * (1 - reduccion)                       # consumo con prepago
        cum = np.cumsum(c)
        saldo0 = md * n * recarga
        meta_mes = md * n * (1 - objetivo)
        minimo = float(base_w.get(h, 0.0) or 0.0) * 24 / 1000   # kWh/día de lo que nunca se apaga
        restante = saldo0 - cum
        agotado = np.flatnonzero(restante < 0)
        dia = int(agotado[0]) + 1 if len(agotado) else None   # día del mes (1..n) en que se acaba el saldo
        alerta = np.flatnonzero((restante < dias_alerta * md) & (restante >= 0))
        necesidad = max(0.0, float(cum[-1] - saldo0))
        dias_restantes = n - dia + 1 if dia else 0           # incluye el día en que se acabó
        credito_disp = max(md * (1 - objetivo), minimo) * dias_restantes
        credito = min(necesidad, credito_disp)
        exceso = necesidad - credito
        p = float(precio.get(h, np.nan))
        filas.append({
            "id_hogar": h, "mes": str(mes), "dias": n, "meta_kwh_dia": md, "recarga_kwh": saldo0,
            "consumo_sin_prepago_kwh": float(real.sum()), "consumo_kwh": float(cum[-1]),
            "ahorro_kwh": float(real.sum() - cum[-1]), "dia_alerta": int(alerta[0]) + 1 if len(alerta) else None,
            "dia_sin_saldo": dia, "dias_con_credito": dias_restantes, "credito_kwh": credito, "exceso_kwh": exceso,
            "minimo_kwh_dia": minimo, "cumple_meta": bool(cum[-1] <= meta_mes), "precio_kwh": p,
            "credito_cop": credito * p, "recargo_exceso_cop": exceso * p * (factor - 1),
        })
    sim = pd.DataFrame(filas)
    if sim.empty:
        return sim
    # Premio: si el mes siguiente cumple la meta, se perdona parte del crédito del mes anterior
    credito_previo = sim.groupby("id_hogar")["credito_cop"].shift(1).fillna(0.0)
    sim["condonado_cop"] = np.where(sim["cumple_meta"], condonacion * credito_previo, 0.0)
    sim["costo_neto_epm_cop"] = sim["condonado_cop"] - sim["recargo_exceso_cop"]
    return sim


def por_hogar(sim: pd.DataFrame) -> pd.DataFrame:
    """Resumen de la simulación por hogar."""
    if sim.empty:
        return pd.DataFrame()
    g = sim.groupby("id_hogar")
    return pd.DataFrame({
        "meses": g.size(),
        "pct_meses_sin_saldo": g["dia_sin_saldo"].apply(lambda s: s.notna().mean()),
        "dia_sin_saldo_mediano": g["dia_sin_saldo"].median(),
        "meta_kwh_dia": g["meta_kwh_dia"].last(),
        "credito_kwh_mes": g["credito_kwh"].mean(),
        "exceso_kwh_mes": g["exceso_kwh"].mean(),
        "ahorro_kwh_mes": g["ahorro_kwh"].mean(),
        "pct_meses_cumple_meta": g["cumple_meta"].mean(),
        "costo_neto_epm_cop_mes": g["costo_neto_epm_cop"].mean(),
        "precio_kwh": g["precio_kwh"].last(),
    })


def totales(sim: pd.DataFrame) -> dict:
    """Agregados de toda la simulación (se pueden pegar en el chat: no traen valores de ningún hogar)."""
    if sim.empty:
        return {"hogares": 0}
    sin_saldo = sim["dia_sin_saldo"].notna()
    return {
        "hogares": int(sim["id_hogar"].nunique()), "meses_simulados": int(len(sim)),
        "pct_meses_sin_saldo": round(float(sin_saldo.mean()), 3),
        "dia_sin_saldo_mediano": float(sim.loc[sin_saldo, "dia_sin_saldo"].median()) if sin_saldo.any() else None,
        "pct_meses_con_exceso": round(float((sim["exceso_kwh"] > 0).mean()), 3),
        "credito_kwh_por_hogar_mes": round(float(sim["credito_kwh"].mean()), 2),
        "exceso_kwh_por_hogar_mes": round(float(sim["exceso_kwh"].mean()), 2),
        "ahorro_kwh_por_hogar_mes": round(float(sim["ahorro_kwh"].mean()), 2),
        "pct_meses_cumple_meta": round(float(sim["cumple_meta"].mean()), 3),
        "costo_neto_epm_cop_por_hogar_mes": round(float(sim["costo_neto_epm_cop"].mean())),
    }
