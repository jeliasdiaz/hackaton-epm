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
         f"caso base: {_pct(config.REDUCCION_PREPAGO)} de baja del consumo; escenario: "
         f"{_pct(config.REDUCCION_PREPAGO_EVIDENCIA)} (experimento de Ciudad del Cabo). Para EPM vale el "
         f"{_pct(config.VALOR_MORA_EVITADA)} de la factura en riesgo. Va primero en su plan",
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


def _sol_y_punta_mes(v: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """kWh/mes de 9 a. m. a 4 p. m. (cuando produce un panel) y de 6 a 10 p. m. (la hora pico)."""
    return v["kwh_sol_dia"] * 30.4, v["kwh_dia"] * v["pct_punta"] * 30.4


def _ruta_solar(v: pd.DataFrame, det: pd.DataFrame, estr: pd.Series) -> pd.Series:
    """La señal solar que le toca a cada hogar cuando su riesgo de mora es bajo (None si ninguna).
    - Sin paneles y potencial alto (estrato 3 o más y consumo alto): paneles; con batería si consume más
      por hora en la punta que por hora de sol (la batería lleva el sol a la hora pico).
    - Sin paneles y potencial bajo: solar comunitaria, sin instalar nada.
    - Con paneles y excedente que podría cubrir su punta: baterías."""
    tiene_paneles = det["solar"].astype(bool)
    sol_mes, punta_mes = _sol_y_punta_mes(v)
    de_noche = (punta_mes / len(config.HORAS_PUNTA)) > (sol_mes / len(config.HORAS_SOL))
    potencial = (estr >= 3) & (v["kwh_mes"] > config.POTENCIAL_SOLAR_KWH_MES)
    desplazable = np.minimum(v["exporta_kwh_mes"], punta_mes)
    ruta = pd.Series(None, index=v.index, dtype=object)
    ruta[~tiene_paneles & potencial & ~de_noche] = "solar_de_dia"
    ruta[~tiene_paneles & potencial & de_noche] = "solar_de_noche"
    ruta[~tiene_paneles & ~potencial] = "solar_sin_instalar"
    ruta[tiene_paneles & (desplazable > config.UMBRAL_SENAL["excedente_solar"])] = "excedente_solar"
    return ruta


def siguiente_paso(v: pd.DataFrame, det: pd.DataFrame, prob: pd.Series, estrato: pd.Series,
                   catalogo_: pd.DataFrame) -> pd.DataFrame:
    """La ruta, no la exclusión: a los hogares de riesgo alto hoy se les ofrece primero prepago con crédito y
    eficiencia. Cuando lleven MESES_GRADUACION meses seguidos bajo el corte, pasan a la ruta solar que les toca."""
    idx = v.index
    prob = prob.reindex(idx).fillna(0)
    estr = estrato.reindex(idx).astype("Float64").fillna(3).astype(float)
    ruta = _ruta_solar(v, det.reindex(idx), estr)
    alto = (prob >= config.UMBRAL_RIESGO_PRODUCTO) & ruta.notna()
    nombres = catalogo_.drop_duplicates("id_producto").set_index("id_producto")["nombre"]
    filas = []
    for h in idx[alto.to_numpy()]:
        producto = config.PRODUCTO_POR_SENAL[ruta[h]]
        nombre = str(nombres.get(producto, producto))
        filas.append({"id_hogar": h, "senal": ruta[h], "id_producto": producto, "nombre": nombre,
                      "texto": f"Siguiente paso: cuando lleve {config.MESES_GRADUACION} meses seguidos con riesgo de "
                               f"mora bajo, pasa a «{nombre}»."})
    return pd.DataFrame(filas, columns=["id_hogar", "senal", "id_producto", "nombre", "texto"])


def financiable(ahorro_cop_mes, cuotas: int = config.RENUEVE_CUOTAS,
                tasa: float = config.RENUEVE_TASA_MENSUAL) -> np.ndarray:
    """Plan Renueve: cuánto puede costar el cambio de equipos para que una cuota igual al ahorro lo pague en
    `cuotas` meses (valor presente del ahorro a la tasa mensual). Con esa cuota, la factura no sube."""
    a = np.asarray(ahorro_cop_mes, float)
    factor = cuotas if tasa == 0 else (1 - (1 + tasa) ** -cuotas) / tasa
    return a * factor


def supuestos_capas() -> pd.DataFrame:
    """Lo que se supone en las propuestas fuera del catálogo (capa digital, Plan Renueve y ruta solar)."""
    s = config.SEMAFORO_EMBALSE
    filas = [
        ("AHORRO_INTELIGENTE", "Coach hídrico", "A todos, sin pedirlo (se puede salir)",
         f"{_pct(config.EFECTO_COACH)} del consumo: el promedio de los reportes de Opower en ~600 mil hogares "
         "(Allcott 2011); 6,3 % en el decil que más consume y 0,3 % en el que menos",
         f"Semáforo de embalses: verde desde {_pct(s['verde'])}, amarillo desde {_pct(s['amarillo'])} (cortes "
         f"nuestros). Alerta el día {config.COACH_DIA_ALERTA}; rojo si la proyección pasa la meta más "
         f"{_pct(config.COACH_TOLERANCIA)}"),
        ("CONTROL_CONSUMO", "Billetera energética",
         f"Riesgo de mora bajo y estrato {', '.join(map(str, config.BILLETERA_ESTRATOS))}; el hogar la pide",
         "0 %: su valor es que un alza no llegue por sorpresa. La evidencia de alertas y visores es de un dígito",
         "Presupuesto = su meta del mes en pesos; alertas al " + ", ".join(_pct(a) for a in config.BILLETERA_ALERTAS)),
        ("RENUEVE", "Plan Renueve (modalidad de pago de " + " y ".join(config.RENUEVE_PRODUCTOS) + ")",
         "Hogares con ahorro en eficiencia o en EPM a tu puerta",
         f"Monto que su ahorro paga solo en {config.RENUEVE_CUOTAS} cuotas al "
         f"{100 * config.RENUEVE_TASA_MENSUAL:.1f} % mensual (valor presente del ahorro)".replace(".", ","),
         "EPM no puede financiar electrodomésticos (Consejo de Estado, programa Somos cerrado en 2023): lo "
         "financia un aliado, o EPM solo lo que es parte del servicio, como la conexión a gas ⚠️"),
        ("RUTA_SOLAR", "Siguiente paso de los hogares de riesgo alto", "Riesgo alto hoy",
         "El de su producto solar cuando pase a la ruta",
         f"{config.MESES_GRADUACION} meses seguidos bajo el corte de riesgo alto"),
    ]
    return pd.DataFrame(filas, columns=["codigo", "Propuesta", "A quién", "Efecto que suponemos", "Reglas"])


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

    # Grupos de la política (config.PRODUCTO_POR_SENAL): riesgo alto → prepago + eficiencia primero; la ruta solar
    # le queda como siguiente paso (siguiente_paso), no se le niega.
    riesgo_alto = prob >= config.UMBRAL_RIESGO_PRODUCTO
    sol_mes, punta_mes = _sol_y_punta_mes(v)
    ruta = _ruta_solar(v, det, estr)
    adopcion_solar = 1 - prob

    agregar("solar_de_dia", ~riesgo_alto & (ruta == "solar_de_dia"),
            (ah["solar_de_dia"] * sol_mes).clip(upper=config.TOPE_SOLAR_CONSUMO * v["kwh_mes"]), 0.0, 0.0,
            fa["solar_de_dia"] * adopcion_solar,
            [f"Consume {s:.0f} kWh/mes de 9 a. m. a 4 p. m., cuando produce un panel, y menos por hora en la "
             f"hora pico ({p:.0f} kWh/mes)." for s, p in zip(sol_mes, punta_mes)])

    bateria = ah["solar_de_noche"] * punta_mes             # lo que la batería lleva a la punta
    agregar("solar_de_noche", ~riesgo_alto & (ruta == "solar_de_noche"),
            (ah["solar_de_dia"] * sol_mes + bateria).clip(upper=config.TOPE_SOLAR_CONSUMO * v["kwh_mes"]),
            bateria / HORAS_PUNTA_MES, 0.0, fa["solar_de_noche"] * adopcion_solar,
            [f"Consume más de noche: {p:.0f} kWh/mes entre 6 y 10 p. m. frente a {s:.0f} kWh/mes de 9 a. m. a 4 p. m. "
             f"Sin batería, un panel no toca su hora pico." for s, p in zip(sol_mes, punta_mes)])

    agregar("solar_sin_instalar", ~riesgo_alto & (ruta == "solar_sin_instalar"), 0.0,
            ah["solar_sin_instalar"] * punta_mes / HORAS_PUNTA_MES, 0.0, fa["solar_sin_instalar"] * adopcion_solar,
            [f"Consume {k:.0f} kWh/mes: poco para que un panel propio se pague, pero puede participar en una planta "
             f"solar virtual y correr parte de sus {p:.0f} kWh/mes de la hora pico." for k, p in zip(v["kwh_mes"], punta_mes)])

    # Ya tiene paneles: lo que inyecta de día podría cubrir lo que compra en la punta (con baterías).
    # No baja los kWh del mes (corre energía de hora), sí la demanda en punta.
    desplazable = np.minimum(v["exporta_kwh_mes"], punta_mes)
    agregar("excedente_solar", ~riesgo_alto & (ruta == "excedente_solar"), 0.0,
            desplazable / HORAS_PUNTA_MES, 0.0, fa["excedente_solar"],
            [f"Tiene paneles: inyecta {e:.0f} kWh/mes a la red de día y compra {p:.0f} kWh/mes en la hora pico."
             for e, p in zip(v["exporta_kwh_mes"], punta_mes)])

    # Riesgo alto: prepago con crédito (ice/prepago.py) y eficiencia que lo acompaña. Caso base: el prepago no
    # baja el consumo (REDUCCION_PREPAGO = 0); la evidencia de Ciudad del Cabo va como escenario en El Niño.
    r, ev = config.REDUCCION_PREPAGO, config.REDUCCION_PREPAGO_EVIDENCIA
    agregar("riesgo_mora", riesgo_alto, r * v["kwh_mes"], r * punta_mes / HORAS_PUNTA_MES,
            prob * valor_ref.reindex(idx).fillna(0) * config.VALOR_MORA_EVITADA, fa["riesgo_mora"],
            ["Riesgo de mora alto en la próxima factura. Con prepago no hay facturas vencidas y, si se queda sin "
             f"saldo, el crédito lo cubre. En Ciudad del Cabo el consumo bajó ~{ev:.0%} al pasar a prepago; no lo "
             "contamos en su ahorro."] * len(idx))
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
    # Plan Renueve: en eficiencia y EPM a tu puerta, cuánto puede costar el cambio para que lo pague su ahorro
    renueve = r["id_producto"].isin(config.RENUEVE_PRODUCTOS) & (r["cop_cliente_mes"] > 0)
    r["financiable_cop"] = np.where(renueve, financiable(r["cop_cliente_mes"]), 0.0).round(-3)

    def frase(fila) -> str:
        partes = [fila.senal_texto]
        if fila.kwh_mes > 0:
            partes.append(f"Ahorro estimado: {fila.kwh_mes:.0f} kWh/mes ≈ {_pesos(fila.cop_cliente_mes)}/mes.")
        if fila.kw_punta > 0:
            partes.append(f"Libera {fila.kw_punta * 1000:.0f} W en la hora pico.")
        if fila.financiable_cop > 0:
            partes.append(f"Plan Renueve: su ahorro paga un cambio de equipos de hasta {_pesos(fila.financiable_cop)} "
                          f"en {config.RENUEVE_CUOTAS} cuotas, sin que le suba la factura.")
        return " ".join(partes)

    r["justificacion"] = [frase(f) for f in r.itertuples()]
    return r[["id_hogar", "prioridad", "id_producto", "nombre", "senal", "kwh_mes", "kw_punta",
              "cop_cliente_mes", "valor_epm_mes", "puntaje", "financiable_cop", "justificacion"]]
