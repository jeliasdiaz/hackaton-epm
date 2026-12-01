"""Variables por hogar a partir del consumo horario: nivel, carga base, punta, forma, tendencia y clima."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ice import config

HORAS_MES = 24 * 30.4


def dias_validos(ami: pd.DataFrame) -> pd.DataFrame:
    """Un renglón por hogar y día con suficientes horas y la ventana punta completa."""
    hora = ami["ts"].dt.hour
    en_punta = hora.isin(config.HORAS_PUNTA)
    d = pd.DataFrame({
        "id_hogar": ami["id_hogar"],
        "fecha": ami["ts"].dt.normalize(),
        "kwh": ami["kwh"],
        "kwh_punta": ami["kwh"].where(en_punta, 0.0),
        "kwh_sol": ami["kwh"].where(hora.isin(config.HORAS_SOL), 0.0),
        "horas_punta": en_punta.astype(int),
    })
    diario = d.groupby(["id_hogar", "fecha"]).agg(
        kwh=("kwh", "sum"), horas=("kwh", "size"), kwh_punta=("kwh_punta", "sum"),
        kwh_sol=("kwh_sol", "sum"), horas_punta=("horas_punta", "sum")).reset_index()
    diario = diario[(diario["horas"] >= config.MIN_HORAS_DIA) & (diario["horas_punta"] == len(config.HORAS_PUNTA))]
    return diario.assign(kwh_24=diario["kwh"] * 24 / diario["horas"])


def carga_base_w(ami: pd.DataFrame) -> pd.Series:
    """Consumo permanente: percentil 10 de la madrugada en ventanas de 30 días; mediana de las ventanas, en W."""
    m = ami[ami["ts"].dt.hour.isin(config.HORAS_BASE)]
    ventana = (m["ts"] - m["ts"].min()).dt.days // config.VENTANA_BASE_DIAS
    p = m.assign(ventana=ventana).groupby(["id_hogar", "ventana"])["kwh"].quantile(config.PERCENTIL_BASE / 100)
    return (p.groupby(level="id_hogar").median() * 1000).rename("base_w")


def perfil_horario(ami: pd.DataFrame) -> pd.DataFrame:
    """Consumo promedio por hora del día: hogares × 24."""
    return ami.assign(hora=ami["ts"].dt.hour).pivot_table(index="id_hogar", columns="hora", values="kwh", aggfunc="mean")


def consumo_mensual(ami: pd.DataFrame, temperatura: pd.DataFrame | None = None) -> pd.DataFrame:
    """kWh/día promedio y peso de la punta por hogar y mes, con la temperatura media del mes (para el tablero)."""
    diario = dias_validos(ami)
    d = diario.assign(mes=diario["fecha"].dt.to_period("M").astype(str))
    g = d.groupby(["id_hogar", "mes"])
    m = pd.DataFrame({"dias": g.size(), "kwh_dia": g["kwh_24"].mean(),
                      "pct_punta": g["kwh_punta"].sum() / g["kwh"].sum().replace(0, np.nan)}).reset_index()
    if temperatura is not None and len(temperatura):
        t = temperatura.assign(mes=pd.to_datetime(temperatura["fecha"]).dt.to_period("M").astype(str))
        m["temp_c"] = m["mes"].map(t.groupby("mes")["temp_c"].mean())
    return m


def mapa_hora_mes(ami: pd.DataFrame) -> pd.DataFrame:
    """kWh promedio por mes y hora del día de toda la muestra (meses × 24). Cada hogar pesa igual,
    aunque tenga menos horas medidas ese mes."""
    a = ami.assign(mes=ami["ts"].dt.to_period("M").astype(str), hora=ami["ts"].dt.hour)
    por_hogar = a.groupby(["id_hogar", "mes", "hora"])["kwh"].mean()
    return por_hogar.groupby(level=["mes", "hora"]).mean().unstack("hora").reindex(columns=range(24))


def _tendencia(diario: pd.DataFrame) -> pd.Series:
    """Consumo de los últimos 6 meses / mismos meses del año anterior (si hay al menos 4 meses comparables)."""
    m = diario.assign(periodo=diario["fecha"].dt.to_period("M")).groupby(
        ["id_hogar", "periodo"])["kwh_24"].mean().reset_index()
    ultimo = m["periodo"].max()
    recientes = m[m["periodo"] > ultimo - 6]
    anteriores = m[(m["periodo"] > ultimo - 18) & (m["periodo"] <= ultimo - 12)]
    anteriores = anteriores.assign(periodo=anteriores["periodo"] + 12)
    par = recientes.merge(anteriores, on=["id_hogar", "periodo"], suffixes=("", "_ant"))
    g = par.groupby("id_hogar")
    ratio = g["kwh_24"].mean() / g["kwh_24_ant"].mean()
    return ratio[g.size() >= 4]


def _sensibilidad_temp(diario: pd.DataFrame, temperatura: pd.DataFrame) -> pd.Series:
    """Pendiente kWh/día por °C de cada hogar (regresión simple contra la temperatura diaria)."""
    t = temperatura.set_index("fecha")["temp_c"]
    d = diario.assign(temp=diario["fecha"].map(t)).dropna(subset=["temp"])
    g = d.groupby("id_hogar")
    dx = d["temp"] - g["temp"].transform("mean")
    dy = d["kwh_24"] - g["kwh_24"].transform("mean")
    num = (dx * dy).groupby(d["id_hogar"]).sum()
    den = (dx**2).groupby(d["id_hogar"]).sum()
    return num / den.replace(0, np.nan)


def variables_hogar(ami: pd.DataFrame, temperatura: pd.DataFrame | None = None) -> pd.DataFrame:
    diario = dias_validos(ami)
    g = diario.groupby("id_hogar")
    v = pd.DataFrame({
        "dias_validos": g.size(),
        "kwh_dia": g["kwh_24"].mean(),
        "cv_diario": g["kwh_24"].std() / g["kwh_24"].mean(),
        "pct_punta": (diario["kwh_punta"] / diario["kwh"].replace(0, np.nan)).groupby(diario["id_hogar"]).mean(),
        "kwh_sol_dia": g["kwh_sol"].mean(),
    })
    v["kwh_mes"] = v["kwh_dia"] * 30.4
    v["base_w"] = carga_base_w(ami)
    v["pct_base"] = (v["base_w"] * 24 / 1000 / v["kwh_dia"]).clip(upper=1)

    perfil = perfil_horario(ami)
    v["factor_carga"] = perfil.mean(axis=1) / perfil.max(axis=1)
    v["pico_valle"] = perfil.max(axis=1) / perfil.min(axis=1).replace(0, np.nan)
    v["hora_pico"] = perfil.idxmax(axis=1)

    finde = diario["fecha"].dt.day_of_week >= 5
    v["ratio_finde"] = (diario[finde].groupby("id_hogar")["kwh_24"].mean()
                        / diario[~finde].groupby("id_hogar")["kwh_24"].mean())
    v["tendencia"] = _tendencia(diario)

    horas = ami.groupby("id_hogar").size()
    if "kvarh" in ami.columns:
        v["ratio_reactiva"] = ami.groupby("id_hogar")["kvarh"].sum() / ami.groupby("id_hogar")["kwh"].sum()
    if "kwh_exportada" in ami.columns:
        v["exporta_kwh_mes"] = ami.groupby("id_hogar")["kwh_exportada"].sum() / horas * HORAS_MES
    else:
        v["exporta_kwh_mes"] = 0.0
    if temperatura is not None and len(temperatura):
        v["sens_temp_kwh_c"] = _sensibilidad_temp(diario, temperatura)
    return v
