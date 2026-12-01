"""Adaptador del formato de EPM (diccionario de datos de la hackatón) al esquema canónico.

Archivos (datos-reto.zip, más el portafolio que se publicó aparte):
- consumos.csv: una hora de un hogar (activa, inyectada, reactivas, corriente y voltaje por fase).
- facturas.csv: una factura (fechas, estado, valor, lista de conceptos y pagos por la plataforma).
- dias_mora.csv: facturas vencidas y sin pagar a la fecha de corte. Es una foto, no la historia.
- fecha_pago.csv: puente factura → hogar (a pesar del nombre, no trae fechas).
- cuentas.csv: una cuenta por hogar.
- portafolio.csv: productos (codigo, producto, que_es). Qué señal atiende cada uno lo dice
  config.PRODUCTO_POR_SENAL.

Decisiones (cada una deja su conteo en las notas que se imprimen):
- Días de mora de cada factura: del vencimiento al pago, o hasta la fecha de corte si sigue sin
  pagar. Si vence después del corte y no se ha pagado, queda vacía: aún no se sabe y el modelo no la usa.
- Saldada = con fecha de pago, sin seguir "Pendiente" y sin estar en dias_mora.csv. Una
  "Pendiente" con fecha de pago es un abono parcial: la factura sigue abierta (EPM la tiene en mora).
- "Cancelada" sin fecha de pago: si está en dias_mora.csv, EPM la cuenta en mora y se trata como
  vencida sin pagar; si no, se toma como anulada y se descarta. Con fecha de pago, es pagada.
- Periodo (mes de consumo): la primera factura de cada hogar se ancla en el mes de (emisión −
  config.DIAS_PERIODO_ANTES_DE_EMISION) y las siguientes avanzan según el tiempo entre emisiones.
- Conceptos: las entradas idénticas repetidas cuentan una vez. Si «Energía activa» aparece varias
  veces con la misma cantidad, son componentes de la tarifa sobre los mismos kWh (se suman los
  precios, no los kWh); con cantidades distintas, son bloques de consumo (se suman los kWh).
  Los "Ajuste …" corrigen facturas anteriores y no cuentan.
- El estrato no viene: ice.portafolio lo deduce del subsidio o de la contribución.

Lo que se imprime son conteos y agregados de toda la muestra, nunca valores de un hogar.
"""
from __future__ import annotations

import ast
import re
import unicodedata
from collections import Counter

import numpy as np
import pandas as pd

from ice import config, portafolio

ARCHIVOS = ("consumos", "facturas", "dias_mora", "fecha_pago", "cuentas", "portafolio")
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


def _clave(c: dict) -> tuple:
    """Qué hace idéntica una entrada de conceptos. El código ASIC no cuenta: puede variar en una línea repetida."""
    return (_norm(c.get("concept", "")), *(str(_numero(c.get(k))) for k in ("quantity", "unit_value", "total")))


def _energia(entradas: list[dict]) -> tuple[float, float, bool]:
    """kWh y tarifa de las entradas de «Energía activa» de una factura, y si repetían la cantidad."""
    q = np.array([_numero(c.get("quantity")) for c in entradas])
    u = np.array([_numero(c.get("unit_value")) for c in entradas])
    total = np.array([_numero(c.get("total")) for c in entradas])
    misma = len(q) > 1 and bool(np.isfinite(q).all()) and bool(np.allclose(q, q[0]))
    kwh = float(q[0]) if misma else float(np.nansum(q))
    if misma and np.isfinite(u).all():
        # la misma línea repetida, o componentes de la tarifa: se suman los precios (vale con 0 kWh)
        tarifa = float(u[0]) if np.allclose(u, u[0]) else float(u.sum())
    elif kwh > 0 and np.isfinite(total).all():
        tarifa = float(total.sum() / kwh)       # bloques de consumo: precio promedio
    else:
        tarifa = float(np.nanmean(u)) if np.isfinite(u).any() else np.nan
    return kwh, tarifa, misma


def _conceptos(serie: pd.Series) -> tuple[pd.DataFrame, dict]:
    """Por factura: kWh y tarifa de «Energía activa», subsidio, contribución, intereses y excedentes."""
    filas, ilegibles, repetidas, misma_cantidad = [], 0, 0, 0
    n_energia, presencia = Counter(), Counter()
    for texto in serie:
        lista = _lista(texto)
        if lista is None:
            ilegibles += 1
            lista = []
        unicas, vistas = [], set()
        for c in lista:
            clave = _clave(c)
            if clave in vistas:
                repetidas += 1
                continue
            vistas.add(clave)
            unicas.append(c)
        nombres = [_norm(c.get("concept", "")) for c in unicas]
        presencia.update(set(nombres))
        energia = [c for c, n in zip(unicas, nombres) if n == "energia activa"]
        n_energia[len(energia)] += 1
        r = {"kwh_facturado": np.nan, "tarifa_cop_kwh": np.nan, "subsidio_cop": 0.0, "contribucion_cop": 0.0,
             "intereses_mora_cop": 0.0, "excedentes_kwh": 0.0}
        if energia:
            r["kwh_facturado"], r["tarifa_cop_kwh"], misma = _energia(energia)
            misma_cantidad += misma
        for c, nombre in zip(unicas, nombres):
            cantidad, total = _numero(c.get("quantity")), _numero(c.get("total"))
            if nombre.startswith("subsidio"):
                r["subsidio_cop"] += abs(np.nan_to_num(total))     # viene negativo: es un descuento
            elif nombre.startswith("contribucion"):
                r["contribucion_cop"] += np.nan_to_num(total)
            elif nombre.startswith("intereses"):
                r["intereses_mora_cop"] += np.nan_to_num(total)
            elif nombre.startswith("excedentes"):
                r["excedentes_kwh"] += abs(np.nan_to_num(cantidad))
        filas.append(r)
    c = pd.DataFrame(filas, index=serie.index)
    notas = {
        "conceptos ilegibles": ilegibles,
        "entradas idénticas repetidas (cuentan una vez)": repetidas,
        "entradas de «Energía activa» por factura → facturas": dict(sorted(n_energia.items())),
        "facturas con «Energía activa» repetida con la misma cantidad (kWh una sola vez)": misma_cantidad,
        "kWh facturados por factura (mediana)": round(float(c["kwh_facturado"].median()), 1),
        "tarifa $/kWh (mediana)": round(float(c["tarifa_cop_kwh"].median()), 1),
        "conceptos → facturas en que aparecen": dict(presencia.most_common(15)),
    }
    return c, notas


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


def _claves_mora(crudas: dict[str, pd.DataFrame], corte: pd.Timestamp) -> tuple[set, dict]:
    """(hogar, vencimiento) de cada factura de dias_mora.csv, y si sus días cuadran con la fecha de corte."""
    if "dias_mora" not in crudas or "fecha_pago" not in crudas:
        return set(), {"dias_mora.csv": "no está"}
    puente = crudas["fecha_pago"][["id_bill", "id_service"]].drop_duplicates("id_bill")
    m = crudas["dias_mora"].merge(puente, on="id_bill", how="left")
    vence = pd.to_datetime(m["due_date"], errors="coerce", format="mixed")
    dias_ok = pd.to_numeric(m["days"], errors="coerce") == (corte - vence).dt.days
    claves = set(zip(m["id_service"].astype(str).str.strip(), vence))
    return claves, {"filas": len(m), "sin hogar en fecha_pago.csv": int(m["id_service"].isna().sum()),
                    "días que cuadran con la fecha de corte": f"{int(dias_ok.sum())} de {len(m)}"}


def _periodos(hogar: pd.Series, emision: pd.Series, dias_antes: int) -> pd.Series:
    """Mes de consumo de cada factura. La primera de cada hogar se ancla en (emisión − dias_antes) y
    las siguientes avanzan según los meses que pasan entre emisiones. Así, si la fecha de emisión se
    corre unos días, no quedan dos facturas en el mismo mes ni un mes vacío. Dos emisiones a menos de
    ~15 días caen en el mismo mes (y luego se suman)."""
    periodo = pd.Series("", index=emision.index, dtype=object)
    orden = pd.DataFrame({"h": hogar.astype(str).str.strip(), "e": emision}).sort_values(["h", "e"])
    for _, g in orden.groupby("h", sort=False):
        ancla = (g["e"].iloc[0] - pd.Timedelta(days=dias_antes)).to_period("M")
        meses = (g["e"].diff().dt.days / 30.44).round().fillna(0).astype(int).cumsum()
        periodo[g.index] = [str(ancla + int(m)) for m in meses]
    return periodo


def _facturas_y_pagos(f: pd.DataFrame, corte: pd.Timestamp, dias_antes: int,
                      claves_mora: set) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    f = f.copy()
    for col in ("date", "date_expiration", "date_payment"):
        f[col] = pd.to_datetime(f[col], errors="coerce", format="mixed")
    hogar = f["id_service"].astype(str).str.strip()
    claves = pd.Series(list(zip(hogar, f["date_expiration"])), index=f.index)
    estado = f["state"].map(_norm) if "state" in f.columns else pd.Series("", index=f.index)
    con_fecha = f["date_payment"].notna()
    en_dias_mora = claves.isin(claves_mora)
    pendiente = estado == "pendiente"
    # Saldada: con fecha de pago, sin seguir "Pendiente" (eso es un abono parcial) ni estar en la foto de mora.
    pagada = con_fecha & ~pendiente & ~en_dias_mora
    cancelada_sin_pago = (estado == "cancelada") & ~con_fecha
    anulada = cancelada_sin_pago & ~en_dias_mora
    sin_emision = f["date"].isna()
    vencida = f["date_expiration"] < corte
    abierta = ~pagada & vencida & ~anulada & ~sin_emision
    notas = {
        "facturas en el archivo": len(f),
        "estado × fecha de pago": pd.crosstab(f["state"], con_fecha.map({True: "con fecha", False: "sin fecha"}))
                                  .to_dict("index") if "state" in f.columns else "sin columna state",
        "pendientes con fecha de pago (abono parcial: siguen abiertas)": int((pendiente & con_fecha).sum()),
        "con fecha de pago pero en dias_mora.csv (siguen abiertas)": int((con_fecha & en_dias_mora).sum()),
        "canceladas sin pago que están en dias_mora.csv (vencidas sin pagar)": int((cancelada_sin_pago & en_dias_mora).sum()),
        "canceladas sin pago que no están en dias_mora.csv (anuladas, se descartan)": int(anulada.sum()),
        "sin fecha de emisión (se descartan)": int(sin_emision.sum()),
    }
    if claves_mora:
        nuestras, suyas = set(claves[abierta]), claves_mora
        notas["cruce con dias_mora.csv"] = {
            "coinciden con nuestras vencidas sin pagar": len(suyas & nuestras),
            "están en dias_mora.csv y facturas.csv dice que se pagaron": len((suyas - nuestras) & set(claves[pagada])),
            "están en dias_mora.csv y no en facturas.csv": len((suyas - nuestras) - set(claves)),
            "nuestras vencidas sin pagar que no están en dias_mora.csv": len(nuestras - suyas),
        }

    conservar = ~anulada & ~sin_emision
    f, pagada, abierta, vencida = f[conservar], pagada[conservar], abierta[conservar], vencida[conservar]
    conceptos, notas_conceptos = _conceptos(f["concepts"])
    notas.update(notas_conceptos)
    digital = f["platform_payments"].map(lambda x: bool(_lista(x))) if "platform_payments" in f.columns \
        else pd.Series(False, index=f.index)
    dias = pd.Series(np.nan, index=f.index)
    dias[pagada] = (f["date_payment"] - f["date_expiration"]).dt.days.clip(lower=0)[pagada]
    dias[abierta] = (corte - f["date_expiration"]).dt.days[abierta]
    tarde = dias > config.MORA_DIAS_UMBRAL
    notas.update({
        "pagadas": int(pagada.sum()),
        "pagadas por la plataforma": int(digital.sum()),
        "vencidas y sin pagar al corte": int(abierta.sum()),
        "sin vencer y sin pagar al corte (sin desenlace)": int((~pagada & ~vencida).sum()),
        f"% con mora (> {config.MORA_DIAS_UMBRAL} días), de las que tienen desenlace":
            round(float(tarde[dias.notna()].mean()), 3) if dias.notna().any() else None,
    })

    periodo = _periodos(f["id_service"], f["date"], dias_antes)
    valor = pd.to_numeric(f["payment_value"], errors="coerce")
    facturas = pd.DataFrame({
        "id_hogar": f["id_service"], "periodo": periodo, "fecha_emision": f["date"],
        "fecha_vencimiento": f["date_expiration"], "valor_cop": valor,
        "estado": f["state"] if "state" in f.columns else None, "pago_digital": digital,
    }).join(conceptos)
    pagos = pd.DataFrame({"id_hogar": f["id_service"], "periodo": periodo, "dias_mora": dias,
                          "fecha_pago": f["date_payment"].where(pagada),   # fecha en que quedó saldada
                          "valor_pagado_cop": valor.where(pagada, 0.0)})

    clave = ["id_hogar", "periodo"]
    repetidas = facturas.duplicated(clave, keep=False)
    notas["facturas que comparten hogar y mes de consumo (se suman)"] = int(repetidas.sum())
    if repetidas.any():
        facturas = facturas.groupby(clave, as_index=False).agg({
            "fecha_emision": "min", "fecha_vencimiento": "min", "valor_cop": "sum", "estado": "last",
            "pago_digital": "max", "kwh_facturado": "sum", "tarifa_cop_kwh": "mean", "subsidio_cop": "sum",
            "contribucion_cop": "sum", "intereses_mora_cop": "sum", "excedentes_kwh": "sum"})
        pagos = pagos.groupby(clave, as_index=False).agg(
            {"dias_mora": "max", "fecha_pago": "max", "valor_pagado_cop": "sum"})
    return facturas.reset_index(drop=True), pagos.reset_index(drop=True), notas


def _hogares(cuentas: pd.DataFrame | None, ami: pd.DataFrame, facturas: pd.DataFrame) -> pd.DataFrame:
    def limpio(s: pd.Series) -> set:
        return set(s.dropna().astype(str).str.strip())

    ids = limpio(ami["id_hogar"]) | limpio(facturas["id_hogar"])
    if cuentas is not None and "id_service" in cuentas.columns:
        ids |= limpio(cuentas["id_service"])
    h = pd.DataFrame({"id_hogar": sorted(ids)})
    digital = facturas.assign(id_hogar=facturas["id_hogar"].astype(str).str.strip()).groupby("id_hogar")["pago_digital"].max()
    h["usa_app"] = h["id_hogar"].map(digital).eq(True)
    return h


def _portafolio(p: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    productos = p.rename(columns={"codigo": "id_producto", "producto": "nombre", "que_es": "descripcion"})
    productos["id_producto"] = productos["id_producto"].astype(str).str.strip()
    codigos = set(productos["id_producto"])
    usados = set(config.PRODUCTO_POR_SENAL.values())
    return portafolio.catalogo(productos), {
        "productos": len(productos),
        "sin señal asignada (no se recomiendan)": sorted(codigos - usados),
        "señales con un código que no está en el portafolio": sorted(
            s for s, c in config.PRODUCTO_POR_SENAL.items() if c not in codigos),
    }


def a_canonico(crudas: dict[str, pd.DataFrame], corte: str | pd.Timestamp | None = None,
               dias_antes: int | None = None, verbose: bool = True) -> dict[str, pd.DataFrame]:
    """Tablas de EPM (por nombre de archivo, sin .csv) → tablas canónicas, antes de normalizar."""
    for archivo, columnas in COLUMNAS.items():
        if archivo not in crudas:
            raise ValueError(f"Falta {archivo}.csv")
        faltan = [c for c in columnas if c not in crudas[archivo].columns]
        if faltan:
            raise ValueError(f"{archivo}.csv no trae las columnas: {', '.join(faltan)}")
    corte = pd.Timestamp(corte or config.FECHA_CORTE)
    dias_antes = config.DIAS_PERIODO_ANTES_DE_EMISION if dias_antes is None else dias_antes

    claves_mora, notas_mora = _claves_mora(crudas, corte)
    facturas, pagos, notas = _facturas_y_pagos(crudas["facturas"], corte, dias_antes, claves_mora)
    notas = {"dias_mora.csv": notas_mora, **notas}
    ami = _ami(crudas["consumos"])
    tablas = {"hogares": _hogares(crudas.get("cuentas"), ami, facturas), "ami": ami,
              "facturas": facturas, "pagos": pagos}
    if "portafolio" in crudas:
        tablas["portafolio"], notas["portafolio"] = _portafolio(crudas["portafolio"])
    if verbose:
        print(f"== Adaptador EPM (solo conteos) · corte {corte:%Y-%m-%d} · "
              f"periodo = mes de (emisión − {dias_antes} días) ==")
        for clave, valor in notas.items():
            print(f"  {clave}: {valor}")
        print()
    return tablas
