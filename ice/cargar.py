"""Carga los CSV del reto (o los sintéticos) y los lleva al esquema canónico (ice.esquema).

Primer paso con los datos reales (lo corre el equipo, no Claude):

    uv run python -m ice.cargar data/raw --describir

Imprime solo metadatos: archivos, filas, columnas, tipos, % de vacíos, cuántos valores
distintos tiene cada columna y rango de fechas. Sirve para confirmar que los archivos
cuadran con el diccionario de datos antes de correr el pipeline.

Formatos que reconoce `cargar`:
- canónico (ami.csv, facturas.csv…): los datos sintéticos de ice.sintetico;
- EPM (consumos.csv, facturas.csv, dias_mora.csv, fecha_pago.csv, cuentas.csv): el del
  diccionario de datos de la hackatón, traducido por ice.epm.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from ice import config, epm
from ice.esquema import TABLAS, validar

EXTRAS_SINTETICOS = ("temperatura", "verdad")


def _formato(ruta: Path) -> dict:
    """Detecta codificación, separador y decimal mirando solo la primera línea."""
    linea, codificacion = "", "utf-8-sig"
    for codificacion in ("utf-8-sig", "latin-1"):
        try:
            with open(ruta, encoding=codificacion) as f:
                linea = f.readline()
            break
        except UnicodeDecodeError:
            continue
    sep = max([",", ";", "\t", "|"], key=linea.count)
    return {"encoding": codificacion, "sep": sep, "decimal": "," if sep == ";" else "."}


def leer_csv(ruta: Path, **kwargs) -> pd.DataFrame:
    return pd.read_csv(ruta, low_memory=False, **_formato(ruta), **kwargs)


def _rango_fechas(s: pd.Series) -> str:
    """Si la columna parece de fechas (mirando 2.000 valores), devuelve su rango en todo el archivo."""
    s = s.dropna()
    if s.empty or pd.api.types.is_numeric_dtype(s):
        return ""
    texto = s.astype(str)
    if pd.to_datetime(texto.head(2_000), errors="coerce", format="mixed", utc=True).notna().mean() <= 0.9:
        return ""
    fechas = pd.to_datetime(texto, errors="coerce", format="mixed", utc=True)
    return f" · fechas de {fechas.min():%Y-%m-%d} a {fechas.max():%Y-%m-%d}"


def describir(ruta: Path | str) -> None:
    """Imprime solo metadatos de cada CSV, leído completo. Es lo que se le puede pegar a Claude."""
    ruta = Path(ruta)
    archivos = sorted(ruta.rglob("*.csv"))
    print(f"{len(archivos)} CSV en {ruta}/ (solo metadatos)\n")
    for archivo in archivos:
        nombre = archivo.relative_to(ruta)
        try:
            fmt = _formato(archivo)
            df = leer_csv(archivo)
        except Exception as e:   # sigue con los demás archivos
            print(f"{nombre}: no se pudo leer ({type(e).__name__}: {str(e)[:150]})\n")
            continue
        print(f"{nombre}: {len(df):,} filas · {df.shape[1]} columnas · "
              f"separador '{fmt['sep']}' · {fmt['encoding']}")
        for col in df.columns:
            s = df[col]
            print(f"  - {col}: {s.dtype} · {s.isna().mean():.1%} vacíos · "
                  f"{s.nunique():,} valores distintos{_rango_fechas(s)}")
        print()
    otros = sorted(str(p.relative_to(ruta)) for p in ruta.rglob("*")
                   if p.is_file() and p.suffix.lower() != ".csv")
    if otros:
        print("Otros archivos (no se abren):", ", ".join(otros))


def cargar(ruta: Path | str) -> dict[str, pd.DataFrame]:
    """Lee una carpeta de datos y devuelve las tablas en el esquema canónico."""
    ruta = Path(ruta)
    if (ruta / "ami.csv").exists():   # formato canónico: datos sintéticos
        nombres = (*TABLAS, *EXTRAS_SINTETICOS)
        crudas = {t: leer_csv(ruta / f"{t}.csv") for t in nombres if (ruta / f"{t}.csv").exists()}
        return normalizar(crudas)

    csv = list(ruta.rglob("*.csv"))
    encontrados = {nombre: [p for p in csv if p.name.lower() == f"{nombre}.csv"] for nombre in epm.ARCHIVOS}
    if not encontrados["portafolio"]:   # se publicó aparte del .zip: suele quedar en la carpeta de arriba
        encontrados["portafolio"] = [p for p in ruta.resolve().parent.glob("*.csv") if p.name.lower() == "portafolio.csv"]
        if encontrados["portafolio"]:
            print(f"portafolio.csv tomado de {encontrados['portafolio'][0].parent}")
    if not encontrados["consumos"]:
        raise RuntimeError(
            f"No reconozco el formato de {ruta}/: se esperaba ami.csv (sintéticos) o consumos.csv (EPM). "
            "Corre `uv run python -m ice.cargar <carpeta> --describir` y pégale a Claude solo esa salida.")
    repetidos = [f"{n}.csv ({len(p)})" for n, p in encontrados.items() if len(p) > 1]
    if repetidos:
        raise RuntimeError(f"Hay archivos repetidos en {ruta}/: {', '.join(repetidos)}. Deja uno de cada uno.")
    crudas = {nombre: leer_csv(p[0]) for nombre, p in encontrados.items() if p}
    return normalizar(epm.a_canonico(crudas))


# --- Normalización -------------------------------------------------------------------

def _a_hora_local(serie: pd.Series, redondear: bool = True) -> pd.Series:
    """Fechas a hora local de Colombia sin zona. Si vienen en UTC u otro huso, se convierten."""
    ts = pd.to_datetime(serie, errors="coerce", format="mixed")
    if isinstance(ts.dtype, pd.DatetimeTZDtype):
        ts = ts.dt.tz_convert(config.ZONA_HORARIA).dt.tz_localize(None)
    return ts.dt.floor("h") if redondear else ts


def _periodo(serie: pd.Series) -> pd.Series:
    return pd.to_datetime(serie.astype(str), errors="coerce", format="mixed").dt.to_period("M").astype(str)


def _numeros(df: pd.DataFrame, columnas) -> pd.DataFrame:
    for c in columnas:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def _booleano(serie: pd.Series) -> pd.Series:
    texto = serie.astype(str).str.strip().str.lower()
    return texto.isin(["true", "1", "si", "sí", "s", "yes", "y", "verdadero"])


def _corregir_unidades(ami: pd.DataFrame) -> pd.DataFrame:
    if ami["kwh"].median() > 20:   # un hogar no gasta 20 kWh en una hora típica: viene en Wh
        print("Aviso: la energía parece venir en Wh; se pasa a kWh.")
        for c in ("kwh", "kvarh", "kwh_exportada"):
            if c in ami.columns:
                ami[c] = ami[c] / 1000
    return ami


def _desacumular(ami: pd.DataFrame) -> pd.DataFrame:
    """Si la activa es una lectura acumulada del registro (casi siempre sube), se pasa a consumo por hora."""
    dif = ami.groupby("id_hogar")["kwh"].diff()
    if dif.notna().sum() and (dif.dropna() >= 0).mean() > 0.98 and ami["kwh"].median() > 50 * max(dif.median(), 1e-9):
        print("Aviso: la energía activa parece acumulada; se convierte a consumo por hora.")
        horas = ami.groupby("id_hogar")["ts"].diff().dt.total_seconds() / 3600
        ami["kwh"] = dif / horas
    return ami


def normalizar(t: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    t = {nombre: df.copy() for nombre, df in t.items()}
    for df in t.values():
        if "id_hogar" in df.columns:
            df["id_hogar"] = df["id_hogar"].astype(str).str.strip()

    if "ami" in t:
        ami = t["ami"]
        ami["ts"] = _a_hora_local(ami["ts"])
        ami = _numeros(ami, ("kwh", "kvarh", "corriente_a", "voltaje_v", "kwh_exportada"))
        ami = ami.dropna(subset=["ts"]).sort_values(["id_hogar", "ts"]).reset_index(drop=True)
        t["ami"] = _desacumular(_corregir_unidades(ami))
    if "facturas" in t:
        f = t["facturas"]
        f["periodo"] = _periodo(f["periodo"])
        for c in ("fecha_emision", "fecha_vencimiento"):
            if c in f.columns:
                f[c] = pd.to_datetime(f[c], errors="coerce", format="mixed")
        _numeros(f, ("kwh_facturado", "valor_cop", "tarifa_cop_kwh", "subsidio_cop", "contribucion_cop"))
    if "pagos" in t:
        p = t["pagos"]
        p["periodo"] = _periodo(p["periodo"])
        if "fecha_pago" in p.columns:
            p["fecha_pago"] = pd.to_datetime(p["fecha_pago"], errors="coerce", format="mixed")
        _numeros(p, ("dias_mora", "valor_pagado_cop"))
    if "notificaciones" in t:
        t["notificaciones"]["ts"] = _a_hora_local(t["notificaciones"]["ts"], redondear=False)
    if "hogares" in t:
        h = t["hogares"]
        if "estrato" in h.columns:
            h["estrato"] = pd.to_numeric(h["estrato"], errors="coerce").astype("Int64")
        for c in ("prepago", "usa_app"):
            if c in h.columns:
                h[c] = _booleano(h[c])
    if "temperatura" in t:
        t["temperatura"]["fecha"] = pd.to_datetime(t["temperatura"]["fecha"], errors="coerce")

    validar(t)
    return t


def main() -> None:
    p = argparse.ArgumentParser(description="Carga y describe una carpeta de datos (solo metadatos).")
    p.add_argument("ruta")
    p.add_argument("--describir", action="store_true", help="imprime archivos, columnas, tipos y vacíos")
    a = p.parse_args()
    if a.describir:
        describir(a.ruta)
    else:
        tablas = cargar(a.ruta)
        for nombre, df in tablas.items():
            print(f"{nombre}: {len(df):,} filas · columnas: {', '.join(df.columns)}")


if __name__ == "__main__":
    main()
