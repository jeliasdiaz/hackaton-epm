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


def _pct(x: float) -> str:
    return f"{100 * x:.0f} %"


def supuestos() -> pd.DataFrame:
    """De dónde sale cada recomendación y su ahorro, en palabras y con las cifras de config.
    Lo muestra el tablero: el hogar no tiene hoy el producto; el ahorro es una estimación nuestra."""
    um, ah, fa = config.UMBRAL_SENAL, config.AHORRO_SENAL, config.FACTIBILIDAD
    filas = [
        ("carga_base_alta", "Consumo permanente alto",
         f"más de {config.UMBRAL_BASE_ALTA_W:.0f} W que nunca se apagan",
         f"{_pct(config.FACTOR_RECUPERABLE['s_base'])} de lo que pasa de {config.ANCLAS['s_base'][0]:.0f} W "
         "(nevera nueva, desconectar lo que queda en espera)", _pct(fa["carga_base_alta"])),
        ("noche_alta", "Iluminación y TV altas en la noche", f"más de {um['noche_alta']:.0f} kWh/mes",
         f"{_pct(ah['noche_alta'])} de ese consumo (LED y apagar lo que no se usa)", _pct(fa["noche_alta"])),
        ("picos_alta_potencia", "Picos de alta potencia (ducha eléctrica u otro aparato)",
         f"picos en el {_pct(config.UMBRAL_DUCHA_DIAS)} de las mañanas o más de {um['picos_alta_potencia']:.0f} kWh/mes",
         f"{_pct(ah['picos_alta_potencia'])} de ese consumo (pasar la ducha o el calentador a gas)",
         _pct(fa["picos_alta_potencia"])),
        ("motores_reactiva", "Motores (lavadora u otros)",
         f"{config.UMBRAL_MOTOR_HORAS_SEMANA:.1f} horas por semana o más de {um['motores_reactiva']:.0f} kWh/mes".replace(".", ","),
         f"{_pct(ah['motores_reactiva'])} de ese consumo (mantenimiento)", _pct(fa["motores_reactiva"])),
        ("solar_de_dia", "Potencial solar alto y consume más de día",
         f"P(mora) bajo {_pct(config.UMBRAL_RIESGO_PRODUCTO)}, más de {config.POTENCIAL_SOLAR_KWH_MES:.0f} kWh/mes, "
         "estrato 3 o más, sin paneles, y por hora consume más de 9 a. m. a 4 p. m. que de 6 a 10 p. m.",
         f"los paneles cubren el {_pct(ah['solar_de_dia'])} de lo que consume de 9 a. m. a 4 p. m., "
         f"sin pasar del {_pct(config.TOPE_SOLAR_CONSUMO)} del consumo del mes",
         f"{_pct(fa['solar_de_dia'])} × (1 − P(mora))"),
        ("solar_de_noche", "Potencial solar alto y consume más de noche",
         f"igual que el anterior, pero por hora consume más de 6 a 10 p. m. que de 9 a. m. a 4 p. m.",
         f"lo mismo que solar, más el {_pct(ah['solar_de_noche'])} de su consumo en la hora pico, que cubre la "
         f"batería con el sol del día (tope: {_pct(config.TOPE_SOLAR_CONSUMO)} del consumo del mes)",
         f"{_pct(fa['solar_de_noche'])} × (1 − P(mora))"),
        ("excedente_solar", "Ya tiene paneles (se ve en la energía que inyecta)",
         f"P(mora) bajo {_pct(config.UMBRAL_RIESGO_PRODUCTO)} y más de {um['excedente_solar']:.0f} kWh/mes "
         "inyectados que podrían cubrir la punta",
         "guardar lo que inyecta de día para la noche: baja la demanda en punta, no los kWh del mes",
         _pct(fa["excedente_solar"])),
        ("solar_sin_instalar", "Potencial solar bajo",
         f"P(mora) bajo {_pct(config.UMBRAL_RIESGO_PRODUCTO)} y {config.POTENCIAL_SOLAR_KWH_MES:.0f} kWh/mes o menos "
         "(o estrato 1 o 2): el panel propio tardaría mucho en pagarse",
         f"corre el {_pct(ah['solar_sin_instalar'])} de lo que consume en punta a otra hora: "
         "baja la demanda en punta, no los kWh del mes", f"{_pct(fa['solar_sin_instalar'])} × (1 − P(mora))"),
        ("riesgo_mora", "Riesgo de mora alto", f"P(mora) de {_pct(config.UMBRAL_RIESGO_PRODUCTO)} o más",
         f"el consumo baja {_pct(config.REDUCCION_PREPAGO)} al pasar a prepago (experimento de Ciudad del Cabo); "
         f"para EPM además vale el {_pct(config.VALOR_MORA_EVITADA)} de la factura en riesgo. Va primero en su plan",
         _pct(fa["riesgo_mora"])),
        ("prepago_acompanado", "Riesgo de mora alto (acompaña el prepago)",
         f"P(mora) de {_pct(config.UMBRAL_RIESGO_PRODUCTO)} o más",
         "diagnóstico si se queda sin saldo antes de terminar el mes; su ahorro es el de sus otras señales de "
         "eficiencia, si las tiene. Va segundo en su plan", _pct(fa["prepago_acompanado"])),
    ]
    t = pd.DataFrame(filas, columns=["senal", "Señal en el consumo", "Se marca cuando", "Ahorro que suponemos",
                                     "Adopción supuesta"])
    t.insert(1, "Producto", t["senal"].map(config.PRODUCTO_POR_SENAL))
    return t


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

    um, ah, fa = config.UMBRAL_SENAL, config.AHORRO_SENAL, config.FACTIBILIDAD
    recuperable_w = (v["base_w"] - config.ANCLAS["s_base"][0]).clip(lower=0) * config.FACTOR_RECUPERABLE["s_base"]
    agregar("carga_base_alta", det["carga_base_alta"], recuperable_w * HORAS_MES / 1000, recuperable_w / 1000, 0.0,
            fa["carga_base_alta"],
            [f"Consumo permanente de {b:.0f} W, {b / mediana_base:.1f} veces la mediana de los hogares: "
             f"suele ser una nevera vieja o aparatos siempre conectados." for b in v["base_w"]])

    agregar("noche_alta", u["iluminacion_tv_kwh_mes"] > um["noche_alta"], ah["noche_alta"] * u["iluminacion_tv_kwh_mes"],
            ah["noche_alta"] * u["iluminacion_tv_punta_kwh_mes"] / HORAS_PUNTA_MES, 0.0, fa["noche_alta"],
            [f"La iluminación y la TV suman {x:.0f} kWh/mes en la noche." for x in u["iluminacion_tv_kwh_mes"]])

    a = ah["picos_alta_potencia"]
    agregar("picos_alta_potencia", det["ducha_electrica"] | (u["alta_potencia_kwh_mes"] > um["picos_alta_potencia"]),
            a * u["alta_potencia_kwh_mes"], a * u["alta_potencia_punta_kwh_mes"] / HORAS_PUNTA_MES, 0.0,
            fa["picos_alta_potencia"],
            [f"Picos de alta potencia en el {f:.0%} de las mañanas (ducha eléctrica u otro aparato potente): "
             f"{x:.0f} kWh/mes." for f, x in zip(det["frac_mananas_con_pico"], u["alta_potencia_kwh_mes"])])

    a = ah["motores_reactiva"]
    agregar("motores_reactiva", det["lavado_frecuente"] | (u["motores_kwh_mes"] > um["motores_reactiva"]),
            a * u["motores_kwh_mes"], a * u["motores_punta_kwh_mes"] / HORAS_PUNTA_MES, 0.0, fa["motores_reactiva"],
            [f"Motores (lavadora u otros) con {h:.1f} horas por semana de energía reactiva alta: {x:.0f} kWh/mes."
             for h, x in zip(det["horas_motor_semana"], u["motores_kwh_mes"])])

    # Grupos de la política (config.PRODUCTO_POR_SENAL): riesgo alto → prepago + eficiencia y nada solar.
    riesgo_alto = prob >= config.UMBRAL_RIESGO_PRODUCTO
    tiene_paneles = det["solar"].astype(bool)
    sol_mes = v["kwh_sol_dia"] * 30.4                       # kWh/mes de 9 a. m. a 4 p. m.
    punta_mes = v["kwh_dia"] * v["pct_punta"] * 30.4        # kWh/mes de 6 a 10 p. m.
    # ¿Consume más de noche? Su consumo por hora en la punta supera su consumo por hora de sol.
    de_noche = (punta_mes / len(config.HORAS_PUNTA)) > (sol_mes / len(config.HORAS_SOL))
    potencial = (estr >= 3) & (v["kwh_mes"] > config.POTENCIAL_SOLAR_KWH_MES)
    ruta_solar = ~riesgo_alto & ~tiene_paneles
    adopcion_solar = 1 - prob

    agregar("solar_de_dia", ruta_solar & potencial & ~de_noche,
            (ah["solar_de_dia"] * sol_mes).clip(upper=config.TOPE_SOLAR_CONSUMO * v["kwh_mes"]), 0.0, 0.0,
            fa["solar_de_dia"] * adopcion_solar,
            [f"Consume {s:.0f} kWh/mes de 9 a. m. a 4 p. m., cuando produce un panel, y menos por hora en la "
             f"hora pico ({p:.0f} kWh/mes)." for s, p in zip(sol_mes, punta_mes)])

    bateria = ah["solar_de_noche"] * punta_mes             # lo que la batería lleva a la punta
    agregar("solar_de_noche", ruta_solar & potencial & de_noche,
            (ah["solar_de_dia"] * sol_mes + bateria).clip(upper=config.TOPE_SOLAR_CONSUMO * v["kwh_mes"]),
            bateria / HORAS_PUNTA_MES, 0.0, fa["solar_de_noche"] * adopcion_solar,
            [f"Consume más de noche: {p:.0f} kWh/mes entre 6 y 10 p. m. frente a {s:.0f} kWh/mes de 9 a. m. a 4 p. m. "
             f"Sin batería, un panel no toca su hora pico." for s, p in zip(sol_mes, punta_mes)])

    agregar("solar_sin_instalar", ruta_solar & ~potencial, 0.0,
            ah["solar_sin_instalar"] * punta_mes / HORAS_PUNTA_MES, 0.0, fa["solar_sin_instalar"] * adopcion_solar,
            [f"Consume {k:.0f} kWh/mes: poco para que un panel propio se pague, pero puede participar en una planta "
             f"solar virtual y correr parte de sus {p:.0f} kWh/mes de la hora pico." for k, p in zip(v["kwh_mes"], punta_mes)])

    # Ya tiene paneles: lo que inyecta de día podría cubrir lo que compra en la punta (con baterías).
    # No baja los kWh del mes (corre energía de hora), sí la demanda en punta.
    desplazable = np.minimum(v["exporta_kwh_mes"], punta_mes)
    agregar("excedente_solar", ~riesgo_alto & tiene_paneles & (desplazable > um["excedente_solar"]), 0.0,
            desplazable / HORAS_PUNTA_MES, 0.0, fa["excedente_solar"],
            [f"Tiene paneles: inyecta {e:.0f} kWh/mes a la red de día y compra {p:.0f} kWh/mes en la hora pico."
             for e, p in zip(v["exporta_kwh_mes"], punta_mes)])

    # Riesgo alto: prepago con crédito (ice/prepago.py), que además baja el consumo, y eficiencia que lo acompaña.
    r = config.REDUCCION_PREPAGO
    agregar("riesgo_mora", riesgo_alto, r * v["kwh_mes"], r * punta_mes / HORAS_PUNTA_MES,
            prob * valor_ref.reindex(idx).fillna(0) * config.VALOR_MORA_EVITADA, fa["riesgo_mora"],
            [f"Probabilidad de mora de {p:.0%} en la próxima factura. Con prepago no hay facturas vencidas, el crédito "
             f"lo cubre si se queda sin saldo y el consumo suele bajar (~{r:.0%} en Ciudad del Cabo)." for p in prob])
    agregar("prepago_acompanado", riesgo_alto, 0.0, 0.0, 0.0, fa["prepago_acompanado"],
            ["Acompaña el prepago: si se queda sin saldo antes de terminar el mes, se revisa su consumo para ajustar "
             "su meta y su recarga."] * len(idx))

    s = pd.concat(partes).rename_axis("id_hogar").reset_index()
    s["cop_cliente_mes"] = s["kwh_mes"] * s["id_hogar"].map(precio).fillna(0)
    s["puntaje"] = (s["cop_cliente_mes"] + s["kw_punta"] * config.VALOR_KW_PUNTA_COP_MES + s["valor_epm_mes"]) * s["factibilidad"]
    # Paquete de riesgo alto: primero el prepago, luego la eficiencia que lo acompaña, luego lo demás por puntaje
    orden = {senal: len(config.PAQUETE_RIESGO) - i for i, senal in enumerate(config.PAQUETE_RIESGO)}
    s["paquete"] = s["senal"].map(orden).fillna(0).astype(int)
    return s


def recomendar(s: pd.DataFrame, portafolio: pd.DataFrame) -> pd.DataFrame:
    """Top de productos por hogar, con su justificación. Si varias señales llevan al mismo producto
    (p. ej. carga base e iluminación → diagnóstico de eficiencia), van en una sola recomendación."""
    cat = portafolio.drop_duplicates("senal", keep="first")[["senal", "id_producto", "nombre"]]
    r = (s.merge(cat, on="senal", how="inner").sort_values("puntaje", ascending=False)
         .groupby(["id_hogar", "id_producto", "nombre"], as_index=False)
         .agg(senal=("senal", " + ".join), senal_texto=("senal_texto", " ".join), kwh_mes=("kwh_mes", "sum"),
              kw_punta=("kw_punta", "sum"), cop_cliente_mes=("cop_cliente_mes", "sum"),
              valor_epm_mes=("valor_epm_mes", "sum"), puntaje=("puntaje", "sum"), paquete=("paquete", "max"))
         .sort_values(["id_hogar", "paquete", "puntaje"], ascending=[True, False, False]))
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
