"""Limpieza del consumo horario y reporte de calidad.

El reporte imprime SOLO metadatos y agregados de toda la muestra (conteos, porcentajes,
rangos de fechas): se puede pegar en el chat con Claude sin exponer datos de ningún hogar.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ice import config
from ice.esquema import ESQUEMA


def limpiar_ami(ami: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Quita duplicados y errores de medición; los negativos pasan a energía exportada."""
    n0 = len(ami)
    duplicados = int(ami.duplicated(["id_hogar", "ts"]).sum())
    ami = ami.drop_duplicates(["id_hogar", "ts"], keep="first")
    p99 = ami.groupby("id_hogar")["kwh"].transform(lambda s: s.quantile(0.99))
    error = (ami["kwh"] > config.MAX_KWH_HORA) | (ami["kwh"] > config.FACTOR_ATIPICO_P99 * p99)
    errores = int(error.sum())
    ami = ami.assign(kwh=ami["kwh"].mask(error))
    negativos = int((ami["kwh"] < 0).sum())
    if negativos:
        exportada = ami["kwh_exportada"].fillna(0) if "kwh_exportada" in ami.columns else 0.0
        ami = ami.assign(kwh_exportada=exportada + (-ami["kwh"]).clip(lower=0), kwh=ami["kwh"].clip(lower=0))
    vacios = int(ami["kwh"].isna().sum())
    ami = ami.dropna(subset=["kwh"]).reset_index(drop=True)
    conteos = {"filas_entrada": n0, "duplicados": duplicados, "errores_medicion": errores,
               "negativos_a_exportada": negativos, "vacios_descartados": vacios, "filas_limpias": len(ami)}
    return ami, conteos


def _resumen(serie: pd.Series) -> dict:
    return {"min": round(float(serie.min()), 3), "mediana": round(float(serie.median()), 3),
            "max": round(float(serie.max()), 3)}


def reporte(tablas: dict[str, pd.DataFrame], ami: pd.DataFrame, conteos: dict) -> dict:
    r: dict = {"limpieza": conteos}

    # Cobertura: horas con lectura sobre horas posibles
    por_hogar = ami.groupby("id_hogar")["ts"].agg(["min", "max", "size"])
    propias = (por_hogar["max"] - por_hogar["min"]).dt.total_seconds() / 3600 + 1
    periodo = (ami["ts"].max() - ami["ts"].min()).total_seconds() / 3600 + 1
    hora_valle = int(ami.groupby(ami["ts"].dt.hour)["kwh"].mean().idxmin())
    r["ami"] = {
        "hogares": int(len(por_hogar)),
        "desde": ami["ts"].min().date().isoformat(),
        "hasta": ami["ts"].max().date().isoformat(),
        "cobertura_dentro_de_su_historia": _resumen(por_hogar["size"] / propias),
        "cobertura_del_periodo": _resumen(por_hogar["size"] / periodo),
        "hogares_con_historia_corta": int((por_hogar["size"] / periodo < 0.8).sum()),
        "hora_del_valle": hora_valle,
        "valle_en_madrugada": hora_valle in range(1, 6),
        "columnas": [c for c in ami.columns if c not in ("id_hogar", "ts")],
    }

    r["tablas"] = {
        nombre: {"filas": int(len(df)), "vacios_por_columna": {c: round(float(df[c].isna().mean()), 3) for c in df.columns}}
        for nombre, df in tablas.items() if nombre in ESQUEMA
    }

    if "facturas" in tablas and "pagos" in tablas:
        pagos = tablas["pagos"]
        mora = pagos["dias_mora"] > config.MORA_DIAS_UMBRAL
        por_hogar_mora = mora.groupby(pagos["id_hogar"]).sum()
        r["pago"] = {
            "facturas": int(len(tablas["facturas"])),
            "periodos": int(tablas["facturas"]["periodo"].nunique()),
            "pct_facturas_en_mora": round(float(mora.mean()), 3),
            "hogares_con_alguna_mora": int((por_hogar_mora > 0).sum()),
            "hogares_sin_mora": int((por_hogar_mora == 0).sum()),
        }
        r["conciliacion"] = _conciliacion(ami, tablas["facturas"])
    return r


def _conciliacion(ami: pd.DataFrame, facturas: pd.DataFrame) -> dict:
    """¿La suma horaria del medidor cuadra con los kWh facturados? Solo meses casi completos."""
    neto = ami["kwh"] - (ami["kwh_exportada"].fillna(0) if "kwh_exportada" in ami.columns else 0)
    periodo = ami["ts"].dt.to_period("M")
    mes = pd.DataFrame({"kwh": neto, "periodo": periodo, "id_hogar": ami["id_hogar"]}).groupby(
        ["id_hogar", "periodo"]).agg(kwh=("kwh", "sum"), horas=("kwh", "size")).reset_index()
    horas_mes = mes["periodo"].dt.days_in_month * 24
    completos = mes[mes["horas"] / horas_mes >= 0.95].assign(periodo=lambda d: d["periodo"].astype(str))
    j = completos.merge(facturas[["id_hogar", "periodo", "kwh_facturado"]], on=["id_hogar", "periodo"])
    error = (j["kwh"] - j["kwh_facturado"]).abs() / j["kwh_facturado"].replace(0, np.nan)
    error = error.dropna()
    if error.empty:
        return {"meses_comparados": 0}
    return {"meses_comparados": int(len(error)), "error_mediano": round(float(error.median()), 3),
            "error_p90": round(float(error.quantile(0.9)), 3)}


def imprimir(r: dict) -> None:
    l, a = r["limpieza"], r["ami"]
    print("== Calidad de datos (solo metadatos) ==")
    print(f"AMI: {a['hogares']} hogares, {a['desde']} a {a['hasta']}. "
          f"Filas: {l['filas_entrada']:,} → {l['filas_limpias']:,} "
          f"(duplicados {l['duplicados']:,}, errores de medición {l['errores_medicion']:,}, "
          f"negativos {l['negativos_a_exportada']:,}, vacíos {l['vacios_descartados']:,})")
    c = a["cobertura_del_periodo"]
    print(f"Cobertura del periodo por hogar: min {c['min']:.0%} · mediana {c['mediana']:.0%} · max {c['max']:.0%} "
          f"({a['hogares_con_historia_corta']} hogares con historia corta)")
    estado = "OK" if a["valle_en_madrugada"] else "REVISAR: ¿horas en UTC o con otra convención?"
    print(f"Valle del consumo promedio a las {a['hora_del_valle']}:00 → {estado}")
    print(f"Columnas del AMI: {', '.join(a['columnas'])}")
    if "pago" in r:
        p = r["pago"]
        print(f"Facturas: {p['facturas']} en {p['periodos']} periodos · {p['pct_facturas_en_mora']:.0%} en mora · "
              f"{p['hogares_con_alguna_mora']} hogares con alguna mora, {p['hogares_sin_mora']} sin mora")
    if r.get("conciliacion", {}).get("meses_comparados"):
        k = r["conciliacion"]
        estado = "OK" if k["error_mediano"] < 0.05 else "REVISAR"
        print(f"Medidor vs factura ({k['meses_comparados']} meses completos): error mediano {k['error_mediano']:.1%}, "
              f"p90 {k['error_p90']:.1%} → {estado}")
