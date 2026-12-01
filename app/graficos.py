"""Gráficos del tablero (Plotly). Una sola paleta y las mismas reglas en todos:

- Identidad: colores categóricos en orden fijo (azul, naranja, aqua, amarillo), validados para
  daltonismo. El hogar en foco va en naranja y la muestra en gris (énfasis, no arcoíris).
- Magnitud: una sola tonalidad, de claro a oscuro. Signo (sube/baja): azul ↔ gris ↔ rojo.
- Barras delgadas con punta redondeada, líneas de 2 px, grilla en línea fina y sólida.
- Un solo eje y por gráfico: dos medidas distintas van en dos gráficos, nunca en doble eje.
- El texto va en tinta neutra; el color lo llevan las marcas.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# --- Paleta (validada con el validador de daltonismo: azul/naranja/aqua pasan en todos los pares) --
TINTA = "#191919"
TINTA_2 = "#666666"
GRILLA = "#e7e7e7"
EJE = "#c2c2c2"
FONDO = "#ffffff"
FRANJA = "#f3f3f3"          # banda de la hora pico
SERIE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXTO_SOBRE = ["#ffffff", "#ffffff", "#ffffff", "#0b0b0b", "#ffffff", "#ffffff", "#ffffff", "#ffffff"]
GRIS = "#a9a9a9"            # contexto: la muestra frente al hogar en foco
AZUL, FOCO = SERIE[0], SERIE[1]
SECUENCIAL = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
              "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]
ESCALA_SEC = [[i / (len(SECUENCIAL) - 1), c] for i, c in enumerate(SECUENCIAL)]
DIVERGENTE = [[0.0, "#0f4a96"], [0.17, "#257de0"], [0.34, "#84b9f3"], [0.5, "#efefef"],
              [0.66, "#f6a3a3"], [0.83, "#ec4647"], [1.0, "#a8282a"]]
SUBE, BAJA = "#ec4647", "#257de0"   # polaridad: más (rojo) / menos (azul)
FUENTE = 'system-ui, -apple-system, "Segoe UI", sans-serif'

CORTO = {"s_base": "Permanente", "s_punta": "Hora pico", "s_nivel": "Nivel", "s_tendencia": "Tendencia",
         "s_pago": "Pago", "ice": "ICE"}
USOS = [("permanente", "Permanente"), ("iluminacion_tv", "Iluminación y TV"),
        ("alta_potencia", "Alta potencia"), ("motores", "Motores"), ("otros", "Otros")]


def corto_producto(nombre: str) -> str:
    return str(nombre).split(" (")[0]


def _estilo(fig: go.Figure, alto: int, leyenda: bool = False) -> go.Figure:
    fig.update_layout(
        height=alto, margin=dict(l=8, r=24, t=36 if leyenda else 12, b=8),
        paper_bgcolor=FONDO, plot_bgcolor=FONDO, separators=",.",
        font=dict(family=FUENTE, size=13, color=TINTA),
        showlegend=leyenda,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0, xanchor="left",
                    font=dict(color=TINTA_2), title=None, bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor=FONDO, bordercolor=EJE, font=dict(family=FUENTE, color=TINTA)),
        barcornerradius=4, bargap=0.45,
    )
    ejes = dict(gridcolor=GRILLA, linecolor=EJE, showline=True, zeroline=False, ticks="", automargin=True,
                tickfont=dict(color=TINTA_2), title_font=dict(color=TINTA_2, size=12))
    fig.update_xaxes(**ejes)
    fig.update_yaxes(**ejes)
    return fig


def _alto_barras(n: int, por_barra: int = 34) -> int:
    return por_barra * n + 56


def _es(x: float, formato: str) -> str:
    """Formatea con separadores colombianos: 1.234,5"""
    return f"{x:{formato}}".replace(",", "X").replace(".", ",").replace("X", ".")


# --- Barras simples -------------------------------------------------------------------------
def barras_h(valores: pd.Series, formato: str = ",.0f", sufijo: str = "", titulo_x: str = "",
             color: str = AZUL, rango: tuple | None = None) -> go.Figure:
    """Barras horizontales ordenadas (la mayor arriba), un solo color y el valor en la punta."""
    v = valores.sort_values()
    fig = go.Figure(go.Bar(
        x=v.values, y=v.index.astype(str), orientation="h", marker_color=color,
        text=[_es(x, formato) + sufijo for x in v.values],
        textposition="outside", cliponaxis=False, textfont=dict(color=TINTA),
        hovertemplate="%{y}: %{text}<extra></extra>"))
    if rango is None and len(v) and v.min() >= 0:
        rango = [0, float(v.max()) * 1.3 or 1]   # aire para la etiqueta en la punta
    fig.update_xaxes(title_text=titulo_x, showgrid=True, range=rango)
    fig.update_yaxes(showgrid=False)
    return _estilo(fig, _alto_barras(len(v)))


def barras_signo(valores: pd.Series, titulo_x: str, nombre_sube: str, nombre_baja: str, formato: str = "+.2f",
                 por_barra: int = 34) -> go.Figure:
    """Barras con signo (azul hacia un lado, rojo hacia el otro) y el cero como base."""
    v = valores.dropna().sort_values()
    fig = go.Figure()
    for mascara, color, nombre in ((v >= 0, SUBE, nombre_sube), (v < 0, BAJA, nombre_baja)):
        if mascara.any():
            fig.add_bar(x=v[mascara].values, y=v[mascara].index.astype(str), orientation="h", marker_color=color,
                        name=nombre, hovertemplate=f"%{{y}}: %{{x:{formato}}}<extra>{nombre}</extra>")
    fig.add_vline(x=0, line=dict(color=EJE, width=1))
    fig.update_xaxes(title_text=titulo_x)
    fig.update_yaxes(showgrid=False, categoryorder="array", categoryarray=list(v.index.astype(str)))
    fig = _estilo(fig, _alto_barras(len(v), por_barra) + 20, leyenda=True)
    if por_barra < 30:
        fig.update_layout(bargap=0.3)
    return fig


# --- Resumen: mapa de acción ---------------------------------------------------------------
def mapa_accion(h: pd.DataFrame, corte_ahorro: float, umbral_riesgo: float, foco: str | None) -> go.Figure:
    """Ahorro estimado (x) contra probabilidad de mora (y): cuatro cuadrantes, cuatro jugadas."""
    datos = np.column_stack([h.index.astype(str), h["ice"].round(0), (h["ahorro_kw_punta"] * 1000).round(0),
                             h["ahorro_cop_mes"].fillna(0).round(-2),
                             h["productos"].fillna("").map(lambda s: "<br>".join(corto_producto(p) for p in s.split(" · ") if p) or "—")])
    plantilla = ("<b>%{customdata[0]}</b><br>Ahorro estimado: %{x:,.0f} kWh/mes · %{customdata[2]:,.0f} W en punta"
                 "<br>≈ $%{customdata[3]:,.0f}/mes para el cliente<br>P(mora): %{y:.0%} · ICE %{customdata[1]:.0f}"
                 "<br><i>%{customdata[4]}</i><extra></extra>")
    resto = h.index != foco
    fig = go.Figure()
    fig.add_scatter(x=h.loc[resto, "ahorro_kwh_mes"], y=h.loc[resto, "prob_mora"], mode="markers", name="Hogares",
                    customdata=datos[resto], hovertemplate=plantilla,
                    marker=dict(size=12, color=AZUL, line=dict(color=FONDO, width=2)))
    if foco in h.index:
        f = ~resto
        fig.add_scatter(x=h.loc[f, "ahorro_kwh_mes"], y=h.loc[f, "prob_mora"], mode="markers+text", name=f"Hogar {foco}",
                        text=[foco], textposition="top center", textfont=dict(color=TINTA, size=13),
                        customdata=datos[f], hovertemplate=plantilla,
                        marker=dict(size=16, color=FOCO, line=dict(color=FONDO, width=2)))
    linea = dict(color=TINTA_2, width=1)
    fig.add_vline(x=corte_ahorro, line=linea)
    fig.add_hline(y=umbral_riesgo, line=linea)
    for x, y, xa, ya, texto in ((1, 1, "right", "top", "Ahorro que protege"), (0, 1, "left", "top", "Acompañar el pago"),
                                (1, 0, "right", "bottom", "Ofrecer ahorro"), (0, 0, "left", "bottom", "Mantener")):
        fig.add_annotation(x=x, y=y, xref="x domain", yref="y domain", xanchor=xa, yanchor=ya, showarrow=False,
                           text=f"<b>{texto}</b>", font=dict(color=TINTA_2, size=12))
    xmax = max(float(h["ahorro_kwh_mes"].max()), corte_ahorro) * 1.12 + 1
    fig.update_xaxes(title_text="Ahorro estimado si adopta su plan (kWh/mes)", range=[-0.03 * xmax, xmax])
    fig.update_yaxes(title_text="Probabilidad de mora de la próxima factura", tickformat=".0%", range=[-0.04, 1.06])
    return _estilo(fig, 470, leyenda=foco in h.index)


def puntos_ordenados(valores: pd.Series, corte: float, referencias: dict[str, float], titulo_x: str,
                     foco: str | None = None, porcentaje: bool = False) -> go.Figure:
    """Cada hogar en su fila, ordenados de mayor a menor, sobre un solo eje. El corte elegido es la
    línea continua; las referencias (otros cortes que ya usa el código), líneas punteadas."""
    v = valores.dropna().sort_values()
    ids = v.index.astype(str).tolist()
    fmt = (lambda x: f"{100 * x:.0f} %") if porcentaje else (lambda x: _es(x, ",.1f"))
    sobre = v >= corte
    fig = go.Figure()
    fig.add_scatter(x=v.values, y=ids, mode="lines", line=dict(color=GRILLA, width=1), hoverinfo="skip", showlegend=False)
    for mascara, color, nombre in ((~sobre, GRIS, "Por debajo del corte"), (sobre, AZUL, "Desde el corte")):
        m = mascara & (v.index != foco)
        if m.any():
            fig.add_scatter(x=v[m].values, y=v[m].index.astype(str), mode="markers", name=nombre,
                            marker=dict(size=11, color=color, line=dict(color=FONDO, width=2)),
                            hovertemplate="<b>%{y}</b>: %{x" + (":.0%" if porcentaje else ":,.1f") + "}<extra></extra>")
    if foco in v.index:
        fig.add_scatter(x=[v[foco]], y=[str(foco)], mode="markers", name=f"Hogar {foco}",
                        marker=dict(size=14, color=FOCO, line=dict(color=FONDO, width=2)),
                        hovertemplate="<b>%{y}</b>: %{x" + (":.0%" if porcentaje else ":,.1f") + "}<extra></extra>")
    trazos = ["dot", "dash", "dashdot", "longdash"]
    lineas = [("Corte elegido", corte, dict(color=TINTA, width=1.5))]
    lineas += [(n, x, dict(color=TINTA_2, width=1.5, dash=trazos[i % len(trazos)]))
               for i, (n, x) in enumerate((n, x) for n, x in referencias.items() if x is not None)]
    for nombre, x, estilo in lineas:   # la línea a lo alto del gráfico y su nombre en la leyenda
        fig.add_vline(x=x, line=estilo)
        fig.add_scatter(x=[None], y=[None], mode="lines", line=estilo, name=f"{nombre}: {fmt(x)}")
    xmax = max(float(v.max()), corte, *[x for _, x, _ in lineas]) * 1.08
    fig.update_xaxes(title_text=titulo_x, range=[0, 1.02] if porcentaje else [0, xmax],
                     tickformat=".0%" if porcentaje else None)
    fig.update_yaxes(showgrid=False, tickfont=dict(size=11), type="category", categoryorder="array", categoryarray=ids)
    fig = _estilo(fig, 20 * len(v) + 170, leyenda=True)
    fig.update_layout(margin=dict(t=110))
    return fig


def calibracion(filas: list[dict]) -> go.Figure:
    """Probabilidad que dio el modelo (x) contra la mora que de verdad ocurrió (y), por grupos de facturas.
    Sobre la diagonal: la probabilidad es creíble."""
    d = pd.DataFrame(filas)
    fig = go.Figure()
    fig.add_scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(color=GRIS, width=1), name="Probabilidad perfecta",
                    hoverinfo="skip")
    fig.add_scatter(x=d["predicho"], y=d["observado"], mode="markers+text", name="Grupos de facturas",
                    text=[f"{n} fact." for n in d["facturas"]], textposition="middle right", textfont=dict(size=11, color=TINTA_2),
                    marker=dict(size=12, color=AZUL, line=dict(color=FONDO, width=2)),
                    customdata=np.column_stack([d["desde"], d["hasta"], d["facturas"]]),
                    hovertemplate="Dijo entre %{customdata[0]:.0%} y %{customdata[1]:.0%} (promedio %{x:.0%})"
                                  "<br>Cayeron en mora: %{y:.0%} de %{customdata[2]} facturas<extra></extra>")
    fig.update_xaxes(title_text="Probabilidad que dio el modelo", range=[0, 1.05], tickformat=".0%")
    fig.update_yaxes(title_text="Facturas que cayeron en mora", range=[0, 1.05], tickformat=".0%")
    return _estilo(fig, 340, leyenda=True)


# --- Prepago --------------------------------------------------------------------------------
def mes_prepago(kwh_dia: np.ndarray, fila: pd.Series, objetivo: float) -> go.Figure:
    """Un mes del hogar con prepago: consumo acumulado contra lo que tiene para gastar (saldo y luego crédito)."""
    dias = np.arange(1, len(kwh_dia) + 1)
    acumulado = np.cumsum(kwh_dia)
    saldo = float(fila["recarga_kwh"])
    disponible = np.full(len(dias), saldo)
    dia = fila["dia_sin_saldo"]
    if pd.notna(dia):
        por_dia = max(float(fila["meta_kwh_dia"]) * (1 - objetivo), float(fila["minimo_kwh_dia"]))
        disponible = saldo + np.where(dias >= dia, (dias - dia + 1) * por_dia, 0.0)
    fig = go.Figure()
    fig.add_scatter(x=dias, y=disponible, mode="lines", name="Saldo recargado + crédito", line=dict(color=TINTA_2, width=2, dash="dash"),
                    hovertemplate="Día %{x}: tiene %{y:,.0f} kWh para gastar<extra></extra>")
    fig.add_scatter(x=dias, y=np.full(len(dias), saldo), mode="lines", name="Saldo recargado", line=dict(color=TINTA, width=1.5),
                    hovertemplate="Recargó %{y:,.0f} kWh<extra></extra>")
    fig.add_scatter(x=dias, y=acumulado, mode="lines", name="Consumo acumulado (con prepago)", line=dict(color=AZUL, width=2),
                    hovertemplate="Día %{x}: lleva %{y:,.0f} kWh<extra></extra>")
    exceso = acumulado > disponible + 1e-9
    if exceso.any():
        fig.add_scatter(x=dias[exceso], y=acumulado[exceso], mode="markers", name="Exceso (tarifa × factor)",
                        marker=dict(size=8, color=SUBE, line=dict(color=FONDO, width=2)),
                        hovertemplate="Día %{x}: por encima de lo disponible<extra></extra>")
    for x, texto in ((fila.get("dia_alerta"), "Alerta por la app"), (dia, "Se acaba el saldo")):
        if pd.notna(x):
            fig.add_vline(x=float(x), line=dict(color=TINTA_2, width=1, dash="dot"))
            fig.add_annotation(x=float(x), y=1.0, yref="paper", text=f"{texto} (día {int(x)})", showarrow=False,
                               xanchor="right" if texto.startswith("Alerta") else "left", yanchor="bottom",
                               font=dict(size=11, color=TINTA_2))
    fig.update_xaxes(title_text="Día del mes", showgrid=False)
    fig.update_yaxes(title_text="kWh acumulados en el mes", rangemode="tozero")
    fig = _estilo(fig, 380, leyenda=True)
    fig.update_layout(margin=dict(t=70), legend=dict(y=1.08))
    return fig


def linea(x, y, titulo_x: str, titulo_y: str, marca_x: float | None = None, porcentaje_y: bool = False) -> go.Figure:
    """Una sola serie con puntos; marca_x resalta el valor elegido."""
    fig = go.Figure(go.Scatter(x=x, y=y, mode="lines+markers", line=dict(color=AZUL, width=2),
                               marker=dict(size=8, color=AZUL, line=dict(color=FONDO, width=2)),
                               hovertemplate="%{x:.0%}: %{y" + (":.0%" if porcentaje_y else ":,.1f") + "}<extra></extra>"))
    if marca_x is not None:
        fig.add_vline(x=marca_x, line=dict(color=TINTA_2, width=1, dash="dot"))
    fig.update_xaxes(title_text=titulo_x, tickformat=".0%")
    fig.update_yaxes(title_text=titulo_y, rangemode="tozero", tickformat=".0%" if porcentaje_y else None)
    return _estilo(fig, 300)


# --- ICE ------------------------------------------------------------------------------------
def mapa_ice(h: pd.DataFrame, subindices: list[str], foco: str | None = None) -> go.Figure:
    """Tabla del ICE como mapa de calor: hogares (el mejor arriba) × ICE y subíndices, de 0 a 100."""
    t = h.sort_values("ice", ascending=True)
    columnas = ["ice", *subindices]
    etiquetas = [f"<b>{i}</b>" if i == foco else str(i) for i in t.index]
    fig = go.Figure(go.Heatmap(
        z=t[columnas].values, x=[CORTO.get(c, c) for c in columnas], y=etiquetas,
        zmin=0, zmax=100, colorscale=ESCALA_SEC, xgap=2, ygap=2,
        texttemplate="%{z:.0f}", textfont=dict(size=12),
        colorbar=dict(title=dict(text="0 = más oportunidad<br>100 = bien", font=dict(color=TINTA_2, size=11)),
                      thickness=10, len=0.6, tickfont=dict(color=TINTA_2), outlinewidth=0),
        hovertemplate="%{y} · %{x}: %{z:.0f}<extra></extra>"))
    fig.update_xaxes(side="top", showline=False, showgrid=False)
    fig.update_yaxes(showline=False, showgrid=False)
    return _estilo(fig, 26 * len(t) + 60)


# --- Ficha del hogar ------------------------------------------------------------------------
def subindices_hogar(fila: pd.Series, mediana: pd.Series, subindices: list[str], nombres: dict) -> go.Figure:
    orden = list(reversed(subindices))
    y = [nombres.get(s, s) for s in orden]
    fig = go.Figure()
    fig.add_bar(x=[fila[s] for s in orden], y=y, orientation="h", marker_color=AZUL, name="Este hogar",
                text=[f"{fila[s]:.0f}" for s in orden], textposition="outside", cliponaxis=False,
                textfont=dict(color=TINTA), hovertemplate="%{y}: %{x:.0f}<extra>Este hogar</extra>")
    fig.add_scatter(x=[mediana[s] for s in orden], y=y, mode="markers", name="Mediana de los hogares",
                    marker=dict(symbol="line-ns", size=22, color=TINTA, line=dict(width=2, color=TINTA)),
                    hovertemplate="%{y}: mediana %{x:.0f}<extra></extra>")
    fig.update_xaxes(range=[0, 112], title_text="Puntaje (100 = bien)")
    fig.update_yaxes(showgrid=False)
    return _estilo(fig, _alto_barras(len(orden)) + 24, leyenda=True)


def barra_usos(fila: pd.Series) -> go.Figure:
    """En qué se va la energía del hogar: una barra partida, con la participación impresa donde cabe."""
    fig = go.Figure()
    total = sum(float(fila.get(f"{c}_kwh_mes", 0) or 0) for c, _ in USOS) or 1.0
    for i, (c, nombre) in enumerate(USOS):
        kwh = float(fila.get(f"{c}_kwh_mes", 0) or 0)
        p = kwh / total
        color = GRIS if c == "otros" else SERIE[i]
        texto = TINTA if c == "otros" else TEXTO_SOBRE[i]
        fig.add_bar(x=[p], y=[""], orientation="h", name=nombre, marker=dict(color=color, line=dict(color=FONDO, width=2)),
                    text=[f"{p:.0%}" if p >= 0.08 else ""], textposition="inside", insidetextanchor="start",
                    textfont=dict(color=texto, size=12), customdata=[[kwh]],
                    hovertemplate=f"{nombre}: %{{x:.0%}} · %{{customdata[0]:.0f}} kWh/mes<extra></extra>")
    fig.update_layout(barmode="stack", bargap=0.35, barcornerradius=4)
    fig.update_xaxes(visible=False, range=[0, 1.0])
    fig.update_yaxes(visible=False)
    fig = _estilo(fig, 104, leyenda=True)
    fig.update_layout(legend=dict(traceorder="normal"), margin=dict(t=30, b=0))
    return fig


def perfil_24h(perfil: pd.DataFrame, foco: str, horas_punta) -> go.Figure:
    """Consumo promedio por hora: el hogar en foco contra la mediana de los hogares."""
    horas = list(range(24))
    fig = go.Figure()
    fig.add_vrect(x0=min(horas_punta) - 0.5, x1=max(horas_punta) + 0.5, fillcolor=FRANJA, line_width=0, layer="below",
                  annotation_text="Hora pico", annotation_position="top left",
                  annotation_font=dict(color=TINTA_2, size=11))
    fig.add_scatter(x=horas, y=perfil.median().reindex(horas).values, mode="lines", name="Mediana de los hogares",
                    line=dict(color=GRIS, width=2), hovertemplate="%{x}:00 · %{y:.2f} kWh<extra>Mediana</extra>")
    fig.add_scatter(x=horas, y=perfil.loc[foco].reindex(horas).values, mode="lines", name=f"Hogar {foco}",
                    line=dict(color=FOCO, width=2), hovertemplate="%{x}:00 · %{y:.2f} kWh<extra>" + foco + "</extra>")
    fig.update_xaxes(title_text="Hora del día", tickmode="array", tickvals=list(range(0, 24, 3)),
                     ticktext=[f"{h}:00" for h in range(0, 24, 3)], showgrid=False)
    fig.update_yaxes(title_text="kWh en la hora (promedio)", rangemode="tozero")
    return _estilo(fig, 300, leyenda=True)


def consumo_mensual(mensual: pd.DataFrame, foco: str) -> go.Figure:
    muestra = mensual.groupby("mes")["kwh_dia"].median()
    hogar = mensual[mensual["id_hogar"] == foco].set_index("mes")["kwh_dia"]
    fig = go.Figure()
    fig.add_scatter(x=muestra.index, y=muestra.values, mode="lines", name="Mediana de los hogares",
                    line=dict(color=GRIS, width=2), hovertemplate="%{x}: %{y:.1f} kWh/día<extra>Mediana</extra>")
    fig.add_scatter(x=hogar.index, y=hogar.values, mode="lines+markers", name=f"Hogar {foco}",
                    line=dict(color=FOCO, width=2), marker=dict(size=7, line=dict(color=FONDO, width=2)),
                    hovertemplate="%{x}: %{y:.1f} kWh/día<extra>" + foco + "</extra>")
    fig.update_xaxes(title_text="Mes", showgrid=False, type="category", nticks=8)
    fig.update_yaxes(title_text="kWh por día (promedio del mes)", rangemode="tozero")
    return _estilo(fig, 300, leyenda=True)


# --- Portafolio -----------------------------------------------------------------------------
def portafolio(recs: pd.DataFrame) -> go.Figure:
    """Tres medidas por producto, lado a lado y con el mismo orden: hogares, kWh/mes y kW en punta."""
    g = recs.assign(producto=recs["nombre"].map(corto_producto)).groupby("producto").agg(
        hogares=("id_hogar", "nunique"), kwh=("kwh_mes", "sum"), kw=("kw_punta", "sum")).sort_values("hogares")
    fig = make_subplots(rows=1, cols=3, shared_yaxes=True, horizontal_spacing=0.06,
                        subplot_titles=("Hogares a los que se recomienda", "Ahorro estimado (kWh/mes)", "Libera en punta, estimado (kW)"))
    for j, (col, fmt) in enumerate((("hogares", ".0f"), ("kwh", ",.0f"), ("kw", ",.2f")), start=1):
        texto = [_es(x, fmt) for x in g[col]]
        fig.add_bar(x=g[col], y=g.index, orientation="h", marker_color=AZUL, text=texto, textposition="outside",
                    cliponaxis=False, textfont=dict(color=TINTA), hovertemplate="%{y}: %{text}<extra></extra>",
                    row=1, col=j)
        fig.update_xaxes(range=[0, max(float(g[col].max()), 1e-9) * 1.3], row=1, col=j)
    for a, eje in zip(fig.layout.annotations, ("xaxis", "xaxis2", "xaxis3")):   # títulos alineados a la izquierda
        a.update(x=fig.layout[eje].domain[0], xanchor="left", font=dict(size=12, color=TINTA_2))
    fig.update_yaxes(showgrid=False)
    fig = _estilo(fig, _alto_barras(len(g)) + 30)
    fig.update_layout(margin=dict(t=40))
    return fig


# --- El Niño --------------------------------------------------------------------------------
def riesgo_tarifario(riesgo: pd.DataFrame) -> go.Figure:
    x = ["Sin alza" if a == 0 else f"+{a:.0%}".replace("%", " %") for a in riesgo["alza_tarifa"]]
    fig = go.Figure(go.Bar(
        x=x, y=riesgo["hogares_en_riesgo"], marker_color=AZUL,
        text=[f"{n} ({p:.0%})" for n, p in zip(riesgo["hogares_en_riesgo"], riesgo["pct_hogares"])],
        textposition="outside", cliponaxis=False, textfont=dict(color=TINTA),
        hovertemplate="%{x}: %{text} de los hogares<extra></extra>"))
    fig.update_xaxes(title_text="Alza de la tarifa", showgrid=False, type="category")
    fig.update_yaxes(title_text="Hogares en riesgo", rangemode="tozero",
                     range=[0, max(1, int(riesgo["hogares_en_riesgo"].max())) * 1.25], dtick=1 if riesgo["hogares_en_riesgo"].max() <= 10 else None)
    fig.update_layout(bargap=0.55)
    return _estilo(fig, 300)


# --- Exploración ----------------------------------------------------------------------------
def mapa_hora_mes(mapa: pd.DataFrame, horas_punta) -> go.Figure:
    fig = go.Figure(go.Heatmap(
        z=mapa.values, x=[f"{h}:00" for h in mapa.columns], y=list(mapa.index), colorscale=ESCALA_SEC,
        xgap=1, ygap=1, colorbar=dict(title=dict(text="kWh en la hora", font=dict(color=TINTA_2, size=11)),
                                      thickness=10, len=0.7, tickfont=dict(color=TINTA_2), outlinewidth=0),
        hovertemplate="%{y} · %{x}: %{z:.2f} kWh<extra></extra>"))
    fig.add_vrect(x0=min(horas_punta) - 0.5, x1=max(horas_punta) + 0.5, line=dict(color=TINTA, width=1.5))   # hora pico
    fig.update_xaxes(showgrid=False, showline=False, tickangle=0, nticks=8)
    fig.update_yaxes(showgrid=False, showline=False, autorange="reversed", type="category")
    fig = _estilo(fig, 22 * len(mapa) + 80)
    fig.update_layout(margin=dict(t=28))
    return fig


def tipos_de_dia(tipos: pd.DataFrame, horas_punta) -> go.Figure:
    """Forma promedio del día de cada tipo de semana (% del consumo del día en cada hora)."""
    horas = [c for c in tipos.columns if str(c).isdigit()]
    fig = go.Figure()
    fig.add_vrect(x0=min(horas_punta) - 0.5, x1=max(horas_punta) + 0.5, fillcolor=FRANJA, line_width=0, layer="below")
    for i, (_, fila) in enumerate(tipos.iterrows()):
        color = SERIE[i] if i < len(SERIE) else GRIS
        fig.add_scatter(x=[int(h) for h in horas], y=fila[horas].astype(float).values, mode="lines", name=str(fila["nombre"]),
                        line=dict(color=color, width=2), hovertemplate="%{x}:00 · %{y:.1%} del día<extra>%{fullData.name}</extra>")
    fig.update_xaxes(title_text="Hora del día", tickvals=list(range(0, 24, 3)), ticktext=[f"{h}:00" for h in range(0, 24, 3)],
                     showgrid=False)
    fig.update_yaxes(title_text="% del consumo del día", tickformat=".0%", rangemode="tozero")
    fig = _estilo(fig, 340, leyenda=True)
    fig.update_layout(legend=dict(orientation="h", y=1.02, yanchor="bottom"))
    return fig


def dispersion(h: pd.DataFrame, x: str, y: str, titulo_x: str, titulo_y: str, foco: str | None = None) -> tuple[go.Figure, float]:
    """Nube de puntos con recta de mínimos cuadrados. Devuelve la figura y la correlación de Pearson."""
    d = h[[x, y]].dropna()
    r = float(d[x].corr(d[y])) if len(d) > 2 else float("nan")
    fig = go.Figure()
    if len(d) > 2 and d[x].std() > 0:
        m, b = np.polyfit(d[x], d[y], 1)
        xs = np.linspace(d[x].min(), d[x].max(), 20)
        fig.add_scatter(x=xs, y=m * xs + b, mode="lines", line=dict(color=GRIS, width=2), name="Tendencia", hoverinfo="skip")
    color = [FOCO if i == foco else AZUL for i in d.index]
    fig.add_scatter(x=d[x], y=d[y], mode="markers", name="Hogares", text=d.index.astype(str),
                    marker=dict(size=11, color=color, line=dict(color=FONDO, width=2)),
                    hovertemplate="<b>%{text}</b><br>" + titulo_x + ": %{x:,.0f}<br>" + titulo_y + ": %{y:,.0f}<extra></extra>")
    fig.update_xaxes(title_text=titulo_x)
    fig.update_yaxes(title_text=titulo_y)
    return _estilo(fig, 340), r


def correlaciones(h: pd.DataFrame, columnas: dict[str, str]) -> go.Figure:
    """Matriz de correlación (Pearson), solo el triángulo inferior y sin la diagonal.
    Rojo = se mueven juntas; azul = al revés."""
    c = h[list(columnas)].astype(float).corr()
    nombres = list(columnas.values())
    z = c.iloc[1:, :-1].where(~np.triu(np.ones((len(c) - 1, len(c) - 1), dtype=bool), k=1))
    fig = go.Figure(go.Heatmap(
        z=z.values, x=nombres[:-1], y=nombres[1:], zmin=-1, zmax=1, colorscale=DIVERGENTE, xgap=2, ygap=2,
        texttemplate="%{z:.2f}", textfont=dict(size=11), hoverongaps=False,
        colorbar=dict(title=dict(text="r", font=dict(color=TINTA_2)), thickness=10, len=0.7,
                      tickfont=dict(color=TINTA_2), outlinewidth=0),
        hovertemplate="%{y} vs %{x}: r = %{z:.2f}<extra></extra>"))
    fig.update_xaxes(showgrid=False, showline=False, tickangle=-35)
    fig.update_yaxes(showgrid=False, showline=False, autorange="reversed")
    return _estilo(fig, 44 * len(columnas) + 120)


# --- Rigor ----------------------------------------------------------------------------------
def auc_por_umbral(por_umbral: list[dict]) -> go.Figure | None:
    """Modelo contra la regla simple (repetir el último resultado conocido), con cada definición de mora."""
    pruebas = [("meses_posteriores", "Meses posteriores"), ("hogares_nuevos", "Hogares que el modelo no vio")]
    filas = [u for u in por_umbral if any(p in u for p, _ in pruebas)]
    if not filas:
        return None
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, subplot_titles=[t for _, t in pruebas], horizontal_spacing=0.06)
    x = [f"> {u['umbral_dias']} días<br>({u['prevalencia']:.0%} en mora)" for u in filas]
    for j, (clave, _) in enumerate(pruebas, start=1):
        for serie, nombre, color in (("modelo_auc", "Modelo", AZUL), ("regla_auc", "Regla simple", GRIS)):
            fig.add_bar(x=x, y=[u.get(clave, {}).get(serie) for u in filas], name=nombre, marker_color=color,
                        showlegend=j == 1, legendgroup=nombre,
                        text=[_es(v, ".2f") if v is not None else "" for v in (u.get(clave, {}).get(serie) for u in filas)],
                        textposition="outside", cliponaxis=False, textfont=dict(color=TINTA, size=11),
                        hovertemplate="%{x}<br>" + nombre + ": AUC %{y:.3f}<extra></extra>", row=1, col=j)
    fig.add_hline(y=0.5, line=dict(color=TINTA_2, width=1), annotation_text="Azar", annotation_position="bottom right",
                  annotation_font=dict(color=TINTA_2, size=11))
    fig.update_yaxes(range=[0, 1.08], title_text="AUC", row=1, col=1)
    fig.update_xaxes(showgrid=False)
    fig.update_annotations(font=dict(size=12, color=TINTA_2))
    fig = _estilo(fig, 360, leyenda=True)
    fig.update_layout(bargap=0.35, bargroupgap=0.08, margin=dict(t=60))
    fig.update_layout(legend=dict(y=1.12))
    return fig
