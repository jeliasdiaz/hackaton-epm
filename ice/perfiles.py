"""Perfiles de consumo (modelo no supervisado): se agrupan SEMANAS de cada hogar, no hogares.

- Con 22 hogares, agrupar hogares da grupos inestables (cambian si entra o sale uno).
- Agrupar días sueltos tampoco sirve: un día mezcla la rutina con eventos (la ducha de ese día,
  la lavada) y los grupos terminan separando eventos.
- Por eso se agrupa la forma promedio del día en cada semana de cada hogar (~1.500 semanas):
  sale la rutina, estable y con nombre. Los eventos los lee `ice.usos`.

Cada hogar queda descrito por su mezcla de tipos de semana; de ahí sale su segmento.
"""
from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score

from ice import config


SOLAR = "Con paneles solares"


def curvas_diarias(ami: pd.DataFrame, excluir: list[str] | None = None) -> pd.DataFrame:
    """Forma de cada día: (hogar, fecha) × 24 horas; cada fila suma 1.

    `excluir`: hogares que no entran a la agrupación (p. ej., con paneles: su consumo neto
    al mediodía no muestra cómo consumen, sino cuánto generan).
    """
    if excluir:
        ami = ami[~ami["id_hogar"].isin(excluir)]
    d = ami.assign(fecha=ami["ts"].dt.normalize(), hora=ami["ts"].dt.hour)
    c = d.pivot_table(index=["id_hogar", "fecha"], columns="hora", values="kwh", aggfunc="sum")
    c = c.reindex(columns=range(24))
    c = c[c.notna().sum(axis=1) >= config.MIN_HORAS_DIA]
    c = c.interpolate(axis=1, limit_direction="both")   # huecos cortos dentro del día
    c = c[c.sum(axis=1) > 0]
    return c.div(c.sum(axis=1), axis=0)


def curvas_semanales(dias: pd.DataFrame, min_dias: int = 4) -> pd.DataFrame:
    """Forma promedio del día en cada semana de cada hogar: (hogar, semana) × 24; cada fila suma 1."""
    semana = dias.index.get_level_values("fecha").to_period("W")
    g = dias.groupby([dias.index.get_level_values("id_hogar"), semana])
    s = g.mean()[g.size() >= min_dias]
    s.index.names = ["id_hogar", "semana"]
    return s.div(s.sum(axis=1), axis=0)


def _estabilidad(X: np.ndarray, etiquetas: np.ndarray, k: int, semilla: int, repeticiones: int = 5) -> float:
    """¿Salen los mismos grupos con otra muestra? ARI promedio entre submuestras del 80 % (1 = idénticos)."""
    rng = np.random.default_rng(semilla)
    aris = []
    for i in range(repeticiones):
        idx = rng.choice(len(X), size=int(0.8 * len(X)), replace=False)
        km = KMeans(n_clusters=k, n_init=5, random_state=semilla + i + 1).fit(X[idx])
        aris.append(adjusted_rand_score(etiquetas, km.predict(X)))
    return float(np.mean(aris))


def agrupar(curvas: pd.DataFrame, semilla: int = 42) -> tuple[pd.Series, pd.DataFrame, dict]:
    """KMeans sobre las formas; k (entre 3 y 6) se elige por silueta. Devuelve etiquetas, centroides y métricas."""
    X = curvas.to_numpy()
    rng = np.random.default_rng(semilla)
    muestra = rng.choice(len(X), size=min(4000, len(X)), replace=False)
    resultados = []
    for k in config.K_TIPOS_DIA:
        if k >= len(X):
            break
        km = KMeans(n_clusters=k, n_init=10, random_state=semilla).fit(X)
        resultados.append((k, float(silhouette_score(X[muestra], km.labels_[muestra])), km))
    k, silueta, km = max(resultados, key=lambda r: r[1])
    metricas = {
        "k": k,
        "silueta": round(silueta, 3),
        "estabilidad_ari": round(_estabilidad(X, km.labels_, k, semilla), 3),
        "silueta_por_k": {kk: round(s, 3) for kk, s, _ in resultados},
        "muestras": int(len(X)),
    }
    etiquetas = pd.Series(km.labels_, index=curvas.index, name="tipo")
    centroides = pd.DataFrame(km.cluster_centers_, columns=range(24))
    return etiquetas, centroides, metricas


FRANJAS = {"madrugada": range(0, 5), "mañana": range(5, 9), "mediodía": range(9, 15),
           "tarde": range(15, 18), "noche": range(18, 22), "noche tarde": range(22, 24)}


def nombrar_tipos(centroides: pd.DataFrame) -> dict[int, str]:
    """Nombre legible para cada tipo según dónde concentra el consumo frente a un día plano.

    Si varios tipos quedan con el mismo nombre (en los datos reales todos tienen pico de noche),
    cada uno se distingue por la franja en que consume más que el promedio de su grupo."""
    base = {}
    for i, c in centroides.iterrows():
        exceso = {
            "Noche marcada": c[list(config.HORAS_PUNTA)].sum() / (len(config.HORAS_PUNTA) / 24),
            "Mediodía en casa": c[list(range(10, 15))].sum() / (5 / 24),
            "Madrugador": c[list(config.HORAS_MANANA)].sum() / (len(config.HORAS_MANANA) / 24),
        }
        nombre, valor = max(exceso.items(), key=lambda kv: kv[1])
        base[i] = nombre if valor > 1.25 else "Plano"
    nombres = dict(base)
    for nombre in set(base.values()):
        grupo = [i for i in base if base[i] == nombre]
        if len(grupo) < 2:
            continue
        promedio = centroides.loc[grupo].mean()
        for i in grupo:
            dif = {f: float((centroides.loc[i, list(h)] - promedio[list(h)]).sum()) for f, h in FRANJAS.items()}
            nombres[i] = f"{nombre} · más {max(dif, key=dif.get)}"
    repetidos = Counter(nombres.values())
    vistos: Counter = Counter()
    for i in sorted(nombres):   # si aún se repiten, se numeran
        if repetidos[nombres[i]] > 1:
            vistos[nombres[i]] += 1
            nombres[i] = f"{nombres[i]} ({vistos[nombres[i]]})"
    return nombres


def segmentos(etiquetas: pd.Series, nombres: dict[int, str], variables: pd.DataFrame,
              solares: list[str] | None = None) -> pd.DataFrame:
    """Segmento de cada hogar: su tipo de semana dominante, más una marca si su carga base es alta.
    Los hogares con paneles van a su propio segmento."""
    mezcla = etiquetas.groupby(level="id_hogar").value_counts(normalize=True).unstack(fill_value=0.0)
    mezcla.columns = [nombres[c] for c in mezcla.columns]
    dominante = mezcla.idxmax(axis=1)
    if solares:
        dominante = pd.concat([dominante, pd.Series(SOLAR, index=pd.Index(solares, name="id_hogar"))])
    base_alta = variables["base_w"].reindex(dominante.index) > config.UMBRAL_BASE_ALTA_W
    seg = pd.DataFrame({
        "tipo_dominante": dominante,
        "pct_dias_dominante": mezcla.max(axis=1).round(3).reindex(dominante.index),
        "segmento": dominante.where(~base_alta, dominante + " · base alta"),
    })
    return seg.join(mezcla.round(3).add_prefix("pct_"))
