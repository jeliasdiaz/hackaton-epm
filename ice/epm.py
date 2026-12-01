"""Adaptador del formato de EPM (diccionario de datos de la hackatón) al esquema canónico.

Archivos de datos-reto.zip, según el diccionario:
- consumos.csv: una hora de un hogar (activa, inyectada, reactivas, corriente y voltaje por fase).
- facturas.csv: una factura (fechas, estado, valor, lista de conceptos y pagos por la plataforma).
- dias_mora.csv: facturas vencidas y sin pagar a la fecha de corte. Es una foto, no la historia.
- fecha_pago.csv: puente factura → hogar (a pesar del nombre, no trae fechas).
- cuentas.csv: una cuenta por hogar.

Decisiones (cada una sale en las notas que se imprimen):
- Días de mora de cada factura: del vencimiento al pago, o hasta la fecha de corte si sigue sin
  pagar. Si vence después del corte y no se ha pagado, queda vacía: aún no se sabe y el modelo no la usa.
- "Cancelada": con fecha de pago se trata como pagada (en Colombia "cancelar" una factura es pagarla);
  sin fecha de pago, como anulada, y se descarta.
- El periodo (mes de consumo) es el mes de emisión menos config.DESFASE_PERIODO_MESES.
- kWh, tarifa, subsidio y contribución salen de los conceptos. Los "Ajuste …" corrigen facturas
  anteriores y no cuentan.
- El estrato no viene: ice.portafolio lo deduce del subsidio o de la contribución.

Lo que se imprime son conteos y agregados de toda la muestra, nunca valores de un hogar.
"""
from __future__ import annotations

import ast
import re
import unicodedata

import numpy as np
import pandas as pd

from ice import config

ARCHIVOS = ("consumos", "facturas", "dias_mora", "fecha_pago", "cuentas")
COLUMNAS = {
    "consumos": ("id_service", "date", "cons"),
    "facturas": ("id_service", "date", "date_expiration", "date_payment", "payment_value", "concepts"),
}


def _norm(texto) -> str:
    """'Energía  Activa' → 'energia activa', para comparar nombres sin tildes ni mayúsculas."""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


def _lista(texto) -> list | None:
    """Texto con formato de lista de Python → lista de dicts. Vacío → []. Ilegible → None."""
    if not isinstance(texto, str):
        return [] if pd.isna(texto) else None
    texto = texto.strip()
    if not texto:
        return []
    for intento in (texto, re.sub(r"\bnan\b", "None", texto)):
        try:
            valor = ast.literal_eval(intento)
        except (ValueError, SyntaxError):
            continue
        if isinstance(valor, dict):
            valor = [valor]
        return [v for v in valor if isinstance(v, dict)] if isinstance(valor, (list, tuple)) else None
    return None


def _numero(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return np.nan


def _conceptos(serie: pd.Series) -> tuple[pd.DataFrame, int]:
    """Por factura: kWh y tarifa de «Energía activa», subsidio, contribución, intereses y excedentes."""
    filas, ilegibles = [], 0
    for texto in serie:
        lista = _lista(texto)
        if lista is None:
            ilegibles += 1
            lista = []
        r = {"kwh_facturado": 0.0, "tarifa_cop_kwh": np.nan, "subsidio_cop": 0.0, "contribucion_cop": 0.0,
             "intereses_mora_cop": 0.0, "excedentes_kwh": 0.0}
        tarifas, hay_energia = [], False
        for c in lista:
            nombre = _norm(c.get("concept", ""))
            cantidad, total = _numero(c.get("quantity")), _numero(c.get("total"))
            if nombre == "energia activa":
                hay_energia = True
                r["kwh_facturado"] += np.nan_to_num(cantidad)
                tarifas.append(_numero(c.get("unit_value")))
            elif nombre.startswith("subsidio"):
                r["subsidio_cop"] += abs(np.nan_to_num(total))     # viene negativo: es un descuento
            elif nombre.startswith("contribucion"):
                r["contribucion_cop"] += np.nan_to_num(total)
            elif nombre.startswith("intereses"):
                r["intereses_mora_cop"] += np.nan_to_num(total)
            elif nombre.startswith("excedentes"):
                r["excedentes_kwh"] += abs(np.nan_to_num(cantidad))
        if not hay_energia:
            r["kwh_facturado"] = np.nan
        elif np.isfinite(tarifas).any():
            r["tarifa_cop_kwh"] = float(np.nanmean(tarifas))
        filas.append(r)
    return pd.DataFrame(filas, index=serie.index), ilegibles


def _ami(c: pd.DataFrame) -> pd.DataFrame:
    def numero(col: str) -> pd.Series:
        return pd.to_numeric(c[col], errors="coerce")

    ami = pd.DataFrame({"id_hogar": c["id_service"], "ts": c["date"], "kwh": numero("cons")})
    for origen, destino in {"injec": "kwh_exportada", "reactive_in": "kvarh",
                            "reactive_cap": "kvarh_capacitiva", "reactive_ex": "kvarh_exceso"}.items():
        if origen in c.columns:
            ami[destino] = numero(origen)
    fases_i = [f for f in ("ia", "ib", "ic") if f in c.columns]
    fases_v = [f for f in ("va", "vb", "vc") if f in c.columns]
    if fases_i:   # suma de fases: indicador de carga (las fases que el servicio no usa vienen en 0)
        ami["corriente_a"] = c[fases_i].apply(pd.to_numeric, errors="coerce").sum(axis=1, min_count=1)
    if fases_v:   # promedio de las fases con tensión
        v = c[fases_v].apply(pd.to_numeric, errors="coerce")
        ami["voltaje_v"] = v.where(v > 50).mean(axis=1)
    return ami


def _facturas_y_pagos(f: pd.DataFrame, corte: pd.Timestamp, desfase: int) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    f = f.copy()
    for col in ("date", "date_expiration", "date_payment"):
        f[col] = pd.to_datetime(f[col], errors="coerce", format="mixed")
    estado = f["state"].map(_norm) if "state" in f.columns else pd.Series("", index=f.index)
    pagada = f["date_payment"].notna()
    anulada = (estado == "cancelada") & ~pagada
    sin_emision = f["date"].isna()
    notas = {
        "facturas en el archivo": len(f),
        "estados": {str(k): int(v) for k, v in f["state"].value_counts(dropna=False).items()} if "state" in f.columns else "sin columna state",
        "canceladas con fecha de pago (se tratan como pagadas)": int(((estado == "cancelada") & pagada).sum()),
        "canceladas sin fecha de pago (se descartan como anuladas)": int(anulada.sum()),
        "sin fecha de emisión (se descartan)": int(sin_emision.sum()),
    }
    f, pagada = f[~anulada & ~sin_emision], pagada[~anulada & ~sin_emision]

    conceptos, ilegibles = _conceptos(f["concepts"])
    digital = f["platform_payments"].map(lambda x: bool(_lista(x))) if "platform_payments" in f.columns \
        else pd.Series(False, index=f.index)
    vencida = f["date_expiration"] < corte
    abierta = ~pagada & vencida
    dias = pd.Series(np.nan, index=f.index)
    dias[pagada] = (f["date_payment"] - f["date_expiration"]).dt.days.clip(lower=0)[pagada]
    dias[abierta] = (corte - f["date_expiration"]).dt.days[abierta]
    tarde = dias > config.MORA_DIAS_UMBRAL
    notas.update({
        "conceptos ilegibles": ilegibles,
        "facturas sin «Energía activa»": int(conceptos["kwh_facturado"].isna().sum()),
        "pagadas": int(pagada.sum()),
        "pagadas por la plataforma": int(digital.sum()),
        "vencidas y sin pagar al corte": int(abierta.sum()),
        "sin vencer y sin pagar al corte (sin desenlace)": int((~pagada & ~vencida).sum()),
        "% con mora, de las que tienen desenlace": round(float(tarde[dias.notna()].mean()), 3) if dias.notna().any() else None,
        "días de mora cuando hay mora (mediana, p90)": [round(float(dias[tarde].median())),
                                                        round(float(dias[tarde].quantile(0.9)))] if tarde.any() else None,
    })

    periodo = (f["date"].dt.to_period("M") - desfase).astype(str)
    valor = pd.to_numeric(f["payment_value"], errors="coerce")
    facturas = pd.DataFrame({
        "id_hogar": f["id_service"], "periodo": periodo, "fecha_emision": f["date"],
        "fecha_vencimiento": f["date_expiration"], "valor_cop": valor,
        "estado": f["state"] if "state" in f.columns else None, "pago_digital": digital,
    }).join(conceptos)
    pagos = pd.DataFrame({"id_hogar": f["id_service"], "periodo": periodo, "dias_mora": dias,
                          "fecha_pago": f["date_payment"], "valor_pagado_cop": valor.where(pagada, 0.0)})

    clave = ["id_hogar", "periodo"]
    repetidas = facturas.duplicated(clave, keep=False)
    notas["facturas que comparten hogar y mes (se suman)"] = int(repetidas.sum())
    if repetidas.any():
        facturas = facturas.groupby(clave, as_index=False).agg({
            "fecha_emision": "min", "fecha_vencimiento": "min", "valor_cop": "sum", "estado": "last",
            "pago_digital": "max", "kwh_facturado": "sum", "tarifa_cop_kwh": "mean", "subsidio_cop": "sum",
            "contribucion_cop": "sum", "intereses_mora_cop": "sum", "excedentes_kwh": "sum"})
        pagos = pagos.groupby(clave, as_index=False).agg(
            {"dias_mora": "max", "fecha_pago": "max", "valor_pagado_cop": "sum"})
    return facturas.reset_index(drop=True), pagos.reset_index(drop=True), notas


def _cruce_dias_mora(crudas: dict[str, pd.DataFrame], facturas: pd.DataFrame, pagos: pd.DataFrame,
                     corte: pd.Timestamp) -> dict:
    """¿La foto de dias_mora.csv cuadra con las facturas vencidas y sin pagar que calculamos?"""
    puente = crudas["fecha_pago"][["id_bill", "id_service"]].drop_duplicates("id_bill")
    m = crudas["dias_mora"].merge(puente, on="id_bill", how="left")
    vence = pd.to_datetime(m["due_date"], errors="coerce", format="mixed")
    suyas = set(zip(m["id_service"].astype(str).str.strip(), vence))
    j = facturas[["id_hogar", "periodo", "fecha_vencimiento"]].merge(pagos, on=["id_hogar", "periodo"])
    abiertas = j[j["fecha_pago"].isna() & j["dias_mora"].notna()]
    nuestras = set(zip(abiertas["id_hogar"].astype(str).str.strip(), abiertas["fecha_vencimiento"]))
    dias_ok = pd.to_numeric(m["days"], errors="coerce") == (corte - vence).dt.days
    return {
        "filas": len(m),
        "sin hogar en fecha_pago.csv": int(m["id_service"].isna().sum()),
        "coinciden con nuestras vencidas sin pagar": len(suyas & nuestras),
        "solo en dias_mora.csv": len(suyas - nuestras),
        "solo en facturas.csv": len(nuestras - suyas),
        "días que cuadran con la fecha de corte": f"{int(dias_ok.sum())} de {len(m)}",
    }


def _hogares(cuentas: pd.DataFrame | None, ami: pd.DataFrame, facturas: pd.DataFrame) -> pd.DataFrame:
    limpio = lambda s: s.dropna().astype(str).str.strip()  # noqa: E731
    ids = set(limpio(ami["id_hogar"])) | set(limpio(facturas["id_hogar"]))
    if cuentas is not None and "id_service" in cuentas.columns:
        ids |= set(limpio(cuentas["id_service"]))
    h = pd.DataFrame({"id_hogar": sorted(ids)})
    digital = facturas.assign(id_hogar=facturas["id_hogar"].astype(str).str.strip()).groupby("id_hogar")["pago_digital"].max()
    h["usa_app"] = h["id_hogar"].map(digital).eq(True)
    return h


def a_canonico(crudas: dict[str, pd.DataFrame], corte: str | pd.Timestamp | None = None,
               desfase_meses: int | None = None, verbose: bool = True) -> dict[str, pd.DataFrame]:
    """Tablas de EPM (por nombre de archivo, sin .csv) → tablas canónicas, antes de normalizar."""
    for archivo, columnas in COLUMNAS.items():
        if archivo not in crudas:
            raise ValueError(f"Falta {archivo}.csv")
        faltan = [c for c in columnas if c not in crudas[archivo].columns]
        if faltan:
            raise ValueError(f"{archivo}.csv no trae las columnas: {', '.join(faltan)}")
    corte = pd.Timestamp(corte or config.FECHA_CORTE)
    desfase = config.DESFASE_PERIODO_MESES if desfase_meses is None else desfase_meses

    ami = _ami(crudas["consumos"])
    facturas, pagos, notas = _facturas_y_pagos(crudas["facturas"], corte, desfase)
    if "dias_mora" in crudas and "fecha_pago" in crudas:
        try:
            notas["cruce con dias_mora.csv"] = _cruce_dias_mora(crudas, facturas, pagos, corte)
        except KeyError as e:
            notas["cruce con dias_mora.csv"] = f"no se pudo: falta la columna {e}"
    hogares = _hogares(crudas.get("cuentas"), ami, facturas)
    if verbose:
        print(f"== Adaptador EPM (solo conteos) · corte {corte:%Y-%m-%d} · "
              f"periodo = mes de emisión − {desfase} ==")
        for clave, valor in notas.items():
            print(f"  {clave}: {valor}")
        print()
    return {"hogares": hogares, "ami": ami, "facturas": facturas, "pagos": pagos}
