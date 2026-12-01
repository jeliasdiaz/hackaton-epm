"""Datos sintéticos con el esquema del reto, para construir y probar sin los datos reales.

- Calibrados con la curva promedio que publica el portal (≈ 5 kWh/día por hogar).
- Cada hogar tiene una "verdad" conocida (nevera vieja, ducha eléctrica, lavado frecuente,
  paneles solares) para validar los detectores de usos: los datos reales no traen
  etiquetas por aparato.
- Traen suciedad a propósito (huecos, duplicados, horas en UTC, errores de medición) para
  que la limpieza se pruebe antes de ver los datos reales.

No son los datos de EPM ni se parecen a un hogar real en particular: sirven para probar el código.

Uso:  uv run python -m ice.sintetico [--hogares 22] [--meses 18] [--semilla 42]
      uv run python -m ice.sintetico --formato epm    # los 5 archivos del diccionario de EPM
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ice import config, portafolio

# Consumo promedio por hora (kWh) de "un hogar del reto", publicado en el portal.
CURVA_PORTAL = np.array([0.19, 0.16, 0.14, 0.13, 0.12, 0.13, 0.16, 0.17, 0.17, 0.20, 0.24, 0.24,
                         0.24, 0.25, 0.24, 0.22, 0.21, 0.21, 0.23, 0.28, 0.30, 0.30, 0.28, 0.25])
FIN = pd.Timestamp("2026-09-30 23:00")   # mismo periodo que los datos reales: abril 2025 a septiembre 2026

# Códigos y nombres del portafolio real; la señal que atiende cada uno está en config.PRODUCTO_POR_SENAL.
# Pagos: el logit de pagar tarde y los días de atraso (gamma de forma 2 y escala base + fragilidad × factor).
# Calibrados a ojo para que haya atrasos frecuentes y una parte de más de 15 días que el modelo pueda separar.
PAGO_LOGIT_BASE = -2.0
PAGO_DIAS_BASE = 3.0
PAGO_DIAS_FRAGILIDAD = 16.0

PORTAFOLIO = [
    ("EFICIENCIA", "Eficiencia energética (diagnóstico energético profundo)"),
    ("SOLAR", "Solar"),
    ("SOLAR_COMUNITARIA", "Solar comunitaria (VPP)"),
    ("SOLAR_BATERIAS", "Solar + Baterías"),
    ("EPM_A_TU_PUERTA", "EPM a tu puerta"),
    ("PREPAGO", "Energía prepago"),
]
MUNICIPIOS = ["Medellín", "Medellín", "Medellín", "Bello", "Envigado", "Itagüí"]
PERFILES = ["noche", "mediodia", "madrugador", "plano"]


def _forma_actividad(perfil: str) -> np.ndarray:
    """Consumo por encima de la carga base, por hora, según el perfil del hogar."""
    act = CURVA_PORTAL - CURVA_PORTAL.min()
    if perfil == "plano":
        forma = 0.5 * act + 0.5 * act.mean()
    else:
        f = np.ones(24)
        if perfil == "noche":
            f[19:24], f[10:15] = 1.5, 0.7
        elif perfil == "mediodia":
            f[10:15], f[19:23] = 1.6, 0.85
        elif perfil == "madrugador":
            f[5:9], f[19:23] = 2.5, 0.9
        forma = act * f
    return forma / forma.mean() * act.mean()


def _temperatura(dias: pd.DatetimeIndex, rng: np.random.Generator) -> np.ndarray:
    """Temperatura media diaria tipo Medellín: poca variación anual y un periodo cálido."""
    doy = dias.day_of_year.to_numpy()
    estacional = 22.3 + 0.6 * np.sin(2 * np.pi * (doy - 60) / 365)
    ruido = np.zeros(len(dias))
    for i in range(1, len(dias)):
        ruido[i] = 0.8 * ruido[i - 1] + rng.normal(0, 0.45)
    calido = ((dias >= "2026-01-01") & (dias < "2026-05-01")).astype(float)
    return estacional + ruido + calido


def _hogares(n: int, rng: np.random.Generator) -> pd.DataFrame:
    ancho = 2 if n < 100 else len(str(n))
    estrato = rng.choice([1, 2, 3, 4, 5, 6], size=n, p=[0.15, 0.30, 0.28, 0.14, 0.09, 0.04])
    h = pd.DataFrame({
        "id_hogar": [f"H{i:0{ancho}d}" for i in range(1, n + 1)],
        "estrato": estrato,
        "municipio": rng.choice(MUNICIPIOS, size=n),
        "prepago": False,
        "usa_app": rng.random(n) < 0.6,
        "perfil": rng.choice(PERFILES, size=n, p=[0.35, 0.25, 0.15, 0.25]),
        "nevera_vieja": rng.random(n) < 0.3,
        "ducha_electrica": rng.random(n) < np.where(estrato <= 3, 0.30, 0.10),
        "lavadora_frecuente": rng.random(n) < 0.45,
        "solar": False,
        "nivel": rng.lognormal(0, 0.3, n),
        "sens_temp": rng.uniform(0.01, 0.06, n),
        "fragilidad": np.clip(rng.beta(2, 5, n) + np.where(estrato <= 2, 0.15, 0.0), 0, 1),
        "inicio_meses": np.where(rng.random(n) < 0.3, rng.integers(2, 7, n), 0),
    })
    base = rng.lognormal(np.log(80), 0.2, n)
    h["base_w"] = np.where(h["nevera_vieja"], base + rng.uniform(110, 160, n), base)
    # 1 o 2 hogares con paneles solares (estrato 3 o más), para probar el detector
    candidatos = np.flatnonzero(estrato >= 3)
    if n >= 10 and len(candidatos):
        elegidos = rng.choice(candidatos, size=min(2, len(candidatos)), replace=False)
        h.loc[elegidos, "solar"] = True
    h["solar_kw"] = np.where(h["solar"], rng.uniform(1.5, 3.0, n), 0.0)
    return h


def _consumo(h, horas: pd.DatetimeIndex, temp_hora: np.ndarray, rng: np.random.Generator) -> pd.DataFrame:
    """Serie horaria de un hogar: carga base + actividad + ducha + lavado − solar."""
    n = len(horas)
    hora = horas.hour.to_numpy()
    dow = horas.day_of_week.to_numpy()
    mes = horas.month.to_numpy()
    dia = (horas - horas[0].normalize()).days.to_numpy()
    n_dias = int(dia.max()) + 1

    factor_temp = np.clip(1 + h.sens_temp * (temp_hora - 22.0), 0.85, 1.3)
    base = h.base_w / 1000 * rng.lognormal(0, 0.08, n) * factor_temp   # ciclos del compresor
    act = _forma_actividad(h.perfil)[hora] * h.nivel
    act = np.where((dow >= 5) & (hora >= 9) & (hora <= 15), act * 1.25, act)   # fin de semana en casa
    act = np.where((mes == 12) & (hora >= 18), act * 1.2, act)                 # luces de diciembre
    act = act * rng.lognormal(-0.03, 0.25, n) * factor_temp

    ducha = np.zeros(n)
    if h.ducha_electrica:
        hay = rng.random(n_dias) < 0.75
        hora_ducha = rng.choice([5, 6, 7], size=n_dias, p=[0.3, 0.45, 0.25])
        energia = rng.uniform(0.7, 1.2, n_dias)
        sel = hay[dia] & (hora == hora_ducha[dia])
        ducha[sel] = energia[dia[sel]]

    lavado = np.zeros(n)
    hay = rng.random(n_dias) < (2.5 / 7 if h.lavadora_frecuente else 1 / 7)
    inicio = rng.integers(9, 15, n_dias)
    duracion = rng.integers(1, 3, n_dias)
    energia = rng.uniform(0.35, 0.6, n_dias)
    sel = hay[dia] & (hora >= inicio[dia]) & (hora < inicio[dia] + duracion[dia])
    lavado[sel] = energia[dia[sel]]

    total = base + act + ducha + lavado
    kvarh = (base * (0.5 if h.nevera_vieja else 0.35) + act * 0.12 + lavado * config.TAN_PHI_MOTOR)
    kvarh = kvarh * rng.lognormal(0, 0.1, n)

    exportada = np.zeros(n)
    if h.solar:
        sol = np.clip(np.sin(np.pi * (hora + 0.5 - 6) / 12), 0, None)
        nubes = rng.uniform(0.3, 1.0, n_dias)
        neto = total - h.solar_kw * sol * nubes[dia]
        exportada = np.clip(-neto, 0, None)
        total = np.clip(neto, 0, None)

    voltaje = 120 + rng.normal(0, 1.5, n) - np.isin(hora, [19, 20, 21]) * 2.0
    corriente = np.sqrt(total**2 + kvarh**2) * 1000 / voltaje
    return pd.DataFrame({
        "id_hogar": h.id_hogar, "ts": horas, "kwh": total.round(4), "kvarh": kvarh.round(4),
        "corriente_a": corriente.round(2), "voltaje_v": voltaje.round(1), "kwh_exportada": exportada.round(4),
    })


def _quitar_horas(df: pd.DataFrame, inicio_meses: int, rng: np.random.Generator) -> pd.DataFrame:
    """Historia más corta para algunos hogares y apagones/huecos de lectura para todos."""
    n = len(df)
    conservar = np.ones(n, bool)
    if inicio_meses:
        corte = df["ts"].iloc[0] + pd.DateOffset(months=int(inicio_meses))
        conservar &= (df["ts"] >= corte).to_numpy()
    for _ in range(int(rng.integers(8, 20))):
        a = int(rng.integers(0, n))
        largo = int(rng.choice([1, 2, 3, 6, 12, 24, 72, 168], p=[0.25, 0.15, 0.1, 0.15, 0.1, 0.1, 0.1, 0.05]))
        conservar[a:a + largo] = False
    return df[conservar]


def _tarifa(periodos: pd.PeriodIndex, rng: np.random.Generator) -> pd.Series:
    """Costo unitario ($/kWh) con alza gradual y un tramo caro (periodo cálido)."""
    t = 850 * (1 + 0.006 * np.arange(len(periodos)))
    caro = np.array([(p >= pd.Period("2026-02", "M")) and (p <= pd.Period("2026-05", "M")) for p in periodos])
    return pd.Series(t * (1 + 0.06 * caro) * rng.normal(1, 0.005, len(periodos)), index=periodos)


def _facturacion(h, consumo_mes: pd.Series, tarifa: pd.Series, rng: np.random.Generator):
    """Facturas, pagos y notificaciones de un hogar. La mora depende de su fragilidad,
    del tamaño de la factura, de la mora anterior, de las primas y del uso de la app."""
    facturas, pagos, notificaciones = [], [], []
    mora_anterior, valores = 0, []
    mediana_kwh = consumo_mes.median() if len(consumo_mes) else 0
    for periodo, kwh in consumo_mes.items():
        t = float(tarifa[periodo])
        subsidio = min(kwh, config.CONSUMO_SUBSISTENCIA_KWH) * t * config.SUBSIDIO_REFERENCIA.get(h.estrato, 0.0)
        contribucion = kwh * t * config.CONTRIBUCION_REFERENCIA if h.estrato >= 5 else 0.0
        valor = kwh * t - subsidio + contribucion
        emision = (periodo + 1).to_timestamp() + pd.Timedelta(days=4)
        vencimiento = emision + pd.Timedelta(days=15)
        valores.append(valor)
        promedio = np.mean(valores)
        relativo = valor / promedio if promedio > 0 else 1.0   # un mes con solar puede dar factura $0
        prima = vencimiento.month in (6, 12)
        # Pagar tarde es común; atrasarse más de 15 días se concentra en los hogares frágiles.
        logit = (PAGO_LOGIT_BASE + 3.5 * h.fragilidad + 1.6 * (relativo - 1) + 1.3 * mora_anterior
                 - 0.7 * prima - 0.4 * h.usa_app + rng.normal(0, 0.5))
        tarde = rng.random() < 1 / (1 + np.exp(-logit))
        dias = int(rng.gamma(2, PAGO_DIAS_BASE + PAGO_DIAS_FRAGILIDAD * h.fragilidad)) + 1 if tarde else -int(rng.integers(0, 12))
        facturas.append({
            "id_hogar": h.id_hogar, "periodo": str(periodo), "fecha_emision": emision.date(),
            "fecha_vencimiento": vencimiento.date(), "kwh_facturado": round(kwh * rng.normal(1, 0.01), 1),
            "tarifa_cop_kwh": round(t, 2), "subsidio_cop": round(subsidio), "contribucion_cop": round(contribucion),
            "valor_cop": round(valor), "estado": "en_mora" if tarde else "al_dia",
        })
        pagos.append({
            "id_hogar": h.id_hogar, "periodo": str(periodo),
            "fecha_pago": (vencimiento + pd.Timedelta(days=dias)).date(),
            "valor_pagado_cop": round(valor), "dias_mora": max(dias, 0),
        })
        if h.usa_app:
            if rng.random() < 0.8:
                notificaciones.append((h.id_hogar, vencimiento - pd.Timedelta(days=2) + pd.Timedelta(hours=10), "recordatorio_pago"))
            if tarde and rng.random() < 0.9:   # dirigidas: solo a quien ya va tarde
                notificaciones.append((h.id_hogar, vencimiento + pd.Timedelta(days=3, hours=10), "aviso_mora"))
            if kwh > 1.25 * mediana_kwh:
                notificaciones.append((h.id_hogar, emision + pd.Timedelta(hours=9), "alerta_consumo"))
        mora_anterior = int(tarde)
    return facturas, pagos, notificaciones


def _ensuciar(ami: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Duplicados, errores de medición y horas en UTC, como suelen llegar los datos reales."""
    kwh = ami["kwh"].to_numpy().copy()
    errores = rng.choice(len(ami), size=max(1, len(ami) // 5000), replace=False)
    kwh[errores] *= 40
    ami = ami.assign(kwh=kwh)
    duplicados = ami.iloc[rng.choice(len(ami), size=max(1, len(ami) // 300), replace=False)]
    ami = pd.concat([ami, duplicados], ignore_index=True)
    utc = ami["ts"] + pd.Timedelta(hours=5)   # Colombia es UTC−5 todo el año
    return ami.assign(ts=utc.dt.strftime("%Y-%m-%dT%H:%M:%SZ"))


def generar_tablas(n_hogares: int = 22, meses: int = 18, semilla: int = 42, sucio: bool = True) -> dict[str, pd.DataFrame]:
    """Tablas sintéticas "como llegarían", más la verdad por hogar y la temperatura diaria."""
    rng = np.random.default_rng(semilla)
    inicio = FIN.normalize() + pd.Timedelta(days=1) - pd.DateOffset(months=meses)
    horas = pd.date_range(inicio, FIN, freq="h")
    dias = pd.date_range(inicio, FIN.normalize(), freq="D")
    temperatura = pd.Series(_temperatura(dias, rng), index=dias)
    temp_hora = temperatura.reindex(horas.normalize()).to_numpy()
    periodos = pd.period_range(inicio, FIN, freq="M")
    tarifa = _tarifa(periodos, rng)
    hogares = _hogares(n_hogares, rng)

    ami, facturas, pagos, notificaciones = [], [], [], []
    for h in hogares.itertuples(index=False):
        serie = _consumo(h, horas, temp_hora, rng)
        neto = (serie["kwh"] - serie["kwh_exportada"]).groupby(serie["ts"].dt.to_period("M")).sum().clip(lower=0)
        primer_periodo = periodos[0] + int(h.inicio_meses)
        neto = neto[(neto.index >= primer_periodo) & (neto.index < periodos[-1])]   # el último mes aún no se factura
        f, p, nt = _facturacion(h, neto, tarifa, rng)
        facturas += f
        pagos += p
        notificaciones += nt
        ami.append(_quitar_horas(serie, h.inicio_meses, rng))

    ami = pd.concat(ami, ignore_index=True)
    if sucio:
        ami = _ensuciar(ami, rng)

    usuarios_app = hogares.loc[hogares["usa_app"], "id_hogar"]
    for fecha in ("2026-02-15 10:00", "2026-09-15 10:00"):   # campañas de ahorro masivas
        if inicio <= pd.Timestamp(fecha) <= FIN:
            notificaciones += [(i, pd.Timestamp(fecha), "campana_ahorro") for i in usuarios_app]

    return {
        "hogares": hogares[["id_hogar", "estrato", "municipio", "prepago", "usa_app"]],
        "ami": ami,
        "facturas": pd.DataFrame(facturas),
        "pagos": pd.DataFrame(pagos),
        "notificaciones": pd.DataFrame(notificaciones, columns=["id_hogar", "ts", "tipo"]).sort_values(["id_hogar", "ts"]),
        "portafolio": portafolio.catalogo(pd.DataFrame(PORTAFOLIO, columns=["id_producto", "nombre"])),
        "verdad": hogares[["id_hogar", "perfil", "base_w", "nevera_vieja", "ducha_electrica",
                           "lavadora_frecuente", "solar", "fragilidad", "sens_temp"]],
        "temperatura": temperatura.rename("temp_c").rename_axis("fecha").reset_index(),
    }


def a_formato_epm(t: dict[str, pd.DataFrame], corte: str | pd.Timestamp | None = None,
                  semilla: int = 0) -> dict[str, pd.DataFrame]:
    """Las tablas sintéticas con los archivos, columnas y formatos del diccionario de datos de EPM.

    Sirve para probar el adaptador (ice.epm) sin tocar los datos reales. Imita lo que describe el
    diccionario: conceptos como texto de lista de Python, pagos por la plataforma, la foto de mora a
    la fecha de corte, facturas "Cancelada" (pagadas y anuladas) y ajustes de facturas anteriores.
    """
    rng = np.random.default_rng(semilla)
    corte = pd.Timestamp(corte or config.FECHA_CORTE)

    # consumos.csv: hora local sin zona y fases separadas (servicio bifásico: A y B)
    ami = t["ami"]
    ts = pd.to_datetime(ami["ts"], format="mixed")
    if ts.dt.tz is not None:
        ts = ts.dt.tz_convert(config.ZONA_HORARIA).dt.tz_localize(None)
    kvarh = ami["kvarh"] if "kvarh" in ami.columns else pd.Series(0.0, index=ami.index)
    exceso = (kvarh - 0.5 * ami["kwh"]).clip(lower=0).round(4)   # reactiva por encima del 50 % de la activa
    corriente = ami["corriente_a"] if "corriente_a" in ami.columns else pd.Series(np.nan, index=ami.index)
    voltaje = ami["voltaje_v"] if "voltaje_v" in ami.columns else pd.Series(np.nan, index=ami.index)
    consumos = pd.DataFrame({
        "id_service": ami["id_hogar"], "date": ts.dt.strftime("%Y-%m-%d %H:00:00"), "cons": ami["kwh"],
        "injec": ami["kwh_exportada"] if "kwh_exportada" in ami.columns else 0.0,
        "reactive_in": kvarh, "reactive_in_ex": exceso,
        "reactive_cap": rng.uniform(0, 0.01, len(ami)).round(4), "reactive_ex": exceso,
        "ia": corriente / 2, "ib": corriente / 2, "ic": 0.0, "va": voltaje, "vb": voltaje, "vc": 0.0,
    })

    # facturas.csv: solo las emitidas al corte, con el pago tal como se veía ese día
    f = t["facturas"].merge(t["pagos"][["id_hogar", "periodo", "fecha_pago"]], on=["id_hogar", "periodo"], how="left")
    for col in ("fecha_emision", "fecha_vencimiento", "fecha_pago"):
        f[col] = pd.to_datetime(f[col])
    f = f[f["fecha_emision"] <= corte].reset_index(drop=True)
    pagada = (f["fecha_pago"] <= corte).to_numpy()
    usa_app = f["id_hogar"].map(t["hogares"].set_index("id_hogar")["usa_app"]).eq(True).to_numpy()
    digital = pagada & usa_app & (rng.random(len(f)) < 0.85)
    ajuste = rng.random(len(f)) < 0.05
    # «Energía activa» en una línea, partida en componentes de la tarifa (mismos kWh) o repetida
    forma = rng.choice(["una", "componentes", "repetida"], size=len(f), p=[0.6, 0.25, 0.15])
    alumbrado = 9_500

    def conceptos(i: int, fila) -> str:
        kwh, tarifa = float(fila.kwh_facturado), float(fila.tarifa_cop_kwh)
        if forma[i] == "componentes":
            lista = [{"concept": "Energía activa", "quantity": kwh, "unit_value": round(p * tarifa, 4),
                      "total": round(kwh * p * tarifa), "asic_code": "FRT00001"} for p in (0.5, 0.2, 0.3)]
        else:
            lista = [{"concept": "Energía activa", "quantity": kwh, "unit_value": tarifa,
                      "total": round(kwh * tarifa), "asic_code": codigo}
                     for codigo in (("FRT00001", "FRT00002") if forma[i] == "repetida" else ("FRT00001",))]
        if fila.subsidio_cop > 0:
            lista.append({"concept": "Subsidios", "quantity": min(kwh, config.CONSUMO_SUBSISTENCIA_KWH),
                          "unit_value": float("nan"), "total": -int(fila.subsidio_cop), "asic_code": "FRT00001"})
        if fila.contribucion_cop > 0:
            lista.append({"concept": "Contribución", "quantity": kwh, "unit_value": float("nan"),
                          "total": int(fila.contribucion_cop), "asic_code": "FRT00001"})
        lista.append({"concept": "Alumbrado público", "quantity": 1, "unit_value": alumbrado,
                      "total": alumbrado, "asic_code": "FRT00001"})
        if ajuste[i]:   # corrige una factura anterior: no debe sumar a los kWh de esta
            lista.append({"concept": "Ajuste energía activa", "quantity": -3.0, "unit_value": tarifa,
                          "total": round(-3 * tarifa), "asic_code": "FRT00001"})
        return str(lista)

    lista_conceptos = [conceptos(i, fila) for i, fila in enumerate(f.itertuples(index=False))]
    valor = f["valor_cop"] + alumbrado - np.where(ajuste, (3 * f["tarifa_cop_kwh"]).round(), 0)
    estado = np.where(pagada, "Pagada", "Pendiente").astype(object)
    estado[pagada & (rng.random(len(f)) < 0.05)] = "Cancelada"   # "cancelada" en el sentido de pagada
    fecha_pago = f["fecha_pago"].where(pagada)
    plataforma = ["" if not d else str([{"date": p.strftime("%Y-%m-%d"), "method": "pse", "payment_Value": float(v)}])
                  for d, p, v in zip(digital, fecha_pago, valor)]
    facturas = pd.DataFrame({
        "id_service": f["id_hogar"], "id_account": "C" + f["id_hogar"].str[1:],
        "date": f["fecha_emision"].dt.strftime("%Y-%m-%d"),
        "date_expiration": f["fecha_vencimiento"].dt.strftime("%Y-%m-%d"),
        "date_payment": fecha_pago.dt.strftime("%Y-%m-%d"), "state": estado,
        "payment_value": valor.round(), "concepts": lista_conceptos, "platform_payments": plataforma,
    })
    # Dos facturas anuladas y reexpedidas: mismo hogar y mes, sin pago
    anuladas = facturas.sample(n=min(2, len(facturas)), random_state=semilla).assign(
        state="Cancelada", date_payment=np.nan, platform_payments="")
    facturas = pd.concat([facturas, anuladas], ignore_index=True)

    id_bill = pd.Series([f"F{i:04d}" for i in range(1, len(facturas) + 1)])
    vence = pd.to_datetime(facturas["date_expiration"])
    abierta = facturas["date_payment"].isna() & (vence < corte) & (facturas["state"] != "Cancelada")
    hogares = sorted(t["hogares"]["id_hogar"])
    return {
        "consumos": consumos,
        "facturas": facturas,
        "dias_mora": pd.DataFrame({"id_bill": id_bill[abierta], "due_date": facturas.loc[abierta, "date_expiration"],
                                   "days": (corte - vence[abierta]).dt.days}),
        "fecha_pago": pd.DataFrame({"id_bill": id_bill, "id_service": facturas["id_service"]}),
        "cuentas": pd.DataFrame({"id_account": ["C" + h[1:] for h in hogares], "account_category": "Natural",
                                 "id_service": hogares}),
        "portafolio": pd.DataFrame([(c, n, "Descripción de prueba") for c, n in PORTAFOLIO],
                                   columns=["codigo", "producto", "que_es"]),
    }


def generar(salida: Path | str | None = None, formato: str = "canonico", **kwargs) -> dict[str, Path]:
    """Escribe las tablas sintéticas como CSV en `salida` (formato canónico o el de EPM)."""
    salida = Path(salida or ("data/sintetico/epm" if formato == "epm" else "data/sintetico"))
    salida.mkdir(parents=True, exist_ok=True)
    tablas = generar_tablas(**kwargs)
    if formato == "epm":
        tablas = a_formato_epm(tablas)
    rutas = {}
    for nombre, df in tablas.items():
        rutas[nombre] = salida / f"{nombre}.csv"
        df.to_csv(rutas[nombre], index=False)
    return rutas


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--hogares", type=int, default=22)
    p.add_argument("--meses", type=int, default=18)
    p.add_argument("--semilla", type=int, default=42)
    p.add_argument("--salida", default=None, help="por defecto data/sintetico (o data/sintetico/epm)")
    p.add_argument("--formato", choices=["canonico", "epm"], default="canonico",
                   help="epm: los 5 archivos del diccionario de datos de EPM, para probar el adaptador")
    p.add_argument("--limpio", action="store_true", help="sin suciedad a propósito")
    a = p.parse_args()
    t0 = time.perf_counter()
    rutas = generar(a.salida, a.formato, n_hogares=a.hogares, meses=a.meses, semilla=a.semilla, sucio=not a.limpio)
    print(f"Datos sintéticos en {next(iter(rutas.values())).parent}/ ({time.perf_counter() - t0:.1f} s)")
    for nombre, ruta in rutas.items():
        print(f"  {nombre}.csv  {ruta.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
