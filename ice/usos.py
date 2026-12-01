"""Usos finales estimados (las señales de NILM del portal) a partir del medidor general.

Cada hora de consumo se reparte, sin dejar sobrantes, en las categorías del reto:

- permanente: hasta la carga base del hogar (nevera y aparatos en espera);
- alta_potencia: picos muy por encima de lo típico de esa hora (ducha eléctrica, plancha, horno);
- motores: energía asociada a reactiva por encima de lo típico (lavadora y otros motores);
- iluminacion_tv: el aumento típico de la noche (aumento moderado, no picos);
- otros: lo que queda.

Por construcción, las cinco suman exactamente el consumo de cada hora: esa es la coherencia con
el total que pide el reto. Son señales, no certezas: con datos horarios no se identifican aparatos.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ice import config

COMPONENTES = ["permanente", "iluminacion_tv", "alta_potencia", "motores", "otros"]
HORAS_MES = 24 * 30.4


def estimar_usos(ami: pd.DataFrame, base_w: pd.Series) -> pd.DataFrame:
    """Reparte cada hora de consumo entre las categorías de uso."""
    kwh = ami["kwh"]
    hora = ami["ts"].dt.hour
    grupo = [ami["id_hogar"], hora]

    base = ami["id_hogar"].map(base_w / 1000).fillna(0.0)
    permanente = np.minimum(kwh, base)
    resto = kwh - permanente

    mediana = kwh.groupby(grupo).transform("median")
    mad = (kwh - mediana).abs().groupby(grupo).transform("median")
    umbral = np.maximum(mediana + config.UMBRAL_PICO_MAD * 1.4826 * mad, base + config.MIN_PICO_KWH)
    pico = kwh > umbral
    alta = np.minimum(np.where(pico, (kwh - mediana).clip(lower=0), 0.0), resto)
    resto = resto - alta

    if "kvarh" in ami.columns and ami["kvarh"].notna().any():
        q = ami["kvarh"].fillna(0.0)
        exceso_q = (q - q.groupby(grupo).transform("median")).clip(lower=0)
        motores = np.where(exceso_q > config.MIN_EXCESO_KVARH, exceso_q / config.TAN_PHI_MOTOR, 0.0)
        motores = np.minimum(motores, resto)
    else:
        motores = np.zeros(len(ami))
    resto = resto - motores

    noche = hora.isin(config.HORAS_NOCHE)
    tipico_noche = resto.where(noche).groupby(grupo).transform("median").fillna(0.0)
    iluminacion = np.where(noche, np.minimum(resto, tipico_noche), 0.0)
    otros = resto - iluminacion

    return pd.DataFrame({
        "id_hogar": ami["id_hogar"], "ts": ami["ts"], "total": kwh,
        "permanente": permanente, "iluminacion_tv": iluminacion, "alta_potencia": alta,
        "motores": motores, "otros": otros, "pico": pico, "bajo_base": kwh < base,
    })


def por_hogar(usos: pd.DataFrame) -> pd.DataFrame:
    """kWh/mes por categoría y su participación, más la parte que cae en horas punta."""
    g = usos.groupby("id_hogar")
    kwh_mes = g[COMPONENTES + ["total"]].mean() * HORAS_MES
    resumen = kwh_mes.add_suffix("_kwh_mes")
    for c in COMPONENTES:
        resumen[f"pct_{c}"] = (kwh_mes[c] / kwh_mes["total"]).round(3)
    punta = usos["ts"].dt.hour.isin(config.HORAS_PUNTA)
    for c in ("iluminacion_tv", "alta_potencia", "motores"):
        resumen[f"{c}_punta_kwh_mes"] = usos[c].where(punta, 0.0).groupby(usos["id_hogar"]).mean() * HORAS_MES
    return resumen


def coherencia(usos: pd.DataFrame) -> dict:
    """Chequeos de que las señales cuadran con el consumo total."""
    suma = usos[COMPONENTES].sum(axis=1)
    return {
        "max_diferencia_kwh": float((suma - usos["total"]).abs().max()),
        "componentes_negativos": int((usos[COMPONENTES] < -1e-9).sum().sum()),
        "pct_horas_bajo_carga_base": round(float(usos["bajo_base"].mean()), 3),
    }


def detectores(usos: pd.DataFrame, variables: pd.DataFrame) -> pd.DataFrame:
    """Marcas por hogar a partir de las señales (lo que la ficha le cuenta al cliente)."""
    dia = usos["ts"].dt.normalize()
    manana = usos["ts"].dt.hour.isin(config.HORAS_MANANA)
    pico_manana = (usos["pico"] & manana).groupby([usos["id_hogar"], dia]).any()
    frac_pico_manana = pico_manana.groupby(level="id_hogar").mean()

    g = usos.groupby("id_hogar")["ts"]
    semanas = ((g.max() - g.min()).dt.days / 7).clip(lower=1)
    horas_motor_semana = (usos["motores"] > 0).groupby(usos["id_hogar"]).sum() / semanas

    return pd.DataFrame({
        "carga_base_alta": variables["base_w"] > config.UMBRAL_BASE_ALTA_W,
        "ducha_electrica": frac_pico_manana >= config.UMBRAL_DUCHA_DIAS,
        "lavado_frecuente": horas_motor_semana >= config.UMBRAL_MOTOR_HORAS_SEMANA,
        "solar": variables.get("exporta_kwh_mes", pd.Series(0.0, index=variables.index)) > 1,
        "frac_mananas_con_pico": frac_pico_manana.round(3),
        "horas_motor_semana": horas_motor_semana.round(2),
    })


PARES_VERDAD = {   # detector -> columna de la verdad sintética
    "carga_base_alta": "nevera_vieja",
    "ducha_electrica": "ducha_electrica",
    "lavado_frecuente": "lavadora_frecuente",
    "solar": "solar",
}


def validar_detectores(det: pd.DataFrame, verdad: pd.DataFrame) -> pd.DataFrame:
    """Precisión y exhaustividad de cada detector contra la verdad conocida (solo datos sintéticos)."""
    v = verdad.set_index("id_hogar").reindex(det.index)
    filas = []
    for detector, columna in PARES_VERDAD.items():
        pred, real = det[detector].astype(bool), v[columna].astype(bool)
        vp, fp, fn = int((pred & real).sum()), int((pred & ~real).sum()), int((~pred & real).sum())
        filas.append({"detector": detector, "verdaderos": int(real.sum()), "acertados": vp,
                      "falsos_positivos": fp, "perdidos": fn,
                      "precision": round(vp / (vp + fp), 2) if vp + fp else None,
                      "exhaustividad": round(vp / (vp + fn), 2) if vp + fn else None})
    return pd.DataFrame(filas)
