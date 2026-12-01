"""Tablero del ICE para tomar decisiones: a quién atender, con qué producto y cuánto aporta ante El Niño.

    uv run streamlit run app/tablero.py

Lee solo los resultados del pipeline (salidas/<origen>/). Corre en local: con datos reales no se
publica (términos de la hackatón y docs/01-problema.md §13).
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))                     # para importar el paquete ice
sys.path.insert(0, str(Path(__file__).parent))    # y los módulos del tablero

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import datos  # noqa: E402
import graficos as g  # noqa: E402
from ice import config, nino, portafolio, prepago, sintetico  # noqa: E402
from ice import pago as modelo_pago  # noqa: E402
from ice.indice import NOMBRES  # noqa: E402

st.set_page_config(page_title="ICE · Tablero", page_icon="⚡", layout="wide")
GRAFICO = {"displaylogo": False, "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"]}


def num(x: float, dec: int = 0) -> str:
    """Número en formato colombiano: 1.234,5"""
    if x is None or pd.isna(x):
        return "—"
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(x: float, dec: int = 0) -> str:
    return "—" if x is None or pd.isna(x) else f"{num(100 * x, dec)} %"


def grafico(fig, key: str | None = None) -> None:
    st.plotly_chart(fig, theme=None, config=GRAFICO, key=key)


def ver_tabla(df: pd.DataFrame, titulo: str = "Ver la tabla", **kw) -> None:
    """Toda cifra de un gráfico también se puede leer en una tabla."""
    with st.expander(titulo):
        st.dataframe(df, **kw)


@st.cache_data(show_spinner="Cargando resultados…")
def cargar(ruta: str, _marca: float) -> datos.Resultados:
    return datos.cargar(ruta)


# --- Barra lateral --------------------------------------------------------------------------
carpetas = datos.carpetas()
if not carpetas:
    st.error("No hay resultados. Corre primero el pipeline: `uv run python -m ice.pipeline --datos data/sintetico`")
    st.stop()

with st.sidebar:
    st.markdown("### ⚡ ICE · Tablero")
    carpeta = st.selectbox("Resultados", carpetas, format_func=lambda p: f"salidas/{p.name}")
    r = cargar(str(carpeta), (carpeta / datos.REQUERIDO).stat().st_mtime)
    h = r.hogares
    por_ice = h.sort_values("ice").index.tolist()
    foco = st.selectbox("Hogar en foco", por_ice, index=0, key="foco",
                        format_func=lambda i: f"{i} · ICE {h.loc[i, 'ice']:.0f}",
                        help="Ordenados de menor a mayor ICE (más oportunidad primero). Se resalta en todos los gráficos.")
    st.caption("Corre en local y lee solo los resultados del pipeline. Con datos reales no se publica.")

son_sinteticos = datos.es_sintetico(carpeta)
n = len(h)
cal = r.calidad.get("ami", {})
st.title("Índice de Comportamiento Energético")
st.caption(f"{n} hogares · consumo hora a hora del {cal.get('desde', '¿?')} al {cal.get('hasta', '¿?')} · "
           f"resultados de `salidas/{carpeta.name}/`")
if son_sinteticos:
    st.warning("**Datos sintéticos.** Las cifras son de demostración y no describen a los hogares de EPM.", icon="🧪")
if r.faltan:
    st.info(f"Faltan {', '.join(r.faltan)}: corre de nuevo el pipeline para ver las curvas por hora y por mes.", icon="ℹ️")

NOMBRES_PESTANAS = ["Resumen y prioridades", "Ficha del hogar", "El Niño", "Portafolio", "Prepago", "ICE",
                    "Exploración", "Rigor y supuestos"]
# ?pestana=El Niño abre directo esa pestaña (útil para grabar el video)
pedida = st.query_params.get("pestana")
pestanas = st.tabs(NOMBRES_PESTANAS, default=pedida if pedida in NOMBRES_PESTANAS else None)

# === 1. Resumen ============================================================================
with pestanas[0]:
    alzas = datos.alzas(h.columns)
    alza_max = alzas[-1] if alzas else None
    en_riesgo = int(h[f"en_riesgo_alza_{alza_max}"].sum()) if alza_max else None
    en_riesgo_hoy = int(h["en_riesgo_alza_0%"].sum()) if "en_riesgo_alza_0%" in h else None
    consumo_total = float(h["kwh_mes"].sum())

    c = st.columns(4)
    c[0].metric("ICE mediano", f"{num(h['ice'].median())} / 100", border=True,
                help="0 a 100 con umbrales fijos: alto = eficiente, poco concentrado en la punta y al día con sus pagos.")
    c[1].metric("Ahorro estimado (kWh/mes)", num(h["ahorro_kwh_mes"].sum()), border=True,
                help=f"Si cada hogar adopta su plan: {pct(h['ahorro_kwh_mes'].sum() / consumo_total)} de lo que consumen. "
                     "Es una estimación con supuestos nuestros (pestaña Portafolio).")
    c[2].metric("Menos en punta, estimado (W)", num(h["ahorro_kw_punta"].sum() * 1000), border=True,
                help=f"Promedio de {num(h['ahorro_kw_punta'].mean() * 1000)} W por hogar entre 6 y 10 p. m.")
    if alza_max:
        c[3].metric(f"Riesgo con +{alza_max.replace('%', ' %')}", f"{en_riesgo} de {n}", border=True,
                    delta=f"{en_riesgo - en_riesgo_hoy:+d} frente a hoy" if en_riesgo_hoy is not None else None,
                    delta_color="inverse",
                    help=f"Hogares en riesgo si la tarifa sube {alza_max.replace('%', ' %')}: P(mora) del doble de la mora "
                         "promedio, o una factura nueva muy por encima de la más alta pagada a tiempo.")

    st.subheader("¿A quién atender primero y con qué?")
    pago_r = r.resumen.get("pago", {})
    prevalencia = float(pago_r.get("prevalencia_mora", config.UMBRAL_RIESGO_PRODUCTO))
    vista_pedida = st.query_params.get("vista")   # ?vista=Por eje abre directo esa vista
    vista = st.segmented_control("Vista", ["Mapa", "Por eje"], key="vista",
                                 default=vista_pedida if vista_pedida in ("Mapa", "Por eje") else "Mapa",
                                 help="Por eje: cada variable por separado, con los cortes que ya usa el código, "
                                      "para decidir qué cuenta como alto.") or "Mapa"
    s1, s2 = st.columns(2, gap="large")
    corte = s1.slider("Ahorro estimado que cuenta como alto (kWh/mes)", 0.0, float(max(1.0, h["ahorro_kwh_mes"].max())),
                      float(round(h["ahorro_kwh_mes"].median(), 1)), step=0.5,
                      help="Por defecto, la mediana de los hogares.")
    umbral = s2.slider("Probabilidad de mora que cuenta como alta", 0.05, 0.95,
                       float(config.UMBRAL_RIESGO_PRODUCTO), step=0.01, format="%.2f",
                       help=f"Por defecto, el corte con el que se armaron los planes ({pct(config.UMBRAL_RIESGO_PRODUCTO)}, "
                            "config.UMBRAL_RIESGO_PRODUCTO): desde ahí el hogar recibe prepago con crédito y eficiencia, "
                            "y nada solar. Si lo mueves, cambian los cuadrantes pero no los planes: para eso se cambia "
                            f"config y se corre de nuevo el pipeline. La mora promedio de las facturas es {pct(prevalencia)}.")
    h = h.assign(cuadrante=datos.cuadrante(h["ahorro_kwh_mes"], h["prob_mora"], corte, umbral))

    def tarjetas(contenedores) -> None:
        for cont, ((alto, riesgo), (nombre, accion)) in zip(contenedores, datos.CUADRANTES.items()):
            ids = h.index[h["cuadrante"] == nombre].tolist()
            with cont.container(border=True):
                st.markdown(f"**{nombre}** · {len(ids)} hogares  \n{accion}")
                if ids:
                    st.caption(", ".join(ids))

    if vista == "Mapa":
        izq, der = st.columns([3, 2], gap="large")
        with izq:
            grafico(g.mapa_accion(h, corte, umbral, foco), key="mapa_accion")
            st.caption("Cada punto es un hogar. Pasa el cursor para ver su ahorro, su riesgo y los productos de su plan. "
                       "El ahorro es una estimación: la suma de lo que ahorrarían los productos de su plan (hasta 3) si "
                       "los adopta. Los hogares no tienen hoy esos productos; los supuestos están en la pestaña Portafolio.")
        tarjetas([der] * 4)
    else:
        riesgo_tarifa = min(0.9, config.FACTOR_RIESGO_PREVALENCIA * prevalencia)
        a, b = st.columns(2, gap="large")
        with a:
            st.markdown("**Ahorro estimado por hogar**")
            grafico(g.puntos_ordenados(h["ahorro_kwh_mes"], corte, {"Mediana": float(h["ahorro_kwh_mes"].median())},
                                       "Ahorro estimado si adopta su plan (kWh/mes)", foco), key="eje_ahorro")
            st.caption(f"{int((h['ahorro_kwh_mes'] >= corte).sum())} de {n} hogares desde el corte.")
        with b:
            st.markdown("**Probabilidad de mora de la próxima factura**")
            grafico(g.puntos_ordenados(h["prob_mora"], umbral, {
                "Mora promedio de las facturas": prevalencia,
                "Corte de los planes (prepago)": config.UMBRAL_RIESGO_PRODUCTO,
                "Desde aquí, riesgo tarifario": riesgo_tarifa}, "Probabilidad de mora", foco, porcentaje=True),
                key="eje_mora")
            st.caption(f"{int((h['prob_mora'] >= umbral).sum())} de {n} hogares desde el corte. Las líneas punteadas son "
                       "los cortes que ya usa el código: prepago (config.UMBRAL_RIESGO_PRODUCTO) y riesgo tarifario "
                       f"({num(config.FACTOR_RIESGO_PREVALENCIA)} × la mora promedio, máximo 90 %).")
        tarjetas(st.columns(4))

    # --- Cómo se calculan las dos variables del mapa --------------------------------------
    mod = pago_r.get("modelo")
    with st.expander("Probabilidad de mora: cómo se calcula y qué tan confiable es", expanded=vista == "Por eje"):
        if not mod or r.explicacion is None or foco not in r.explicacion.index:
            st.info("Corre de nuevo el pipeline para ver la fórmula, las variables y la calibración del modelo.")
        else:
            dias = pago_r.get("mora_dias_umbral", config.MORA_DIAS_UMBRAL)
            st.markdown(
                f"**Qué predice:** que la próxima factura del hogar caiga en mora, es decir, que se pague con más de "
                f"{dias} días de atraso o siga sin pagar. **Con qué:** una regresión logística regularizada "
                f"(C = {num(mod['C'], 1)}), entrenada con {num(pago_r.get('facturas', 0))} facturas de "
                f"{pago_r.get('hogares', '¿?')} hogares. Cada factura usa solo lo que se sabía el día en que se emitió.")
            st.latex(r"P(\text{mora}) = \frac{1}{1 + e^{-z}} \qquad z = \beta_0 + \sum_j \beta_j \, \frac{x_j - \bar{x}_j}{s_j}")
            ex = r.explicacion.loc[foco]
            filas = []
            for v, d in mod["variables"].items():
                filas.append({"Variable": modelo_pago.NOMBRES.get(v, v), "Cómo se calcula": modelo_pago.DESCRIPCION.get(v, ""),
                              "β": num(d["coef"], 3), "Media x̄": num(d["media"], 3), "Desv. s": num(d["desv"], 3),
                              f"Valor en {foco}": num(ex.get(v), 3), f"Aporte a z en {foco}": num(ex.get(f"aporte_{v}"), 3)})
            st.table(pd.DataFrame(filas).set_index("Variable"))
            st.caption("β > 0 sube la probabilidad; β < 0 la baja. Las variables se estandarizan (x − x̄) / s, así que "
                       "los β se comparan entre sí. Media y desviación son de las facturas de entrenamiento.")
            a, b = st.columns(2, gap="large")
            with a:
                st.markdown(f"**Por qué el hogar {foco} tiene {pct(ex['prob_mora'])}**")
                aportes = pd.Series({modelo_pago.NOMBRES.get(v, v): ex[f"aporte_{v}"] for v in mod["variables"]})
                grafico(g.barras_signo(aportes, "Aporte a z", "Sube la mora", "Baja la mora"), key="desglose_mora")
                st.markdown(f"z = β₀ ({num(ex['intercepto'], 3)}) + suma de aportes ({num(ex['z'] - ex['intercepto'], 3)}) = "
                            f"**{num(ex['z'], 3)}**  \nP = 1 / (1 + e^(−z)) = **{pct(ex['prob_mora'], 1)}**")
            with b:
                st.markdown("**La probabilidad frente a la historia de cada hogar**")
                hist = (r.explicacion[["prob_mora", "tasa_mora_hist", "dias_mora_prom_hist", "mora_ultima_conocida",
                                       "n_previas"]].sort_values("prob_mora", ascending=False).rename_axis("Hogar"))
                st.dataframe(hist, column_config={
                    "prob_mora": st.column_config.ProgressColumn("P(mora)", format="percent", min_value=0, max_value=1),
                    "tasa_mora_hist": st.column_config.NumberColumn("En mora antes", format="percent"),
                    "dias_mora_prom_hist": st.column_config.NumberColumn("Días de mora prom.", format="%.1f"),
                    "mora_ultima_conocida": st.column_config.CheckboxColumn("Última en mora"),
                    "n_previas": st.column_config.NumberColumn("Facturas", format="%d")})
                st.caption("Para contrastar: si un hogar con mucha mora en su historia sale con P(mora) baja (o al revés), "
                           "el desglose de la izquierda dice por qué.")

            prueba = "meses_posteriores" if pago_r.get("meses_posteriores", {}).get("calibracion") else "hogares_nuevos"
            val = pago_r.get(prueba, {})
            if val.get("calibracion"):
                st.markdown("**¿Es creíble la probabilidad?** Se comprueba con facturas que el modelo no vio "
                            + (f"(desde {val.get('prueba_desde')})." if prueba == "meses_posteriores" else "(hogares fuera del entrenamiento)."))
                a, b = st.columns(2, gap="large")
                with a:
                    grafico(g.calibracion(val["calibracion"]), key="calibracion")
                    st.caption("Las facturas se ordenan por la probabilidad que les dio el modelo y se parten en 4 grupos con "
                               "la misma cantidad de facturas. Cada punto: lo que dijo el modelo en promedio contra la parte "
                               "que de verdad cayó en mora. Sobre la diagonal, el porcentaje es creíble; por encima, el modelo "
                               "se queda corto; por debajo, exagera.")
                with b:
                    st.markdown("**Si se llama alta a una P(mora) desde…**")
                    ua = pd.DataFrame(val.get("umbral_alto", [])).astype(float).rename(columns={
                        "umbral": "Corte", "pct_marcadas": "Marcadas", "precision": "Precisión", "exhaustividad": "Cobertura"})
                    st.dataframe(ua, hide_index=True, placeholder="—",
                                 column_config={c: st.column_config.NumberColumn(format="percent") for c in ua.columns})
                    st.caption("**Marcadas:** % de las facturas que quedan como riesgo alto. **Precisión:** de las marcadas, "
                               "cuántas cayeron en mora. **Cobertura:** de las que cayeron en mora, cuántas se marcaron. "
                               "Un corte bajo cubre casi toda la mora pero marca a muchos que pagan; uno alto acierta más "
                               "en los que marca y deja pasar más. Ese balance decide el corte.")

    with st.expander("Ahorro estimado: cómo se calcula", expanded=vista == "Por eje"):
        st.markdown(
            "Para cada hogar se buscan **señales** en su consumo (lo que sí sale de los datos). Cada señal activa un "
            "producto del portafolio con un **ahorro supuesto** (pestaña Portafolio). Las señales se ordenan por puntaje "
            "y el plan toma hasta 3 productos; el ahorro del plan es la suma de los suyos.")
        st.latex(r"\text{puntaje} = \left(\$_{\text{cliente}} + kW_{\text{punta}} \times "
                 r"V_{kW} + V_{\text{mora}}\right) \times \text{adopción}")
        st.caption(f"$ cliente = kWh ahorrados × precio marginal del kWh del hogar. V_kW = ${num(config.VALOR_KW_PUNTA_COP_MES)} "
                   f"por kW menos en punta al mes. V_mora = {pct(config.VALOR_MORA_EVITADA)} de la factura en riesgo "
                   "(solo prepago). Adopción: qué tan probable es que el hogar lo tome. Todos son supuestos en ice/config.py.")
        if r.senales is not None:
            tabla_sup = portafolio.supuestos().set_index("senal")
            sup, nombre_senal = tabla_sup["Ahorro que suponemos"], tabla_sup["Señal en el consumo"]
            s = r.senales[r.senales["id_hogar"] == foco].sort_values("puntaje", ascending=False)
            en_plan = set(r.recomendaciones.loc[r.recomendaciones["id_hogar"] == foco, "senal"].str.split(" \\+ ").explode())
            st.markdown(f"**Señales del hogar {foco}**")
            st.table(pd.DataFrame({
                "Señal": s["senal"].map(nombre_senal),
                "Lo que se midió": s["senal_texto"], "Supuesto": s["senal"].map(sup),
                "kWh/mes": s["kwh_mes"].map(lambda x: num(x, 1)), "W en punta": (s["kw_punta"] * 1000).map(num),
                "$/mes": s["cop_cliente_mes"].map(lambda x: f"${num(x)}"), "Puntaje": s["puntaje"].map(num),
                "En el plan": s["senal"].isin(en_plan).map({True: "Sí", False: "No"})}).set_index("Señal"))

    tabla = (h[["cuadrante", "ice", "ahorro_kwh_mes", "ahorro_kw_punta", "ahorro_cop_mes", "prob_mora", "productos"]]
             .assign(ahorro_kw_punta=lambda d: d["ahorro_kw_punta"] * 1000)
             .sort_values(["cuadrante", "ahorro_kwh_mes"], ascending=[True, False]).rename_axis("Hogar"))
    cols_tabla = {"cuadrante": "Cuadrante", "ice": st.column_config.NumberColumn("ICE", format="%.0f"),
                  "ahorro_kwh_mes": st.column_config.NumberColumn("Ahorro estimado (kWh/mes)", format="%.1f"),
                  "ahorro_kw_punta": st.column_config.NumberColumn("En punta (W)", format="%.0f"),
                  "ahorro_cop_mes": st.column_config.NumberColumn("Ahorro estimado ($/mes)", format="localized"),
                  "prob_mora": st.column_config.ProgressColumn("P(mora)", format="percent", min_value=0, max_value=1),
                  "productos": "Plan"}
    ver_tabla(tabla, "Ver la tabla de prioridades", column_config=cols_tabla)
    st.download_button("Descargar prioridades (CSV)", tabla.to_csv().encode("utf-8-sig"),
                       file_name=f"prioridades_{carpeta.name}.csv", mime="text/csv")

# === 2. Ficha del hogar ====================================================================
with pestanas[1]:
    f = h.loc[foco]
    st.subheader(f"Hogar {foco}")
    st.badge(str(f.get("segmento", "")), icon=":material/home:", color="gray")
    c = st.columns(5)
    c[0].metric("ICE", f"{num(f['ice'])} / 100", border=True, help=f"Puesto {int(f['posicion'])} de {n} (1 = el mejor).")
    c[1].metric("Consumo (kWh/mes)", num(f["kwh_mes"]), border=True,
                delta=f"{num(f['kwh_mes'] - config.CONSUMO_SUBSISTENCIA_KWH, 0)} vs. subsistencia",
                delta_color="inverse", delta_arrow="off",
                help=f"Subsistencia: {config.CONSUMO_SUBSISTENCIA_KWH} kWh/mes. Por encima, el kWh se paga sin subsidio.")
    c[2].metric("Permanente", f"{num(f['base_w'])} W", border=True,
                help=f"Lo que nunca se apaga (nevera, aparatos en espera). Mediana de los hogares: {num(h['base_w'].median())} W.")
    c[3].metric("En la hora pico", pct(f["pct_punta"]), border=True,
                help="Parte del consumo del día que cae entre 6 y 10 p. m. Si fuera parejo, sería 17 %.")
    c[4].metric("P(mora)", pct(f["prob_mora"]), border=True,
                help="De la próxima factura, según el modelo de salud de pago.")

    a, b = st.columns(2, gap="large")
    with a:
        st.markdown("**Subíndices del ICE**")
        grafico(g.subindices_hogar(f, h[r.subindices].median(), r.subindices, NOMBRES), key="ficha_sub")
    with b:
        st.markdown("**En qué se va la energía** (señales del medidor, no aparatos)")
        if foco in r.usos.index:
            u = r.usos.loc[foco]
            grafico(g.barra_usos(u), key="ficha_usos")
            senales = {"carga_base_alta": "Consumo permanente alto", "ducha_electrica": "Picos de mañana (ducha eléctrica u otro aparato potente)",
                       "lavado_frecuente": "Motores frecuentes (lavadora u otros)", "solar": "Tiene paneles solares"}
            activas = [t for k, t in senales.items() if str(u.get(k, False)).lower() == "true"]
            st.markdown("**Señales detectadas:** " + (" · ".join(activas) if activas else "ninguna fuera de lo común"))
            ver_tabla(pd.DataFrame({"kWh/mes": [u.get(f"{k}_kwh_mes") for k, _ in g.USOS],
                                    "Participación": [u.get(f"pct_{k}") for k, _ in g.USOS]},
                                   index=[nombre for _, nombre in g.USOS]).round(3))

    if r.perfil is not None and foco in r.perfil.index:
        a, b = st.columns(2, gap="large")
        with a:
            st.markdown("**Cuándo consume:** promedio por hora del día")
            grafico(g.perfil_24h(r.perfil, foco, config.HORAS_PUNTA), key="ficha_24h")
        with b:
            st.markdown("**Cómo va mes a mes**")
            if r.mensual is not None:
                grafico(g.consumo_mensual(r.mensual, foco), key="ficha_mes")

    st.markdown("#### Plan sugerido")
    st.caption("Productos del portafolio de EPM que se le podrían ofrecer; el hogar no los tiene hoy. "
               "Las cifras son estimaciones con los supuestos de la pestaña Portafolio.")
    recs = r.recomendaciones[r.recomendaciones["id_hogar"] == foco].sort_values("prioridad")
    if recs.empty:
        st.caption("Sin señales que pidan un producto: el hogar ya está bien en todo lo que mide el ICE.")
    for rec in recs.itertuples():
        with st.container(border=True):
            x, y = st.columns([3, 1])
            x.markdown(f"**{rec.prioridad} · {rec.nombre}**  \n{rec.justificacion}")
            partes = []
            if rec.kwh_mes > 0:
                partes.append(f"**{num(rec.kwh_mes)}** kWh/mes")
            if rec.cop_cliente_mes > 0:
                partes.append(f"**${num(rec.cop_cliente_mes)}**/mes")
            if rec.kw_punta > 0:
                partes.append(f"**{num(rec.kw_punta * 1000)}** W en punta")
            y.markdown("<br>".join(partes) or "Protege el pago", unsafe_allow_html=True)

    if alzas:
        st.markdown("#### Si sube la tarifa")
        riesgo_h = pd.DataFrame({
            "Alza": ["Sin alza" if a == "0%" else f"+{a.replace('%', ' %')}" for a in alzas],
            "P(mora)": [pct(f[f"prob_mora_alza_{a}"]) for a in alzas],
            "¿En riesgo?": ["Sí" if str(f[f"en_riesgo_alza_{a}"]).lower() == "true" else "No" for a in alzas],
        }).set_index("Alza").T
        st.dataframe(riesgo_h)

# === 3. El Niño ============================================================================
with pestanas[2]:
    pn = r.resumen.get("nino", {})
    base = pn.get("promedio_por_cliente")
    st.subheader("Aporte ante El Niño")
    st.caption("Kilovatios que no se piden en la hora pico, energía que no se genera y agua que se queda en el embalse. "
               "Siempre por escenarios: nunca una sola cifra.")
    if base is None:
        st.info("Corre de nuevo el pipeline para habilitar la calculadora de escenarios.")
        st.dataframe(r.escenarios)
    else:
        c = st.columns(3)
        clientes = c[0].number_input("Hogares a los que se escala", min_value=1_000, max_value=5_000_000,
                                     value=int(round(config.CLIENTES_EPM_TOTAL or base["clientes"])), step=10_000,
                                     help=f"Base del pipeline: {pn.get('base', '')}. Los 22 hogares no representan a "
                                          "todos los clientes de EPM: la cifra vale para hogares parecidos.")
        adopcion = c[1].slider("Adopción del plan", 0.01, 0.50, 0.15, step=0.01, format="%.2f",
                               help="Fracción de hogares que hace el cambio. Escenarios del pipeline: "
                                    + ", ".join(pct(a) for a in config.ADOPCION))
        meses = c[2].slider("Meses del episodio", 1, 12, int(pn.get("meses_episodio", config.MESES_EPISODIO)))
        e = nino.impacto(base["kw_punta"], base["kwh_mes"], clientes, adopcion, meses)

        st.markdown(f"<div style='font-size:64px;font-weight:600;line-height:1.05;margin-top:8px'>"
                    f"{num(e['mw_evitados_punta'], 2)} MW</div>"
                    f"<div style='color:#666;margin-bottom:12px'>menos en la hora pico si {num(e['hogares_que_adoptan'])} "
                    f"hogares ({pct(adopcion)}) adoptan su plan</div>", unsafe_allow_html=True)
        k = st.columns(4)
        k[0].metric("Energía ahorrada", f"{num(e['gwh_ahorrados'], 2)} GWh", border=True, help=f"En {meses} meses.")
        k[1].metric("Agua en el embalse", f"{num(e['agua_m3'] / 1e6, 2)} M m³", border=True,
                    help=f"Millones de m³. V = E / (ρ·g·H·η), con H = {num(config.CAIDA_M)} m y "
                         f"η = {num(config.EFICIENCIA_TURBINA, 2)}.")
        k[2].metric("Piscinas olímpicas", num(e["piscinas_olimpicas"]), border=True,
                    help=f"{num(config.PISCINA_OLIMPICA_M3)} m³ cada una.")
        k[3].metric("Hogares que adoptan", num(e["hogares_que_adoptan"]), border=True)
        st.caption(f"Por hogar que adopta: {num(base['kw_punta'] * 1000)} W menos en punta y {num(base['kwh_mes'], 1)} kWh/mes "
                   "(promedio del plan de los hogares). MW = hogares × adopción × kW por hogar; "
                   "se usa el consumo de todos en la misma hora pico, no los picos de cada uno sumados.")

        a, b = st.columns(2, gap="large")
        with a:
            st.markdown("**Qué producto aporta más MW** (con la adopción elegida)")
            kw = r.recomendaciones.assign(producto=r.recomendaciones["nombre"].map(g.corto_producto)).groupby("producto")["kw_punta"].sum()
            kw = kw[kw > 0]
            if kw.sum() > 0:
                mw = kw / kw.sum() * e["mw_evitados_punta"]
                grafico(g.barras_h(mw[mw >= 0.005], ",.2f", " MW", "MW evitados en punta"), key="nino_producto")
        with b:
            st.markdown("**Escenarios de referencia del pipeline**")
            esc = r.escenarios.rename(columns={"adopcion": "Adopción", "hogares_que_adoptan": "Hogares", "mw_evitados_punta": "MW en punta",
                                               "gwh_ahorrados": "GWh", "agua_m3": "Agua (m³)", "piscinas_olimpicas": "Piscinas"})
            st.dataframe(esc, hide_index=True, column_config={
                "Adopción": st.column_config.NumberColumn(format="percent"),
                **{c: st.column_config.NumberColumn(format="localized") for c in esc.columns if c != "Adopción"}})

    st.subheader("Clientes en riesgo si sube la tarifa")
    a, b = st.columns([2, 3], gap="large")
    with a:
        grafico(g.riesgo_tarifario(r.riesgo), key="nino_riesgo")
    with b:
        if alzas:
            elegida = st.segmented_control("Alza", alzas, default=alzas[-1], key="alza",
                                           format_func=lambda a: "Sin alza" if a == "0%" else f"+{a.replace('%', ' %')}")
            elegida = elegida or alzas[-1]
            quienes = h[h[f"en_riesgo_alza_{elegida}"].astype(str).str.lower() == "true"]
            st.dataframe(quienes[["prob_mora_alza_0%", f"prob_mora_alza_{elegida}", "ice", "productos"]]
                         .sort_values(f"prob_mora_alza_{elegida}", ascending=False).rename_axis("Hogar"),
                         column_config={"prob_mora_alza_0%": st.column_config.NumberColumn("P(mora) hoy", format="percent"),
                                        f"prob_mora_alza_{elegida}": st.column_config.NumberColumn("P(mora) con el alza", format="percent"),
                                        "ice": st.column_config.NumberColumn("ICE", format="%.0f"), "productos": "Plan"})
            st.caption("En riesgo: P(mora) de al menos el doble de la mora promedio, o una factura nueva más de "
                       f"{pct(config.MARGEN_CAPACIDAD)} por encima de la más alta que ha pagado a tiempo.")

# === 4. Portafolio =========================================================================
with pestanas[3]:
    st.subheader("Qué ofrecer y a cuántos")
    st.caption("Productos del portafolio de EPM que se le podrían ofrecer a cada hogar según las señales de su consumo. "
               "Los hogares no los tienen hoy, y los ahorros son estimaciones: abajo están los supuestos.")
    rc = r.recomendaciones
    if rc.empty:
        st.info("No hay recomendaciones.")
    else:
        grafico(g.portafolio(rc), key="portafolio")
        c = st.columns(3)
        c[0].metric("Recomendaciones", len(rc), border=True, help="Hasta 3 por hogar.")
        c[1].metric("Ahorro estimado para los clientes", f"${num(rc['cop_cliente_mes'].sum())}/mes", border=True,
                    help="Al precio marginal del kWh de cada hogar (sin subsidio por encima de la subsistencia).")
        c[2].metric("Hogares con al menos un producto", rc["id_hogar"].nunique(), border=True)
        st.markdown("**Quién recibe qué** (1 = primera prioridad)")
        matriz = (rc.assign(producto=rc["nombre"].map(g.corto_producto))
                  .pivot_table(index="id_hogar", columns="producto", values="prioridad", aggfunc="min")
                  .reindex(h.sort_values("ice").index).rename_axis("Hogar"))
        st.dataframe(matriz.map(lambda v: "" if pd.isna(v) else str(int(v))))

    st.subheader("De dónde sale cada recomendación ⚠️")
    nombres_producto = {i: g.corto_producto(n) for i, n in sintetico.PORTAFOLIO}
    nombres_producto.update({i: g.corto_producto(n) for i, n in zip(rc["id_producto"], rc["nombre"])})
    sup = portafolio.supuestos()
    sup["Producto"] = sup["Producto"].map(lambda c: nombres_producto.get(c, c))
    st.table(sup.drop(columns="senal").set_index("Producto"))
    st.markdown(
        "- **Lo que sale de los datos:** las señales de cada hogar (cuánto, cuándo y en qué consume), su probabilidad "
        "de mora y si ya tiene paneles (se ve en la energía que inyecta).\n"
        "- **Lo que suponemos:** qué producto atiende cada señal, cuánto ahorra y qué tan probable es que el hogar lo "
        "adopte. El portafolio no trae ahorros ni costos de referencia; se le preguntará a EPM en el foro.\n"
        "- **Lo que no sabemos:** si un hogar ya tiene alguno de los productos (prepago, EPM a tu puerta, un "
        "diagnóstico). Los datos no lo dicen, así que se asume que no.\n"
        "- **En pesos:** el ahorro se valora al precio marginal del kWh de cada hogar (sin subsidio por encima de la "
        "subsistencia).")
    st.caption("Todos los supuestos viven en ice/config.py (UMBRAL_SENAL, AHORRO_SENAL, FACTIBILIDAD y "
               "PRODUCTO_POR_SENAL): si EPM da cifras de referencia, se cambian ahí y se corre de nuevo el pipeline.")

# === 5. Prepago ============================================================================
@st.cache_data(show_spinner="Simulando el prepago…")
def simular_prepago(_r: datos.Resultados, clave: str, hogares: tuple, reduccion: float, recarga: float,
                    objetivo: float, factor: float, condonacion: float) -> pd.DataFrame:
    return prepago.simular(_r.diario, _r.hogares["base_w"], _r.precio, reduccion=reduccion, recarga=recarga,
                           objetivo=objetivo, factor=factor, condonacion=condonacion, hogares=list(hogares))


with pestanas[4]:
    st.subheader("Prepago con crédito para los hogares de riesgo alto")
    st.markdown(
        f"Para los hogares con P(mora) de {pct(config.UMBRAL_RIESGO_PRODUCTO)} o más. No hay facturas que vencer: "
        "el riesgo pasa a ser quedarse sin saldo, y el plan lo cubre así:\n"
        "1. **Recarga** al empezar el mes su **meta**: la mediana de su consumo diario en sus meses anteriores (como la "
        "meta de la CREG) por los días del mes.\n"
        f"2. **Alerta** por la app cuando el saldo le alcanza para {config.DIAS_ALERTA_SALDO} días.\n"
        "3. Si se queda sin saldo, **crédito de energía** para los días que faltan: hasta su meta menos el ahorro "
        "objetivo, y nunca menos que su consumo permanente (la nevera). Se paga en las recargas siguientes: no es un "
        "regalo, para que no convenga recargar poco a propósito.\n"
        "4. Lo que pase del crédito se paga a la **tarifa por un factor** (el de la CREG para estratos 1 a 3).\n"
        "5. Si el mes siguiente cierra por debajo de la meta, se le **perdona** parte del crédito: el premio por ahorrar.\n"
        "6. La primera vez que se queda sin saldo, **diagnóstico de eficiencia** para ajustar su meta y su recarga.")
    if r.diario is None or r.precio is None:
        st.info("Corre de nuevo el pipeline para simular el prepago con el consumo diario de cada hogar.")
    else:
        en_plan = sorted(h.index[h["prob_mora"] >= config.UMBRAL_RIESGO_PRODUCTO].tolist())
        c = st.columns(5)
        red = c[0].slider("Baja del consumo con prepago", 0.0, 0.30, float(config.REDUCCION_PREPAGO), 0.01, format="%.2f",
                          help="13 % en el experimento aleatorio de Ciudad del Cabo (Jack y Smith, NBER w22895).")
        rec = c[1].slider("Recarga (fracción de su meta)", 0.5, 1.2, float(config.RECARGA_SOBRE_META), 0.05, format="%.2f",
                          help="Cuánto alcanza a recargar al empezar el mes. Un hogar con dificultades puede no alcanzar su meta.")
        obj = c[2].slider("Ahorro objetivo", 0.0, 0.30, float(config.AHORRO_OBJETIVO), 0.01, format="%.2f",
                          help="El crédito llega hasta la meta menos este porcentaje.")
        fac = c[3].slider("Factor del exceso", 1.0, 2.0, float(config.FACTOR_EXCESO), 0.05, format="%.2f",
                          help="CREG 101 120 de 2026: 1,30 para estratos 1 a 3. Verificar que siga vigente.")
        con = c[4].slider("Crédito que se perdona", 0.0, 1.0, float(config.CONDONACION_CREDITO), 0.05, format="%.2f",
                          help="Si el mes siguiente cierra por debajo de la meta.")
        if not en_plan:
            st.info(f"Ningún hogar llega a P(mora) de {pct(config.UMBRAL_RIESGO_PRODUCTO)}.")
        else:
            clave = f"{carpeta}:{(carpeta / datos.REQUERIDO).stat().st_mtime}"
            sim = simular_prepago(r, clave, tuple(en_plan), red, rec, obj, fac, con)
            tot = prepago.totales(sim)
            if not tot.get("hogares"):
                st.info("Los hogares de riesgo alto no tienen historia suficiente para calcular su meta (3 meses).")
            else:
                k = st.columns(5)
                k[0].metric("Hogares en el plan", tot["hogares"], border=True, help=f"{tot['meses_simulados']} meses simulados.")
                k[1].metric("Meses sin saldo", pct(tot["pct_meses_sin_saldo"]), border=True,
                            help="Meses en que el saldo se acaba antes de terminar el mes."
                                 + (f" Día mediano: {num(tot['dia_sin_saldo_mediano'])}." if tot.get("dia_sin_saldo_mediano") else ""))
                k[2].metric("Crédito (kWh/mes)", num(tot["credito_kwh_por_hogar_mes"], 1), border=True,
                            help=f"Promedio por hogar. Exceso a tarifa × factor: {num(tot['exceso_kwh_por_hogar_mes'], 1)} kWh por hogar-mes.")
                k[3].metric("Ahorro (kWh/mes)", num(tot["ahorro_kwh_por_hogar_mes"], 1), border=True,
                            help="Promedio por hogar: lo que baja el consumo al pasar a prepago. Suma al aporte ante El Niño.")
                k[4].metric("Costo EPM ($/mes)", num(tot["costo_neto_epm_cop_por_hogar_mes"]), border=True,
                            help="Promedio por hogar: crédito perdonado menos el recargo del exceso. El crédito que se paga no es costo. "
                                 "Negativo = el recargo cubre el perdón.")

                a, b = st.columns([3, 2], gap="large")
                with a:
                    hogar_p = st.selectbox("Hogar", en_plan, index=en_plan.index(foco) if foco in en_plan else 0, key="hogar_prepago",
                                           format_func=lambda i: f"{i} · P(mora) {pct(h.loc[i, 'prob_mora'])}")
                    meses_h = sim[sim["id_hogar"] == hogar_p]
                    if meses_h.empty:
                        st.info("Este hogar no tiene historia suficiente para calcular su meta.")
                    else:
                        sin_saldo = meses_h[meses_h["dia_sin_saldo"].notna()]
                        por_defecto = (sin_saldo if len(sin_saldo) else meses_h)["mes"].iloc[-1]
                        lista = meses_h["mes"].tolist()
                        mes_p = st.selectbox("Mes", lista, index=lista.index(por_defecto), key="mes_prepago",
                                             format_func=lambda m: m + (" · se queda sin saldo" if m in set(sin_saldo["mes"]) else ""))
                        fila = meses_h[meses_h["mes"] == mes_p].iloc[0]
                        dmes = r.diario[(r.diario["id_hogar"] == hogar_p)
                                        & (r.diario["fecha"].dt.to_period("M").astype(str) == mes_p)].sort_values("fecha")
                        grafico(g.mes_prepago(dmes["kwh"].to_numpy() * (1 - red), fila, obj), key="mes_prepago_graf")
                        texto = (f"Meta {num(fila['meta_kwh_dia'], 1)} kWh/día · recargó {num(fila['recarga_kwh'])} kWh · "
                                 f"consumió {num(fila['consumo_kwh'])} kWh")
                        if pd.notna(fila["dia_sin_saldo"]):
                            texto += (f" · se quedó sin saldo el día {int(fila['dia_sin_saldo'])} · crédito "
                                      f"{num(fila['credito_kwh'], 1)} kWh (${num(fila['credito_cop'])}) · exceso "
                                      f"{num(fila['exceso_kwh'], 1)} kWh")
                        st.caption(texto + ".")
                with b:
                    st.markdown("**¿Y si no alcanza a recargar toda su meta?**")
                    niveles = [round(x, 2) for x in np.arange(0.6, 1.21, 0.05)]
                    sens = pd.DataFrame([{"recarga": f, **prepago.totales(simular_prepago(r, clave, tuple(en_plan), red, f, obj, fac, con))}
                                         for f in niveles])
                    grafico(g.linea(sens["recarga"], sens["pct_meses_sin_saldo"], "Recarga (fracción de su meta)",
                                    "Meses sin saldo", marca_x=rec, porcentaje_y=True), key="sens_recarga")
                    st.caption("Si recarga su meta completa y consume menos por el prepago, casi nunca se queda sin saldo y el "
                               "crédito casi no se usa. Ese crédito existe para los meses en que no alcanza a recargar.")
                    ver_tabla(sens[["recarga", "pct_meses_sin_saldo", "credito_kwh_por_hogar_mes", "exceso_kwh_por_hogar_mes",
                                    "costo_neto_epm_cop_por_hogar_mes"]].rename(columns={
                        "recarga": "Recarga", "pct_meses_sin_saldo": "Meses sin saldo", "credito_kwh_por_hogar_mes": "Crédito (kWh)",
                        "exceso_kwh_por_hogar_mes": "Exceso (kWh)", "costo_neto_epm_cop_por_hogar_mes": "Costo neto EPM ($)"}),
                        hide_index=True)

                st.markdown("**Por hogar**")
                ph = prepago.por_hogar(sim).join(h[["prob_mora"]])
                if r.explicacion is not None:
                    ph = ph.join(r.explicacion[["tasa_mora_hist"]])
                st.dataframe(ph.rename_axis("Hogar").sort_values("prob_mora", ascending=False), placeholder="—", column_config={
                    "prob_mora": st.column_config.NumberColumn("P(mora)", format="percent"),
                    "tasa_mora_hist": st.column_config.NumberColumn("En mora antes", format="percent"),
                    "meses": st.column_config.NumberColumn("Meses", format="%d"),
                    "pct_meses_sin_saldo": st.column_config.NumberColumn("Meses sin saldo", format="percent"),
                    "dia_sin_saldo_mediano": st.column_config.NumberColumn("Día sin saldo", format="%.0f"),
                    "meta_kwh_dia": st.column_config.NumberColumn("Meta (kWh/día)", format="%.1f"),
                    "credito_kwh_mes": st.column_config.NumberColumn("Crédito (kWh/mes)", format="%.1f"),
                    "exceso_kwh_mes": st.column_config.NumberColumn("Exceso (kWh/mes)", format="%.1f"),
                    "ahorro_kwh_mes": st.column_config.NumberColumn("Ahorro (kWh/mes)", format="%.1f"),
                    "pct_meses_cumple_meta": st.column_config.NumberColumn("Meses bajo la meta", format="percent"),
                    "costo_neto_epm_cop_mes": st.column_config.NumberColumn("Costo neto EPM ($/mes)", format="localized"),
                    "precio_kwh": st.column_config.NumberColumn("$/kWh", format="localized")})
                st.caption("Simulación con el consumo diario real de cada hogar: los datos no traen prepago. Supuestos en "
                           "ice/config.py (REDUCCION_PREPAGO, RECARGA_SOBRE_META, AHORRO_OBJETIVO, FACTOR_EXCESO, "
                           "CONDONACION_CREDITO). Fuentes: Jack y Smith, \"Charging Ahead\" (NBER w22895); Resolución CREG "
                           "101 120 de 2026 (programa de incentivos por El Niño; verificar vigencia).")

# === 6. ICE ================================================================================
with pestanas[5]:
    st.subheader("Tabla del ICE")
    a, b = st.columns([3, 2], gap="large")
    with a:
        st.caption("Cada fila es un hogar, del mejor (arriba) al de más oportunidad. Celdas claras = donde está la mejora.")
        grafico(g.mapa_ice(h, r.subindices, foco), key="mapa_ice")
    with b:
        st.markdown("**Cuánto pesa cada subíndice**")
        pesos = r.pesos.set_index("nombre")["peso"]
        grafico(g.barras_h(pesos * 100, ".0f", " %", "Peso en el ICE", rango=[0, float(pesos.max()) * 130]), key="pesos")
        st.caption(f"Las palancas de energía pesan según los kWh recuperables en la muestra; la salud de pago pesa "
                   f"{pct(config.PESO_FINANCIERO)} fijo.")
        tau = r.resumen.get("ice", {}).get("kendall_tau_minimo_sensibilidad")
        if tau is not None:
            st.metric(f"Estabilidad del orden con pesos ±{pct(config.SENSIBILIDAD_PESOS)}", num(tau, 3), border=True,
                      help="Tau de Kendall mínimo entre el orden original y el orden con cada peso movido. 1 = no cambia.")
        anclas = pd.DataFrame([{"Subíndice": NOMBRES[k], "100 (bien)": v[0], "0 (mal)": v[1]} for k, v in config.ANCLAS.items()])
        with st.expander("Umbrales fijos de cada subíndice"):
            st.dataframe(anclas, hide_index=True)
            st.caption("Fijos, no comparando con los otros hogares: el ICE de un hogar no cambia cuando entra otro.")
    ver_tabla(h[["posicion", "ice", "segmento", *r.subindices]].sort_values("posicion"), "Ver la tabla del ICE")

# === 7. Exploración ========================================================================
with pestanas[6]:
    st.subheader("Cuándo y cómo consumen los hogares")
    a, b = st.columns(2, gap="large")
    with a:
        if r.mapa is not None:
            st.markdown("**Consumo por hora y mes** (promedio de los hogares; el recuadro es la hora pico)")
            grafico(g.mapa_hora_mes(r.mapa, config.HORAS_PUNTA), key="hora_mes")
    with b:
        st.markdown("**Tipos de semana** (forma del día, modelo no supervisado)")
        grafico(g.tipos_de_dia(r.tipos, config.HORAS_PUNTA), key="tipos")
        p = r.resumen.get("perfiles", {})
        if p:
            texto = (f"{num(p.get('muestras', 0))} semanas agrupadas en {p.get('k')} tipos · silueta {num(p.get('silueta', 0), 2)} · "
                     f"estabilidad {num(p.get('estabilidad_ari', 0), 2)} (1 = los mismos grupos con otra muestra)")
            if p.get("estabilidad_ari", 1) < 0.8:
                st.warning(f"{texto}. Estabilidad baja: los tipos cambian con otra muestra; no conviene decidir con ellos.", icon="⚠️")
            else:
                st.caption(texto)

    a, b = st.columns(2, gap="large")
    with a:
        st.markdown("**¿El consumo permanente explica el consumo total?**")
        fig, rr = g.dispersion(h, "base_w", "kwh_mes", "Consumo permanente (W)", "Consumo (kWh/mes)", foco)
        grafico(fig, key="base_vs_total")
        st.caption(f"Correlación r = {num(rr, 2)} con {n} hogares.")
    with b:
        st.markdown("**Correlaciones entre variables del hogar**")
        variables = {"kwh_mes": "Consumo", "base_w": "Permanente", "pct_punta": "% en punta", "factor_carga": "Factor de carga",
                     "tendencia": "Tendencia", "sens_temp_kwh_c": "Sensib. al calor", "prob_mora": "P(mora)", "ice": "ICE"}
        variables = {k: v for k, v in variables.items() if k in h.columns and h[k].notna().sum() > 2}
        grafico(g.correlaciones(h, variables), key="correlaciones")
        st.caption(f"Con {n} hogares, una correlación por debajo de ±0,42 no se distingue de cero (p < 0,05).")

    if "sens_temp_kwh_c" in h.columns and h["sens_temp_kwh_c"].notna().any():
        st.markdown("**¿A quién le pega más el calor?** kWh/día de más por cada °C de temperatura")
        grafico(g.barras_signo(h["sens_temp_kwh_c"], "kWh/día por °C", "Consume más con calor", "Consume menos con calor",
                               por_barra=20), key="calor")
        st.caption("Pendiente del consumo diario contra la temperatura media de Medellín (Open-Meteo). Es asociación, no causa.")

# === 8. Rigor y supuestos ==================================================================
with pestanas[7]:
    pago = r.resumen.get("pago", {})
    st.subheader("Salud de pago: ¿el modelo le gana a una regla simple?")
    st.caption("Regla simple: repetir el último resultado que se conocía al emitir la factura. Validación con meses posteriores "
               "y con hogares que el modelo no vio. Sirve para elegir la definición de mora.")
    fig = g.auc_por_umbral(pago.get("por_umbral", []))
    if fig is not None:
        grafico(fig, key="auc")
    a, b = st.columns(2, gap="large")
    with a:
        if pago.get("coeficientes"):
            st.markdown("**Qué empuja la probabilidad de mora** (coeficientes estandarizados)")
            coef = pd.Series(pago["coeficientes"]).rename(lambda k: modelo_pago.NOMBRES.get(k, k))
            grafico(g.barras_signo(coef, "Coeficiente", "Sube la mora", "Baja la mora"), key="coef")
    with b:
        t = pago.get("meses_posteriores", {})
        if t:
            k = st.columns(2)
            k[0].metric("AUC en meses posteriores", num(t["modelo"]["auc"], 2), border=True,
                        delta=f"{num(t['modelo']['auc'] - t['regla_simple']['auc'], 2)} sobre la regla simple")
            k[1].metric("AUC-PR", num(t["modelo"]["auc_pr"], 2), border=True,
                        help=f"IC 95 %: {t['modelo'].get('ic95_auc_pr')}. Prevalencia de mora: {pct(pago.get('prevalencia_mora'))}.")
        st.metric("Facturas para entrenar", f"{num(pago.get('facturas', 0))} de {pago.get('hogares', '¿?')} hogares", border=True)

    st.subheader("Calidad de los datos")
    lim, conc = r.calidad.get("limpieza", {}), r.calidad.get("conciliacion", {})
    k = st.columns(4)
    k[0].metric("Horas medidas válidas", num(lim.get("filas_limpias", 0)), border=True,
                help=f"De {num(lim.get('filas_entrada', 0))}: duplicados {num(lim.get('duplicados', 0))}, "
                     f"errores de medición {num(lim.get('errores_medicion', 0))}.")
    cob = cal.get("cobertura_del_periodo", {})
    k[1].metric("Cobertura del periodo", pct(cob.get("mediana")), border=True,
                help=f"Mediana por hogar. Mínima {pct(cob.get('min'))}; {cal.get('hogares_con_historia_corta', '¿?')} "
                     "hogares con historia corta.")
    k[2].metric("Error medidor vs. factura", pct(conc.get("error_mediano"), 1), border=True,
                help=f"Mediana de {num(conc.get('meses_comparados', 0))} meses; p90 {pct(conc.get('error_p90'), 1)}.")
    coh = r.resumen.get("usos_coherencia", {})
    k[3].metric("Usos que suman el total", "Sí" if coh.get("componentes_negativos", 1) == 0 else "No", border=True,
                help=f"Diferencia máxima con el consumo: {coh.get('max_diferencia_kwh', '¿?')} kWh.")
    if r.detectores is not None:
        st.markdown("**Detectores de señales contra la verdad conocida** (solo en datos sintéticos)")
        st.dataframe(r.detectores.rename(columns={
            "detector": "Detector", "verdaderos": "Hogares que lo tienen", "acertados": "Acertados",
            "falsos_positivos": "Falsos positivos", "perdidos": "Perdidos", "precision": "Precisión",
            "exhaustividad": "Exhaustividad"}), hide_index=True)

    st.subheader("Supuestos por confirmar ⚠️")
    supuestos = pd.DataFrame([
        ("Hora pico", f"{min(config.HORAS_PUNTA)}:00 a {max(config.HORAS_PUNTA) + 1}:00", "Confirmar con EPM"),
        ("Mora", f"más de {config.MORA_DIAS_UMBRAL} días de atraso", "Decidido (1 dic); se revisa con la respuesta del foro"),
        ("Corte de riesgo alto", f"P(mora) de {pct(config.UMBRAL_RIESGO_PRODUCTO)} o más", "Decidido (1 dic): donde empieza el cuarto de más riesgo"),
        ("Consumo de subsistencia", f"{config.CONSUMO_SUBSISTENCIA_KWH} kWh/mes", "Municipios a 1.000 msnm o más"),
        ("Duración del episodio de El Niño", f"{config.MESES_EPISODIO} meses", "Supuesto"),
        ("Base para escalar", r.resumen.get("nino", {}).get("base", ""), "Pedir a EPM"),
        ("Valor de 1 kW menos en punta", f"${num(config.VALOR_KW_PUNTA_COP_MES)}/mes", "Supuesto del puntaje del portafolio"),
        ("Caída y eficiencia de la central", f"{num(config.CAIDA_M)} m · {num(config.EFICIENCIA_TURBINA, 2)}", "Central de referencia"),
        ("Peso de la salud de pago en el ICE", pct(config.PESO_FINANCIERO), "Decisión del equipo"),
        ("Ahorro de cada producto", "ver la pestaña Portafolio", "Pedir cifras de referencia a EPM (foro)"),
        ("Productos que el hogar ya tiene", "se asume que ninguno", "No vienen en los datos"),
    ], columns=["Supuesto", "Valor", "Estado"])
    st.dataframe(supuestos, hide_index=True)
    st.caption("Todos viven en ice/config.py: si EPM responde en el foro, se cambian ahí y se corre de nuevo el pipeline.")
