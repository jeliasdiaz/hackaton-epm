"""Temperatura diaria, para medir cuánto reacciona cada hogar al calor (lo que trae El Niño).

- Datos sintéticos: vienen en temperatura.csv.
- Datos reales: histórico público de Open-Meteo para Medellín, guardado en data/externos/.

A Open-Meteo solo se le envían fechas y coordenadas, nunca datos de EPM.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import requests

from ice import config

CACHE = Path("data/externos/temperatura_medellin.csv")
URL = "https://archive-api.open-meteo.com/v1/archive"


def _descargar(desde: pd.Timestamp, hasta: pd.Timestamp) -> pd.DataFrame:
    lat, lon = config.COORDENADAS_MEDELLIN
    hasta = min(hasta, pd.Timestamp.today().normalize() - pd.Timedelta(days=6))   # el archivo va ~5 días atrás
    r = requests.get(URL, timeout=30, params={
        "latitude": lat, "longitude": lon, "start_date": f"{desde:%Y-%m-%d}", "end_date": f"{hasta:%Y-%m-%d}",
        "daily": "temperature_2m_mean", "timezone": config.ZONA_HORARIA})
    r.raise_for_status()
    d = r.json()["daily"]
    return pd.DataFrame({"fecha": pd.to_datetime(d["time"]), "temp_c": d["temperature_2m_mean"]}).dropna()


def temperatura(tablas: dict[str, pd.DataFrame], ami: pd.DataFrame) -> pd.DataFrame | None:
    if "temperatura" in tablas:
        return tablas["temperatura"]
    desde, hasta = ami["ts"].min().normalize(), ami["ts"].max().normalize()
    if CACHE.exists():
        t = pd.read_csv(CACHE, parse_dates=["fecha"])
        if t["fecha"].min() <= desde and t["fecha"].max() >= hasta - pd.Timedelta(days=10):
            return t
    try:
        t = _descargar(desde, hasta)
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        t.to_csv(CACHE, index=False)
        return t
    except Exception as e:   # sin internet o API caída: se sigue sin la variable de clima
        print(f"Aviso: no se pudo traer la temperatura ({type(e).__name__}); se sigue sin sensibilidad al calor.")
        return None
