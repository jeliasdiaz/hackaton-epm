"""Salud de pago (modelo supervisado): probabilidad de que la próxima factura caiga en mora.

- Unidad: la factura (hogar-mes), no el hogar: ~400 filas en vez de 22.
- Sin fuga de información: cada factura solo usa lo que se sabía al emitirla.
- Validación doble: con meses posteriores (¿predice el futuro?) y con hogares que el modelo no
  vio (¿sirve para hogares nuevos? → escalabilidad).
- Se compara con una regla simple, "repite lo último que se sabía del hogar": si no le gana, no sirve.
- Regresión logística: sus coeficientes se pueden explicar en el pitch.
- Censura: una factura abierta al corte que aún no pasa el umbral no tiene desenlace (puede pasarlo).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from ice import config

VARIABLES = ["mora_ultima_conocida", "tasa_mora_hist", "n_previas", "dias_mora_prom_hist",
             "valor_rel", "kwh_rel", "pct_subsidio", "es_prima", "usa_app"]
HISTORIA = ["mora_ultima_conocida", "tasa_mora_hist", "dias_mora_prom_hist", "app_previa"]
NOMBRES = {
    "mora_ultima_conocida": "Última factura conocida en mora", "tasa_mora_hist": "% de facturas en mora antes",
    "n_previas": "Facturas anteriores", "dias_mora_prom_hist": "Días de mora promedio antes",
    "valor_rel": "Valor frente a sus 3 anteriores", "kwh_rel": "kWh frente a sus 3 anteriores",
    "pct_subsidio": "% de subsidio", "es_prima": "Vence en mes de prima", "usa_app": "Paga por la plataforma digital",
}
# Cómo se calcula cada variable. Todas usan solo lo que se sabía el día en que se emitió la factura.
DESCRIPCION = {
    "mora_ultima_conocida": "1 si la última factura anterior con desenlace conocido cayó en mora; 0 si no.",
    "tasa_mora_hist": "Fracción de sus facturas anteriores (con desenlace conocido) que cayeron en mora.",
    "n_previas": "Cuántas facturas anteriores tiene el hogar en los datos.",
    "dias_mora_prom_hist": "Días de atraso promedio de sus facturas anteriores, contados solo hasta la emisión.",
    "valor_rel": "Valor de la factura / promedio de sus 3 anteriores (1 = igual). Para la próxima se supone 1; "
                 "un alza de tarifa lo sube.",
    "kwh_rel": "kWh facturados / promedio de sus 3 anteriores. Para la próxima se supone 1.",
    "pct_subsidio": "Subsidio / (kWh facturados × tarifa).",
    "es_prima": "1 si la factura vence en junio o diciembre (meses de prima); 0 si no.",
    "usa_app": "1 si ya había pagado alguna factura anterior por la plataforma digital; 0 si no.",
}


def _media_movil_previa(f: pd.DataFrame, columna: str, ventana: int = 3) -> pd.Series:
    previo = f.groupby("id_hogar")[columna].shift(1)
    return previo.groupby(f["id_hogar"]).transform(lambda s: s.rolling(ventana, min_periods=1).mean())


def _historia_conocida(f: pd.DataFrame, umbral: float) -> pd.DataFrame:
    """Para cada factura, lo que se sabía de las anteriores el día en que se emitió.

    Los días de mora de una factura anterior cuentan solo hasta esa emisión: si se pagó después, o
    sigue sin pagar al corte, contar los días completos sería usar el futuro (fuga de información).
    Si una anterior seguía abierta y aún no pasaba el umbral, no se sabía si lo pasaría: no cuenta
    para la última mora conocida ni para la tasa. El pago por la plataforma cuenta solo si ya había ocurrido."""
    emision = (f["fecha_emision"] if "fecha_emision" in f.columns
               else f["fecha_vencimiento"] - pd.Timedelta(days=15)).to_numpy("datetime64[ns]")
    vence = f["fecha_vencimiento"].to_numpy("datetime64[ns]")
    dias = f["dias_mora"].to_numpy(float)
    con_app = {"pago_digital", "fecha_pago"} <= set(f.columns)
    digital = f["pago_digital"].eq(True).to_numpy() if con_app else None
    pagado = f["fecha_pago"].to_numpy("datetime64[ns]") if con_app else None
    salida = np.zeros((len(f), len(HISTORIA)))
    for idx in f.groupby("id_hogar", sort=False).indices.values():
        for k in range(1, len(idx)):
            i, previas = idx[k], idx[:k]
            transcurrido = (emision[i] - vence[previas]) / np.timedelta64(1, "D")
            d = np.where(np.isnan(dias[previas]), np.inf, dias[previas])
            conocido = np.minimum(d, np.clip(transcurrido, 0, None))   # días de atraso sabidos al emitir
            sabido = (d <= transcurrido) | (transcurrido > umbral)       # ¿ya se sabía si pasaba el umbral?
            tarde = (conocido > umbral)[sabido]
            app = float((digital[previas] & (pagado[previas] < emision[i])).any()) if con_app else 0.0
            salida[i] = [tarde[-1] if len(tarde) else 0.0, tarde.mean() if len(tarde) else 0.0,
                         conocido.mean(), app]
    return pd.DataFrame(salida, index=f.index, columns=HISTORIA)


def tabla_facturas(facturas: pd.DataFrame, pagos: pd.DataFrame, hogares: pd.DataFrame | None = None,
                   umbral: float | None = None) -> pd.DataFrame:
    """Una fila por factura con la variable objetivo (mora = días de mora > umbral) y las variables
    que se conocían al emitirla."""
    umbral = config.MORA_DIAS_UMBRAL if umbral is None else umbral
    columnas = ["id_hogar", "periodo", "dias_mora", *(["fecha_pago"] if "fecha_pago" in pagos.columns else [])]
    f = facturas.merge(pagos[columnas], on=["id_hogar", "periodo"], how="left")
    f = f.sort_values(["id_hogar", "periodo"]).reset_index(drop=True)
    abierta = f["fecha_pago"].isna() if "fecha_pago" in f.columns else pd.Series(False, index=f.index)
    sin_desenlace = f["dias_mora"].isna() | (abierta & (f["dias_mora"] <= umbral))
    f["mora"] = np.where(sin_desenlace, np.nan, (f["dias_mora"] > umbral).astype(float))
    historia = _historia_conocida(f, umbral)
    f[HISTORIA[:3]] = historia[HISTORIA[:3]]
    f["n_previas"] = f.groupby("id_hogar").cumcount()
    f["valor_rel"] = f["valor_cop"] / _media_movil_previa(f, "valor_cop")
    f["kwh_rel"] = f["kwh_facturado"] / _media_movil_previa(f, "kwh_facturado")
    if {"subsidio_cop", "tarifa_cop_kwh"} <= set(f.columns):
        bruto = f["kwh_facturado"] * f["tarifa_cop_kwh"]
        f["pct_subsidio"] = f["subsidio_cop"] / bruto.replace(0, np.nan)
    else:
        f["pct_subsidio"] = 0.0
    f["es_prima"] = f["fecha_vencimiento"].dt.month.isin([6, 12]).astype(float)
    if "pago_digital" in f.columns:
        # ¿Ya había pagado alguna factura anterior por la plataforma? La actual no cuenta:
        # pagarla por la app implica haberla pagado (fuga).
        f["usa_app"] = historia["app_previa"]
    elif hogares is not None and "usa_app" in hogares.columns:
        f["usa_app"] = f["id_hogar"].map(hogares.set_index("id_hogar")["usa_app"]).astype(float)
    else:
        f["usa_app"] = 0.0
    f[VARIABLES] = f[VARIABLES].replace([np.inf, -np.inf], np.nan)
    return f.fillna({"mora_ultima_conocida": 0, "tasa_mora_hist": 0, "dias_mora_prom_hist": 0,
                     "valor_rel": 1, "kwh_rel": 1, "pct_subsidio": 0, "usa_app": 0})


def _modelo() -> Pipeline:
    return make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=2000))


def _metricas(y: np.ndarray, puntaje: np.ndarray) -> dict:
    if len(np.unique(y)) < 2:
        return {"auc": None, "auc_pr": None}
    return {"auc": round(float(roc_auc_score(y, puntaje)), 3),
            "auc_pr": round(float(average_precision_score(y, puntaje)), 3)}


def _intervalo_auc_pr(y: np.ndarray, p: np.ndarray, semilla: int, n: int = 300) -> list | None:
    rng = np.random.default_rng(semilla)
    valores = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if len(np.unique(y[i])) == 2:
            valores.append(average_precision_score(y[i], p[i]))
    return [round(float(np.percentile(valores, q)), 3) for q in (2.5, 97.5)] if valores else None


def _calibracion(y: np.ndarray, p: np.ndarray, grupos: int = 4) -> list[dict]:
    """¿Es creíble la probabilidad? Las facturas se ordenan por la probabilidad que les dio el modelo y se
    parten en grupos con la misma cantidad de facturas (el 25 % más bajo, el siguiente 25 %…). En cada grupo:
    el promedio de lo que dijo el modelo contra la parte que de verdad cayó en mora. Si la probabilidad es
    creíble, los dos números se parecen. Con grupos del mismo tamaño, ningún punto descansa en una sola factura."""
    p, y = np.asarray(p, float), np.asarray(y, float)
    if len(p) == 0:
        return []
    orden = np.argsort(p, kind="stable")
    filas = []
    for idx in np.array_split(orden, min(grupos, len(p))):
        filas.append({"desde": round(float(p[idx].min()), 3), "hasta": round(float(p[idx].max()), 3),
                      "facturas": int(len(idx)), "predicho": round(float(p[idx].mean()), 3),
                      "observado": round(float(y[idx].mean()), 3)})
    return filas


CORTES = (0.1, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)


def _wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    """Intervalo de 95 % para una proporción k/n (Wilson: no se sale de [0, 1] con pocos casos)."""
    if n == 0:
        return None
    p = k / n
    den = 1 + z ** 2 / n
    centro = (p + z ** 2 / (2 * n)) / den
    margen = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / den
    return [round(float(max(0.0, centro - margen)), 3), round(float(min(1.0, centro + margen)), 3)]


def _umbral_alto(y: np.ndarray, p: np.ndarray, umbrales=None) -> list[dict]:
    """Si se llama "alta" a P(mora) ≥ umbral: qué parte de las facturas se marca, cuántas de las marcadas
    cayeron en mora (precisión) y cuántas de las que cayeron en mora se marcaron (exhaustividad, con su
    intervalo de 95 % en ic95_exh_bajo e ic95_exh_alto). "veces_azar" = exhaustividad / parte marcada: marcando al azar el mismo número de
    facturas se atraparía la misma parte de la mora que se marca, así que 2 es el doble que el azar."""
    y, p = np.asarray(y, int), np.asarray(p, float)
    filas = []
    for t in sorted(set(umbrales or CORTES) | {config.UMBRAL_RIESGO_PRODUCTO}):
        marcadas = p >= t
        en_mora = int((y == 1).sum())
        atrapadas = int((marcadas & (y == 1)).sum())
        exh = atrapadas / en_mora if en_mora else None
        filas.append({"umbral": t, "pct_marcadas": round(float(marcadas.mean()), 3),
                      "precision": round(float(y[marcadas].mean()), 3) if marcadas.any() else None,
                      "exhaustividad": round(exh, 3) if exh is not None else None,
                      # el intervalo va en dos columnas (no en una lista) para que la tabla siga siendo numérica
                      "ic95_exh_bajo": (_wilson(atrapadas, en_mora) or [None, None])[0],
                      "ic95_exh_alto": (_wilson(atrapadas, en_mora) or [None, None])[1],
                      "veces_azar": round(exh / float(marcadas.mean()), 2) if exh is not None and marcadas.any() else None,
                      "facturas_en_mora": en_mora})
    return filas


def _contra_regla(y: np.ndarray, p: np.ndarray, regla: np.ndarray) -> dict | None:
    """Comparación justa con la regla simple: la regla marca k facturas (las del hogar cuya última factura
    conocida cayó en mora). Si el modelo marca también k (las k de más riesgo), ¿cuánta mora atrapa cada uno?"""
    y, p, regla = np.asarray(y, int), np.asarray(p, float), np.asarray(regla, float) >= 0.5
    k, en_mora = int(regla.sum()), int((y == 1).sum())
    if k == 0 or en_mora == 0:
        return None
    top = np.argsort(-p, kind="stable")[:k]
    return {"facturas_marcadas": k, "pct_marcadas": round(k / len(y), 3),
            "regla_exhaustividad": round(float((regla & (y == 1)).sum()) / en_mora, 3),
            "modelo_exhaustividad": round(float(y[top].sum()) / en_mora, 3),
            "regla_precision": round(float(y[regla].mean()), 3), "modelo_precision": round(float(y[top].mean()), 3)}


def argumento(met: dict, umbral: float | None = None) -> dict:
    """El argumento de la definición de mora y el corte de riesgo alto, en las dos validaciones: qué parte de
    las facturas se marca, qué parte de la mora se atrapa (con su intervalo), cuántas veces el azar, y qué
    hace la regla simple marcando el mismo número de facturas."""
    umbral = config.UMBRAL_RIESGO_PRODUCTO if umbral is None else umbral
    salida = {"mora_mas_de_dias": config.MORA_DIAS_UMBRAL, "corte_riesgo_alto": umbral}
    for prueba in ("meses_posteriores", "hogares_nuevos"):
        v = met.get(prueba)
        if not v or not v.get("umbral_alto"):
            continue
        fila = next((f for f in v["umbral_alto"] if abs(f["umbral"] - umbral) < 1e-9), None)
        salida[prueba] = {"corte": fila, "contra_regla": v.get("contra_regla")}
    return salida


def dias_emision_a_vencimiento(f: pd.DataFrame) -> float | None:
    """Mediana de días entre la emisión y el vencimiento: la anticipación con la que se marca una factura
    (se marca el día de la emisión; cae en mora cuando pasan más de MORA_DIAS_UMBRAL días del vencimiento)."""
    if not {"fecha_emision", "fecha_vencimiento"} <= set(f.columns):
        return None
    d = (pd.to_datetime(f["fecha_vencimiento"]) - pd.to_datetime(f["fecha_emision"])).dt.days.dropna()
    return float(d.median()) if len(d) else None


def validar(f: pd.DataFrame, semilla: int = 42) -> dict:
    """Métricas del modelo y de la regla simple, con meses posteriores y con hogares nuevos."""
    d = f.dropna(subset=["mora"]).reset_index(drop=True)
    X, y = d[VARIABLES].to_numpy(float), d["mora"].to_numpy(int)
    regla = d["mora_ultima_conocida"].to_numpy(float)
    res: dict = {"facturas": int(len(d)), "hogares": int(d["id_hogar"].nunique()),
                 "prevalencia_mora": round(float(y.mean()), 3) if len(y) else None}

    periodos = sorted(d["periodo"].unique())
    if len(periodos) > config.MESES_ENTRENAMIENTO:
        corte = periodos[config.MESES_ENTRENAMIENTO]
        ent = (d["periodo"] < corte).to_numpy()
        if len(np.unique(y[ent])) == 2 and (~ent).any():
            p = _modelo().fit(X[ent], y[ent]).predict_proba(X[~ent])[:, 1]
            res["meses_posteriores"] = {
                "prueba_desde": corte, "facturas_prueba": int((~ent).sum()),
                "modelo": {**_metricas(y[~ent], p), "brier": round(float(brier_score_loss(y[~ent], p)), 3),
                           "ic95_auc_pr": _intervalo_auc_pr(y[~ent], p, semilla)},
                "regla_simple": _metricas(y[~ent], regla[~ent]),
                "calibracion": _calibracion(y[~ent], p), "umbral_alto": _umbral_alto(y[~ent], p),
                "contra_regla": _contra_regla(y[~ent], p, regla[~ent]),
            }

    n_grupos = min(5, d["id_hogar"].nunique())
    if n_grupos >= 2 and len(np.unique(y)) == 2:
        fuera = np.full(len(y), np.nan)
        for ent, prueba in GroupKFold(n_splits=n_grupos).split(X, y, d["id_hogar"]):
            if len(np.unique(y[ent])) == 2:
                fuera[prueba] = _modelo().fit(X[ent], y[ent]).predict_proba(X[prueba])[:, 1]
        ok = ~np.isnan(fuera)
        res["hogares_nuevos"] = {"modelo": _metricas(y[ok], fuera[ok]), "regla_simple": _metricas(y[ok], regla[ok]),
                                 "calibracion": _calibracion(y[ok], fuera[ok]),
                                 "umbral_alto": _umbral_alto(y[ok], fuera[ok]),
                                 "contra_regla": _contra_regla(y[ok], fuera[ok], regla[ok])}
    return res


def comparar_umbrales(facturas: pd.DataFrame, pagos: pd.DataFrame, hogares: pd.DataFrame | None = None,
                      semilla: int = 42, umbrales=None) -> list[dict]:
    """Con cada definición de mora (días de atraso > umbral): qué parte de las facturas cae y si el
    modelo le gana a la regla simple (repite lo último que se sabía). Sirve para elegir la definición."""
    filas = []
    for u in umbrales or config.UMBRALES_MORA_A_COMPARAR:
        f = tabla_facturas(facturas, pagos, hogares, umbral=u)
        v = validar(f, semilla)
        fila = {"umbral_dias": u, "prevalencia": v["prevalencia_mora"]}
        for prueba in ("meses_posteriores", "hogares_nuevos"):
            if prueba in v:
                fila[prueba] = {"modelo_auc": v[prueba]["modelo"]["auc"],
                                "regla_auc": v[prueba]["regla_simple"]["auc"]}
        # Para elegir el corte de riesgo alto con esta definición: qué tanto acierta cada corte (facturas que
        # el modelo no vio) y cuántos hogares quedarían hoy desde ese corte (los que irían a prepago)
        prueba = next((v[n] for n in ("meses_posteriores", "hogares_nuevos") if v.get(n, {}).get("umbral_alto")), None)
        if prueba:
            fila["umbral_alto"] = prueba["umbral_alto"]
            fila["calibracion"] = prueba["calibracion"]
        modelo = entrenar(f)
        if modelo is not None:
            p = predecir(modelo, siguiente(f))
            fila["hogares_total"] = int(len(p))
            fila["hogares_desde"] = {str(c): int((p >= c).sum()) for c in (0.1, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6)}
        filas.append(fila)
    return filas


def entrenar(f: pd.DataFrame) -> Pipeline | None:
    d = f.dropna(subset=["mora"])
    if d["mora"].nunique() < 2:
        return None
    return _modelo().fit(d[VARIABLES].to_numpy(float), d["mora"].to_numpy(int))


def coeficientes(modelo: Pipeline | None) -> dict:
    """Coeficientes estandarizados: cuánto sube el riesgo (en log-odds) por una desviación estándar."""
    if modelo is None:
        return {}
    return {v: round(float(c), 3) for v, c in zip(VARIABLES, modelo[-1].coef_[0])}


def describir_modelo(modelo: Pipeline | None) -> dict:
    """La fórmula completa: P = 1 / (1 + e^−z), con z = β0 + Σ βj · (xj − media_j) / desv_j."""
    if modelo is None:
        return {}
    esc, reg = modelo[0], modelo[-1]
    return {"intercepto": float(reg.intercept_[0]), "C": float(reg.C),
            "variables": {v: {"coef": float(c), "media": float(m), "desv": float(s)}
                          for v, c, m, s in zip(VARIABLES, reg.coef_[0], esc.mean_, esc.scale_)}}


def explicar(modelo: Pipeline | None, sig: pd.DataFrame) -> pd.DataFrame:
    """Desglose de la P(mora) de cada hogar: el valor de cada variable y su aporte a z."""
    if modelo is None:
        return pd.DataFrame(index=sig.index)
    esc, reg = modelo[0], modelo[-1]
    X = sig[VARIABLES].astype(float)
    aportes = (X - esc.mean_) / esc.scale_ * reg.coef_[0]
    t = X.join(aportes.add_prefix("aporte_"))
    t["intercepto"] = float(reg.intercept_[0])
    t["z"] = t["intercepto"] + aportes.sum(axis=1)
    t["prob_mora"] = 1 / (1 + np.exp(-t["z"]))
    return t


def siguiente(f: pd.DataFrame) -> pd.DataFrame:
    """Variables de la PRÓXIMA factura de cada hogar, con lo que ya se sabe hoy.

    Si la última factura aún no tiene desenlace (vence después del corte), la próxima es esa
    misma: sus variables ya se conocen. Si no, se arma la siguiente a partir de la última."""
    g = f.groupby("id_hogar")
    ultima = g.tail(1).set_index("id_hogar")
    s = pd.DataFrame(index=ultima.index)
    s["mora_ultima_conocida"] = ultima["mora"].fillna(0)
    s["n_previas"] = g.size()
    s["tasa_mora_hist"] = g["mora"].mean().fillna(0)
    s["dias_mora_prom_hist"] = g["dias_mora"].mean().fillna(0)
    s["valor_rel"] = 1.0
    s["kwh_rel"] = 1.0
    s["pct_subsidio"] = ultima["pct_subsidio"]
    s["es_prima"] = (ultima["fecha_vencimiento"].dt.month % 12 + 1).isin([6, 12]).astype(float)
    s["usa_app"] = ultima["usa_app"]
    s["valor_ref_cop"] = g.tail(3).groupby("id_hogar")["valor_cop"].mean()
    pendiente = ultima["mora"].isna()
    s.loc[pendiente, VARIABLES] = ultima.loc[pendiente, VARIABLES]
    return s


def predecir(modelo: Pipeline | None, sig: pd.DataFrame, alza: float = 0.0) -> pd.Series:
    """P(mora) de la próxima factura; `alza` sube la factura (escenario de tarifa)."""
    if modelo is None:
        return sig["tasa_mora_hist"].rename("prob_mora")
    X = sig[VARIABLES].assign(valor_rel=sig["valor_rel"] * (1 + alza))
    return pd.Series(modelo.predict_proba(X.to_numpy(float))[:, 1], index=sig.index, name="prob_mora")
