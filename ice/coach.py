"""Capa digital: coach hídrico (para todos) y billetera energética (para quien pide control).

Son propuestas fuera del catálogo. Usan la mecánica del prepago con crédito (meta, alerta y premio) sin
cambiar la forma de pago, así que el portafolio queda como una escalera de una sola mecánica:
- Coach hídrico (AHORRO_INTELIGENTE): le llega a todos sin pedirlo, como los reportes de Opower. Semáforo de
  embalses, comparación con hogares eficientes parecidos y alerta a mitad de mes. En los experimentos de Opower
  (~600 mil hogares, Allcott 2011) el consumo bajó 2 % en promedio: es el efecto que suponemos.
- Billetera energética (CONTROL_CONSUMO): el hogar fija un presupuesto en pesos y recibe alertas al 50, 80 y
  100 %. Se le ofrece al de riesgo de mora bajo y estrato medio. No suponemos ahorro: su valor es que un alza
  de tarifa no llegue por sorpresa.
- Prepago con crédito (ice/prepago.py): para el riesgo alto.

La meta del mes es la misma en las tres: su consumo de siempre, la mediana de sus meses anteriores sin mirar el
mes (prepago.metas). Es la recarga del prepago, el presupuesto de la billetera y la línea del semáforo. El premio
pide cerrar AHORRO_OBJETIVO por debajo de ella. Con medición horaria, la alerta llega a mitad de mes; sin ella,
el coach va con la factura (los reportes de Opower eran mensuales).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ice import config, prepago


def semaforo_embalse(nivel: float) -> str:
    """Color del mes según el volumen útil de los embalses (0 a 1). Cortes nuestros (config.SEMAFORO_EMBALSE)."""
    s = config.SEMAFORO_EMBALSE
    return "verde" if nivel >= s["verde"] else "amarillo" if nivel >= s["amarillo"] else "rojo"


def _color(proyeccion: float, meta: float) -> str:
    if proyeccion <= meta:
        return "verde"
    return "amarillo" if proyeccion <= meta * (1 + config.COACH_TOLERANCIA) else "rojo"


def seguimiento(diario: pd.DataFrame, dia_alerta: int = config.COACH_DIA_ALERTA) -> pd.DataFrame:
    """Una fila por hogar y mes con meta: cuánto llevaba el día de la alerta, la proyección del mes y su color,
    el día en que cruzó 50, 80 y 100 % de su meta (las alertas de la billetera), si cerró dentro de la meta y si
    ganó el premio (cerrar AHORRO_OBJETIVO por debajo)."""
    d = diario.assign(fecha=pd.to_datetime(diario["fecha"]))
    d = d.assign(mes=d["fecha"].dt.to_period("M"), dia=d["fecha"].dt.day).sort_values(["id_hogar", "fecha"])
    meta = prepago.metas(diario)
    columnas = ["id_hogar", "mes", "dias", "meta_kwh", "kwh_al_dia_alerta", "pct_meta_al_dia_alerta",
                "proyeccion_kwh", "color", "kwh_mes", "cierra_en_meta", "gana_premio",
                *[f"dia_{round(a * 100)}" for a in config.BILLETERA_ALERTAS]]
    filas = []
    for (h, mes), g in d.groupby(["id_hogar", "mes"], sort=True):
        md = meta.get((h, mes), np.nan)
        n = len(g)
        if pd.isna(md) or n < config.MIN_DIAS_MES:
            continue
        kwh, dias = g["kwh"].to_numpy(float), g["dia"].to_numpy()
        hasta = dias <= dia_alerta
        if not hasta.any():
            continue
        meta_mes = md * n
        proyeccion = kwh[hasta].mean() * n
        cum = np.cumsum(kwh)
        fila = {"id_hogar": h, "mes": str(mes), "dias": n, "meta_kwh": meta_mes,
                "kwh_al_dia_alerta": float(kwh[hasta].sum()),
                "pct_meta_al_dia_alerta": float(kwh[hasta].sum() / meta_mes) if meta_mes > 0 else np.nan,
                "proyeccion_kwh": float(proyeccion), "color": _color(proyeccion, meta_mes),
                "kwh_mes": float(cum[-1]), "cierra_en_meta": bool(cum[-1] <= meta_mes),
                "gana_premio": bool(cum[-1] <= meta_mes * (1 - config.AHORRO_OBJETIVO))}
        for a in config.BILLETERA_ALERTAS:
            cruza = np.flatnonzero(cum >= a * meta_mes)
            fila[f"dia_{round(a * 100)}"] = int(dias[cruza[0]]) if len(cruza) else None
        filas.append(fila)
    return pd.DataFrame(filas, columns=columnas)


def acierto_alerta(seg: pd.DataFrame) -> dict:
    """¿La alerta de mitad de mes anticipa cómo cierra el mes? Acierta si dice "se va a pasar" (proyección
    sobre la meta) y el mes sí se pasó, o si no lo dice y no se pasó. El acierto se lee junto a cuántos meses
    se pasan: si casi todos se pasaran, decir siempre "se va a pasar" acertaría igual (por eso va la base)."""
    if seg.empty:
        return {"meses": 0}
    dice = seg["proyeccion_kwh"] > seg["meta_kwh"]
    paso = ~seg["cierra_en_meta"].astype(bool)
    base = max(float(paso.mean()), 1 - float(paso.mean()))   # acierto de decir siempre lo mismo
    return {"meses": int(len(seg)), "acierto": round(float((dice == paso).mean()), 3),
            "acierto_sin_alerta": round(base, 3),
            "pct_meses_que_se_pasan": round(float(paso.mean()), 3),
            "pct_meses_con_premio": round(float(seg["gana_premio"].astype(bool).mean()), 3),
            "avisa_a_tiempo": round(float(dice[paso].mean()), 3) if paso.any() else None,
            "falsas_alarmas": round(float((~paso[dice]).mean()), 3) if dice.any() else None,
            "colores": {c: round(float((seg["color"] == c).mean()), 3) for c in ("verde", "amarillo", "rojo")},
            **_acierto_rojo(seg)}


def _acierto_rojo(seg: pd.DataFrame) -> dict:
    """La prueba más exigente: ¿el rojo de mitad de mes anticipa que el mes pasará del 110 % de la meta, donde el
    programa de la CREG empieza a cobrar? Con su base: acertar diciendo siempre lo mismo."""
    limite = seg["meta_kwh"] * (1 + config.COACH_TOLERANCIA)
    dice, paso = seg["color"] == "rojo", seg["kwh_mes"] > limite
    base = max(float(paso.mean()), 1 - float(paso.mean()))
    return {"rojo_acierto": round(float((dice == paso).mean()), 3), "rojo_acierto_sin_alerta": round(base, 3),
            "pct_meses_sobre_110": round(float(paso.mean()), 3),
            "rojo_avisa_a_tiempo": round(float(dice[paso].mean()), 3) if paso.any() else None}


def vecinos(v: pd.DataFrame, estrato: pd.Series) -> pd.DataFrame:
    """Comparación con hogares parecidos, como en los reportes de Opower: frente a la mediana de su grupo y
    frente a los eficientes (el 20 % que menos consume). El grupo es su estrato; si el estrato tiene pocos
    hogares en la muestra, toda la muestra. En EPM se haría con estrato, municipio y tamaño del hogar."""
    k = v["kwh_mes"].astype(float)
    e = estrato.reindex(k.index)
    tam = e.map(e.value_counts())
    grupo = e.where(tam >= config.MIN_HOGARES_GRUPO)
    p = config.PERCENTIL_EFICIENTES
    mediana = k.groupby(grupo).transform("median").fillna(k.median())
    eficientes = k.groupby(grupo).transform(lambda s: s.quantile(p)).fillna(k.quantile(p))
    vs = k / eficientes.replace(0, np.nan) - 1
    textos = [f"Está entre los hogares eficientes parecidos: consume {x:.0f} kWh/mes." if r <= 0 or pd.isna(r)
              else f"Consume {x:.0f} kWh/mes: {r:.0%} más que los hogares eficientes parecidos ({ef:.0f} kWh/mes)."
              for x, r, ef in zip(k, vs, eficientes)]
    return pd.DataFrame({"coach_kwh_mes": k.round(1), "coach_mediana_parecidos": mediana.round(1),
                         "coach_eficientes": eficientes.round(1), "coach_vs_eficientes": vs.round(3),
                         "coach_texto": textos}, index=k.index)


def capas(v: pd.DataFrame, estrato: pd.Series, prob: pd.Series, valor_ref: pd.Series,
          seg: pd.DataFrame) -> pd.DataFrame:
    """Una fila por hogar: qué le dice el coach (a todos) y si se le ofrece la billetera, con su argumento."""
    idx = v.index
    out = vecinos(v, estrato)
    if not seg.empty:
        ultimo = seg.sort_values("mes").groupby("id_hogar").tail(1).set_index("id_hogar")
        g = seg.groupby("id_hogar")
        out["coach_ultimo_mes"] = ultimo["mes"].reindex(idx)
        out["coach_ultimo_color"] = ultimo["color"].reindex(idx)
        out["coach_ultimo_pct_meta"] = ultimo["pct_meta_al_dia_alerta"].reindex(idx).round(3)
        se_pasa = (1 - g["cierra_en_meta"].mean()).reindex(idx)
        dia_80 = g["dia_80"].median().reindex(idx)
    else:
        se_pasa = dia_80 = pd.Series(np.nan, index=idx)
    e = estrato.reindex(idx)
    p = prob.reindex(idx).fillna(0)
    elegible = (p < config.UMBRAL_RIESGO_PRODUCTO) & e.isin(config.BILLETERA_ESTRATOS)
    alza = (valor_ref.reindex(idx).fillna(0) * config.ALZA_REFERENCIA).round(-2)
    out["billetera_elegible"] = elegible.to_numpy()
    out["billetera_alza_cop_mes"] = alza
    out["billetera_pct_meses_se_pasa"] = se_pasa.round(3)
    out["billetera_dia_80_mediano"] = dia_80
    def pesos(x: float) -> str:
        return f"${x:,.0f}".replace(",", ".")

    out["billetera_texto"] = [
        (f"Con un alza de {config.ALZA_REFERENCIA:.0%}, su factura subiría unos {pesos(a)} al mes. La billetera le "
         "avisa al 50, 80 y 100 % de su presupuesto"
         + (f"; con su consumo, se habría pasado en el {s:.0%} de los meses." if pd.notna(s) else "."))
        if el else "" for el, a, s in zip(elegible, alza, se_pasa)]
    return out


def totales(seg: pd.DataFrame, capas_: pd.DataFrame) -> dict:
    """Agregados de toda la muestra (se pueden pegar en el chat: no traen valores de ningún hogar)."""
    vs = capas_["coach_vs_eficientes"]
    return {"alerta_mitad_de_mes": acierto_alerta(seg),
            "pct_hogares_sobre_eficientes": round(float((vs > 0).mean()), 3) if len(vs) else None,
            "billetera_elegibles": int(capas_["billetera_elegible"].sum()),
            "efecto_coach": config.EFECTO_COACH, "dia_alerta": config.COACH_DIA_ALERTA}
