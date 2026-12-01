"""Portafolio sugerido: hasta 3 productos por hogar, cada uno con la señal que lo origina y su cifra.

Cada señal sale de los datos del hogar; el catálogo (tabla `portafolio`) dice qué producto la
atiende. El puntaje suma lo que gana el cliente (ahorro en pesos) y lo que gana EPM (menos
demanda en punta, menos riesgo de mora), y lo ajusta por qué tan factible es que lo adopte.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ice import config
from ice.features import HORAS_MES

HORAS_PUNTA_MES = 30.4 * len(config.HORAS_PUNTA)


def catalogo(productos: pd.DataFrame) -> pd.DataFrame:
    """Productos (id_producto, nombre[, descripcion]) → una fila por señal que atiende cada uno,
    según config.PRODUCTO_POR_SENAL. Un producto sin señal queda fuera: no se recomienda."""
    mapa = pd.DataFrame(list(config.PRODUCTO_POR_SENAL.items()), columns=["senal", "id_producto"])
    columnas = ["id_producto", "nombre", "senal", *[c for c in ("descripcion",) if c in productos.columns]]
    p = productos.assign(id_producto=productos["id_producto"].astype(str).str.strip())
    return mapa.merge(p, on="id_producto", how="inner")[columnas]


def derivar_estrato(facturas: pd.DataFrame) -> pd.Series:
    """Si las cuentas no traen estrato, se deduce del % de subsidio (o de si paga contribución)."""
    base = np.minimum(facturas["kwh_facturado"], config.CONSUMO_SUBSISTENCIA_KWH) * facturas["tarifa_cop_kwh"]
    pct = (facturas["subsidio_cop"] / base.replace(0, np.nan)).groupby(facturas["id_hogar"]).median()
    referencia = config.SUBSIDIO_REFERENCIA

    def a_estrato(p: float) -> int:
        if pd.isna(p) or p < 0.05:
            return 4
        return min(referencia, key=lambda e: abs(referencia[e] - p))

    estrato = pct.map(a_estrato)
    contribuye = (facturas["contribucion_cop"] > 0).groupby(facturas["id_hogar"]).mean() > 0.5
    estrato[contribuye.reindex(estrato.index, fill_value=False)] = 5   # 5 o 6: la contribución no los distingue
    return estrato.astype("Int64")


def diagnostico_estrato(facturas: pd.DataFrame) -> dict:
    """Agregados para juzgar el estrato deducido: cuánto subsidio y cuánta contribución tiene cada
    hogar, si alguno tiene las dos (no debería) y con qué consumo de subsistencia (130 o 173 kWh)
    cuadra mejor el subsidio (el correcto deja el % de subsidio más estable dentro de cada hogar)."""
    if not {"subsidio_cop", "contribucion_cop", "tarifa_cop_kwh"} <= set(facturas.columns):
        return {}
    f = facturas[facturas["kwh_facturado"] > 0]

    def resumen(s: pd.Series) -> dict:
        return {"min": round(float(s.min()), 3), "mediana": round(float(s.median()), 3), "max": round(float(s.max()), 3)}

    contribucion = (f["contribucion_cop"] / (f["kwh_facturado"] * f["tarifa_cop_kwh"])).groupby(f["id_hogar"]).median()
    subsidio, dispersion = {}, {}
    for s in (130, 173):
        pct = f["subsidio_cop"] / (np.minimum(f["kwh_facturado"], s) * f["tarifa_cop_kwh"])
        subsidio[s] = pct.groupby(f["id_hogar"]).median()
        cv = pct.groupby(f["id_hogar"]).agg(lambda x: x.std() / x.mean() if x.mean() > 0 else np.nan)
        dispersion[f"{s} kWh"] = round(float(cv.median()), 3) if cv.notna().any() else None
    sub = subsidio[config.CONSUMO_SUBSISTENCIA_KWH]
    return {
        f"subsidio / ({config.CONSUMO_SUBSISTENCIA_KWH} kWh × tarifa), por hogar": resumen(sub),
        "hogares con subsidio (> 5 %)": int((sub > 0.05).sum()),
        "contribución / energía, por hogar": resumen(contribucion),
        "hogares con contribución (> 5 %)": int((contribucion > 0.05).sum()),
        "hogares con las dos": int(((sub > 0.05) & (contribucion > 0.05)).sum()),
        "variación del % de subsidio dentro del hogar (CV mediano; menor = subsistencia correcta)": dispersion,
    }


def estrato_hogar(tablas: dict[str, pd.DataFrame]) -> pd.Series:
    h = tablas.get("hogares")
    if h is not None and "estrato" in h.columns and h["estrato"].notna().any():
        return h.set_index("id_hogar")["estrato"]
    if {"subsidio_cop", "contribucion_cop", "tarifa_cop_kwh"} <= set(tablas["facturas"].columns):
        return derivar_estrato(tablas["facturas"])
    return pd.Series(dtype="Int64")


def precio_marginal(facturas: pd.DataFrame, estrato: pd.Series, kwh_mes: pd.Series) -> pd.Series:
    """$ por kWh que el hogar deja de pagar si ahorra uno. Por encima de la subsistencia,
    los estratos 1–3 pagan ese kWh sin subsidio."""
    recientes = facturas.sort_values("periodo").groupby("id_hogar").tail(3)
    if "tarifa_cop_kwh" in recientes.columns:
        tarifa = recientes.groupby("id_hogar")["tarifa_cop_kwh"].mean()
    else:
        tarifa = recientes.groupby("id_hogar")["valor_cop"].sum() / recientes.groupby("id_hogar")["kwh_facturado"].sum()
    e = estrato.reindex(tarifa.index).astype("Float64").fillna(0).astype(float)
    k = kwh_mes.reindex(tarifa.index)
    precio = tarifa.copy()
    for est, pct in config.SUBSIDIO_REFERENCIA.items():
        bajo = (e == est) & (k <= config.CONSUMO_SUBSISTENCIA_KWH)
        precio[bajo] = tarifa[bajo] * (1 - pct)
    precio[e >= 5] = tarifa[e >= 5] * (1 + config.CONTRIBUCION_REFERENCIA)
    return precio


def _pesos(x: float) -> str:
    return f"${x:,.0f}".replace(",", ".")


def senales(v: pd.DataFrame, u: pd.DataFrame, det: pd.DataFrame, prob: pd.Series,
            estrato: pd.Series, precio: pd.Series, valor_ref: pd.Series) -> pd.DataFrame:
    """Todas las oportunidades de cada hogar, con su cifra y su puntaje."""
    idx = v.index
    u, det = u.reindex(idx), det.reindex(idx)
    prob = prob.reindex(idx).fillna(0)
    estr = estrato.reindex(idx).astype("Float64").fillna(3).astype(float)   # sin dato: neutro
    mediana_base = v["base_w"].median()
    partes = []

    def agregar(senal, activa, kwh_mes, kw_punta, valor_epm, factibilidad, textos):
        df = pd.DataFrame({"senal": senal, "kwh_mes": kwh_mes, "kw_punta": kw_punta, "valor_epm_mes": valor_epm,
                           "factibilidad": factibilidad, "senal_texto": textos}, index=idx)
        partes.append(df[pd.Series(activa, index=idx).fillna(False).astype(bool)])

    recuperable_w = (v["base_w"] - config.ANCLAS["s_base"][0]).clip(lower=0) * config.FACTOR_RECUPERABLE["s_base"]
    agregar("carga_base_alta", det["carga_base_alta"], recuperable_w * HORAS_MES / 1000, recuperable_w / 1000, 0.0, 0.8,
            [f"Consumo permanente de {b:.0f} W, {b / mediana_base:.1f} veces la mediana de los hogares: "
             f"suele ser una nevera vieja o aparatos siempre conectados." for b in v["base_w"]])

    agregar("noche_alta", u["iluminacion_tv_kwh_mes"] > 12, 0.5 * u["iluminacion_tv_kwh_mes"],
            0.5 * u["iluminacion_tv_punta_kwh_mes"] / HORAS_PUNTA_MES, 0.0, 0.9,
            [f"La iluminación y la TV suman {x:.0f} kWh/mes en la noche." for x in u["iluminacion_tv_kwh_mes"]])

    agregar("picos_alta_potencia", det["ducha_electrica"] | (u["alta_potencia_kwh_mes"] > 10),
            0.7 * u["alta_potencia_kwh_mes"], 0.7 * u["alta_potencia_punta_kwh_mes"] / HORAS_PUNTA_MES, 0.0, 0.7,
            [f"Picos de alta potencia en el {f:.0%} de las mañanas (ducha eléctrica u otro aparato potente): "
             f"{x:.0f} kWh/mes." for f, x in zip(det["frac_mananas_con_pico"], u["alta_potencia_kwh_mes"])])

    agregar("punta_concentrada", v["pct_punta"] > 0.24, 0.0,
            0.15 * v["kwh_dia"] * v["pct_punta"] / len(config.HORAS_PUNTA), 0.0, 0.6,
            [f"El {p:.0%} de su consumo cae entre 6 y 10 p. m. (si fuera parejo sería 17 %)." for p in v["pct_punta"]])

    agregar("motores_reactiva", det["lavado_frecuente"] | (u["motores_kwh_mes"] > 6), 0.3 * u["motores_kwh_mes"],
            0.3 * u["motores_punta_kwh_mes"] / HORAS_PUNTA_MES, 0.0, 0.5,
            [f"Motores (lavadora u otros) con {h:.1f} horas por semana de energía reactiva alta: {x:.0f} kWh/mes."
             for h, x in zip(det["horas_motor_semana"], u["motores_kwh_mes"])])

    diurno = (0.7 * v["kwh_sol_dia"] * 30.4).clip(upper=0.5 * v["kwh_mes"])
    agregar("consumo_diurno", (estr >= 3) & (v["kwh_mes"] > 150) & ~det["solar"].astype(bool), diurno, 0.0, 0.0,
            0.6 * (1 - prob),
            [f"Consume {x:.0f} kWh/mes entre 9 a. m. y 4 p. m., cuando produce un panel solar."
             for x in v["kwh_sol_dia"] * 30.4])

    # Ya tiene paneles: lo que inyecta de día podría cubrir lo que compra en la punta (con baterías).
    # No baja los kWh del mes (corre energía de hora), sí la demanda en punta.
    punta_mes = v["kwh_dia"] * v["pct_punta"] * 30.4
    desplazable = np.minimum(v["exporta_kwh_mes"], punta_mes)
    agregar("excedente_solar", det["solar"].astype(bool) & (desplazable > 10), 0.0,
            desplazable / HORAS_PUNTA_MES, 0.0, 0.5,
            [f"Tiene paneles: inyecta {e:.0f} kWh/mes a la red de día y compra {p:.0f} kWh/mes en la hora pico."
             for e, p in zip(v["exporta_kwh_mes"], punta_mes)])

    agregar("riesgo_mora", prob >= config.UMBRAL_RIESGO_PRODUCTO, 0.0, 0.0, prob * valor_ref.reindex(idx).fillna(0) * 0.3,
            0.8, [f"Probabilidad de mora de {p:.0%} en la próxima factura." for p in prob])

    s = pd.concat(partes).rename_axis("id_hogar").reset_index()
    s["cop_cliente_mes"] = s["kwh_mes"] * s["id_hogar"].map(precio).fillna(0)
    s["puntaje"] = (s["cop_cliente_mes"] + s["kw_punta"] * config.VALOR_KW_PUNTA_COP_MES + s["valor_epm_mes"]) * s["factibilidad"]
    return s


def recomendar(s: pd.DataFrame, portafolio: pd.DataFrame) -> pd.DataFrame:
    """Top de productos por hogar, con su justificación. Si varias señales llevan al mismo producto
    (p. ej. carga base e iluminación → diagnóstico de eficiencia), van en una sola recomendación."""
    cat = portafolio.drop_duplicates("senal", keep="first")[["senal", "id_producto", "nombre"]]
    r = (s.merge(cat, on="senal", how="inner").sort_values("puntaje", ascending=False)
         .groupby(["id_hogar", "id_producto", "nombre"], as_index=False)
         .agg(senal=("senal", " + ".join), senal_texto=("senal_texto", " ".join), kwh_mes=("kwh_mes", "sum"),
              kw_punta=("kw_punta", "sum"), cop_cliente_mes=("cop_cliente_mes", "sum"),
              valor_epm_mes=("valor_epm_mes", "sum"), puntaje=("puntaje", "sum"))
         .sort_values(["id_hogar", "puntaje"], ascending=[True, False]))
    r["prioridad"] = r.groupby("id_hogar").cumcount() + 1
    r = r[r["prioridad"] <= config.MAX_PRODUCTOS].reset_index(drop=True)

    def frase(fila) -> str:
        partes = [fila.senal_texto]
        if fila.kwh_mes > 0:
            partes.append(f"Ahorro estimado: {fila.kwh_mes:.0f} kWh/mes ≈ {_pesos(fila.cop_cliente_mes)}/mes.")
        if fila.kw_punta > 0:
            partes.append(f"Libera {fila.kw_punta * 1000:.0f} W en la hora pico.")
        return " ".join(partes)

    r["justificacion"] = [frase(f) for f in r.itertuples()]
    return r[["id_hogar", "prioridad", "id_producto", "nombre", "senal", "kwh_mes", "kw_punta",
              "cop_cliente_mes", "valor_epm_mes", "puntaje", "justificacion"]]
