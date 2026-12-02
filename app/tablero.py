"""Tablero del ICE para tomar decisiones: a quién atender, con qué producto y cuánto aporta ante El Niño.

    uv run streamlit run app/tablero.py

Lee solo los resultados del pipeline (salidas/<origen>/). Corre en local: con datos reales no se
publica (términos de la hackatón y docs/01-problema.md §13). El look (cianotipo) está en app/estilo.py.
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))                     # para importar el paquete ice
sys.path.insert(0, str(Path(__file__).parent))    # y los módulos del tablero

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import datos  # noqa: E402
import estilo  # noqa: E402
import graficos as g  # noqa: E402
from ice import coach, config, nino, portafolio, prepago, sintetico  # noqa: E402
from ice import pago as modelo_pago  # noqa: E402
from ice.indice import NOMBRES  # noqa: E402

st.set_page_config(page_title="ICE · Tablero", page_icon=":material/bolt:", layout="wide")
estilo.aplicar()
GRAFICO = {"displayModeBar": False}
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
REDUCCION_EVIDENCIA = getattr(config, "REDUCCION_PREPAGO_EVIDENCIA", 0.13)


def num(x: float, dec: int = 0) -> str:
    """Número en formato colombiano: 1.234,5"""
    if x is None or pd.isna(x):
        return "—"
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(x: float, dec: int = 0) -> str:
    return "—" if x is None or pd.isna(x) else f"{num(100 * x, dec)} %"


def fecha(texto) -> str:
    """'2025-04-01' → '1 abr 2025'."""
    try:
        d = pd.Timestamp(str(texto))
        return f"{d.day} {MESES[d.month - 1]} {d.year}"
    except (ValueError, TypeError):
        return str(texto)


def alza_txt(etiqueta: str) -> str:
    return "Sin alza" if etiqueta == "0%" else f"+{etiqueta.replace('%', ' %')}"


def sin_cifras(texto: str) -> str:
    """La justificación sin las cifras que ya van en su columna (no se repiten)."""
    t = re.sub(r"\s*Ahorro estimado: .*?/mes\.(?=\s|$)", "", str(texto))
    return re.sub(r"\s*Libera \d+ W en la hora pico\.", "", t).strip()


def para_el_cliente(texto: str) -> str:
    """Lo que vería el hogar no habla de probabilidades: riesgo alto o bajo."""
    return re.sub(r"[Pp]robabilidad de mora de \d+ ?% en la próxima factura\.", "Riesgo de mora alto en la próxima factura.",
                  str(texto))


def grafico(fig, key: str | None = None) -> None:
    st.plotly_chart(fig, theme=None, config=GRAFICO, key=key)


def ver_tabla(df: pd.DataFrame, titulo: str = "Ver la tabla", **kw) -> None:
    """Toda cifra de un gráfico también se puede leer en una tabla."""
    with st.expander(titulo):
        st.dataframe(df, **kw)


def nombre_carpeta(p: Path) -> str:
    return {"real": "Datos reales", "sintetico": "Datos sintéticos"}.get(p.name, p.name)


@st.cache_data(show_spinner="Cargando resultados…")
def cargar(ruta: str, _marca: float) -> datos.Resultados:
    return datos.cargar(ruta)


# --- Barra lateral --------------------------------------------------------------------------
carpetas = datos.carpetas()
if not carpetas:
    st.error("No hay resultados. Corre primero el pipeline: `uv run python -m ice.pipeline --datos data/sintetico`")
    st.stop()

with st.sidebar:
    st.markdown("### Tablero del ICE")
    carpeta = st.selectbox("Resultados", carpetas, format_func=nombre_carpeta)
    r = cargar(str(carpeta), (carpeta / datos.REQUERIDO).stat().st_mtime)
    h = r.hogares
    por_ice = h.sort_values("ice").index.tolist()
    hogar_pedido = st.query_params.get("hogar")   # ?hogar=H20 abre con ese hogar en foco
    foco = st.selectbox("Hogar en foco", por_ice, index=por_ice.index(hogar_pedido) if hogar_pedido in por_ice else 0,
                        key="foco",
                        format_func=lambda i: f"{i} (ICE {h.loc[i, 'ice']:.0f})",
                        help="Ordenados de menor a mayor ICE: más oportunidad primero. Va en ámbar en todos los gráficos.")
    st.caption("Corre en local y lee solo los resultados del pipeline. Con datos reales no se publica.")

son_sinteticos = datos.es_sintetico(carpeta)
n = len(h)
cal = r.calidad.get("ami", {})
riesgo_alto = h["prob_mora"] >= config.UMBRAL_RIESGO_PRODUCTO
st.title("Índice de Comportamiento Energético")
st.caption(f"{n} hogares, consumo hora a hora del {fecha(cal.get('desde', '¿?'))} al {fecha(cal.get('hasta', '¿?'))}.")
if son_sinteticos:
    estilo.aviso("Datos sintéticos.", "Las cifras son de demostración y no describen a los hogares de EPM.")
if r.faltan:
    st.info(f"Faltan {', '.join(r.faltan)}: corre de nuevo el pipeline para ver las curvas por hora y por mes.")

NOMBRES_PESTANAS = ["Resumen y prioridades", "Ficha del hogar", "El Niño", "Portafolio", "Prepago", "Capa digital",
                    "ICE", "Exploración", "Rigor y supuestos"]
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

    items = [("ICE mediano", num(h["ice"].median()), "de 100", "0 a 100, con umbrales fijos"),
             ("Ahorro estimado de los planes", num(h["ahorro_kwh_mes"].sum()), "kWh/mes",
              f"{pct(h['ahorro_kwh_mes'].sum() / consumo_total)} de lo que consumen"),
             ("Menos en la hora pico, estimado", num(h["ahorro_kw_punta"].sum(), 2), "kW",
              f"{num(h['ahorro_kw_punta'].mean() * 1000)} W por hogar, de 6 a 10 p. m.")]
    if alza_max:
        cambio = en_riesgo - en_riesgo_hoy if en_riesgo_hoy is not None else None
        items.append((f"En riesgo si la tarifa sube {alza_max.replace('%', ' %')}", str(en_riesgo), f"de {n}",
                      None if cambio is None else ("los mismos de hoy" if cambio == 0 else f"{cambio:+d} frente a hoy")))
    estilo.cifras(items)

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
    umbral = s2.slider("P(mora) que cuenta como riesgo alto", 0.05, 0.95,
                       float(config.UMBRAL_RIESGO_PRODUCTO), step=0.01, format="%.2f",
                       help=f"Por defecto, el corte con el que se armaron los planes ({pct(config.UMBRAL_RIESGO_PRODUCTO)}, "
                            "config.UMBRAL_RIESGO_PRODUCTO): desde ahí el hogar recibe prepago con crédito y eficiencia, "
                            "y la ruta solar queda como siguiente paso. Si lo mueves, cambian los cuadrantes pero no los "
                            f"planes. La mora promedio de las facturas es {pct(prevalencia)}.")
    h = h.assign(cuadrante=datos.cuadrante(h["ahorro_kwh_mes"], h["prob_mora"], corte, umbral))

    def cuadrantes() -> None:
        filas = []
        for (alto, riesgo), (nombre, accion) in datos.CUADRANTES.items():
            ids = h.index[h["cuadrante"] == nombre].tolist()
            filas.append({"titulo": nombre, "datos": "1 hogar" if len(ids) == 1 else f"{len(ids)} hogares",
                          "texto": accion, "ids": ", ".join(ids), "accion": foco in ids})
        estilo.lista(filas, numerada=False)

    if vista == "Mapa":
        izq, der = st.columns([3, 2], gap="large")
        with izq:
            grafico(g.mapa_accion(h, corte, umbral, foco), key="mapa_accion")
            st.caption("Cada punto es un hogar; el ámbar es el hogar en foco. El ahorro es una estimación: lo que "
                       "ahorrarían los productos de su plan (hasta 3) si los adopta. Los hogares no tienen hoy esos "
                       "productos; los supuestos están en la pestaña Portafolio.")
        with der:
            cuadrantes()
    else:
        riesgo_tarifa = min(0.9, config.FACTOR_RIESGO_PREVALENCIA * prevalencia)
        a, b = st.columns(2, gap="large")
        with a:
            st.markdown("**Ahorro estimado por hogar**")
            grafico(g.puntos_ordenados(h["ahorro_kwh_mes"], corte, {"Mediana": float(h["ahorro_kwh_mes"].median())},
                                       "Ahorro estimado si adopta su plan (kWh/mes)", foco), key="eje_ahorro")
            st.caption(f"{int((h['ahorro_kwh_mes'] >= corte).sum())} de {n} hogares desde el corte.")
        with b:
            st.markdown("**P(mora) de la próxima factura**")
            grafico(g.puntos_ordenados(h["prob_mora"], umbral, {
                "Mora promedio de las facturas": prevalencia,
                "Corte de los planes (prepago)": config.UMBRAL_RIESGO_PRODUCTO,
                "Desde aquí, riesgo tarifario": riesgo_tarifa}, "P(mora)", foco, porcentaje=True),
                key="eje_mora")
            st.caption(f"{int((h['prob_mora'] >= umbral).sum())} de {n} hogares desde el corte. Las líneas punteadas son "
                       "los cortes que ya usa el código: prepago (config.UMBRAL_RIESGO_PRODUCTO) y riesgo tarifario "
                       f"({num(config.FACTOR_RIESGO_PREVALENCIA)} veces la mora promedio, máximo 90 %).")
        cuadrantes()

    # --- Cómo se calculan las dos variables del mapa --------------------------------------
    mod = pago_r.get("modelo")
    with st.expander("P(mora): cómo se calcula y qué tan confiable es", expanded=vista == "Por eje"):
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
            st.caption("β > 0 sube la P(mora); β < 0 la baja. Las variables se estandarizan, (x − x̄) / s, así que "
                       "los β se comparan entre sí. Media y desviación son de las facturas de entrenamiento.")
            a, b = st.columns(2, gap="large")
            with a:
                st.markdown(f"**Por qué el hogar {foco} tiene {pct(ex['prob_mora'])}**")
                aportes = pd.Series({modelo_pago.NOMBRES.get(v, v): ex[f"aporte_{v}"] for v in mod["variables"]})
                grafico(g.barras_signo(aportes, "Aporte a z", "Sube la mora", "Baja la mora"), key="desglose_mora")
                st.markdown(f"z = β₀ ({num(ex['intercepto'], 3)}) + suma de aportes ({num(ex['z'] - ex['intercepto'], 3)}) = "
                            f"**{num(ex['z'], 3)}**  \nP = 1 / (1 + e^(−z)) = **{pct(ex['prob_mora'], 1)}**")
            with b:
                st.markdown("**La P(mora) frente a la historia de cada hogar**")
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
                st.markdown("**¿Es creíble el porcentaje?** Se comprueba con facturas que el modelo no vio "
                            + (f"(desde {val.get('prueba_desde')})." if prueba == "meses_posteriores" else "(hogares fuera del entrenamiento)."))
                a, b = st.columns(2, gap="large")
                with a:
                    grafico(g.calibracion(val["calibracion"]), key="calibracion")
                    st.caption("Las facturas se ordenan por la P(mora) que les dio el modelo y se parten en 4 grupos con "
                               "la misma cantidad de facturas. Cada punto: lo que dijo el modelo en promedio contra la parte "
                               "que de verdad cayó en mora. Sobre la diagonal, el porcentaje es creíble; por encima, el modelo "
                               "se queda corto; por debajo, exagera. Por eso se lee como un orden, no como un porcentaje literal.")
                with b:
                    st.markdown("**Si se llama riesgo alto a una P(mora) desde…**")
                    ua = pd.DataFrame(val.get("umbral_alto", []))
                    cols = [c for c in ("umbral", "pct_marcadas", "precision", "exhaustividad", "veces_azar") if c in ua.columns]
                    ua = ua[cols].astype(float).rename(columns={
                        "umbral": "Corte", "pct_marcadas": "Marcadas", "precision": "Precisión", "exhaustividad": "Cobertura",
                        "veces_azar": "Veces el azar"})
                    st.dataframe(ua, hide_index=True, placeholder="—",
                                 column_config={c: st.column_config.NumberColumn(format="%.2f" if c == "Veces el azar" else "percent")
                                                for c in ua.columns})
                    st.caption("**Marcadas:** % de las facturas que quedan como riesgo alto. **Precisión:** de las marcadas, "
                               "cuántas cayeron en mora. **Cobertura:** de las que cayeron en mora, cuántas se marcaron. "
                               "**Veces el azar:** cobertura dividida por marcadas (marcar al azar da 1). Un corte bajo cubre "
                               "casi toda la mora pero marca a muchos que pagan; uno alto acierta más en los que marca y deja "
                               "pasar más. Ese balance decide el corte.")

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
                "Lo que se midió": s["senal_texto"].map(para_el_cliente), "Supuesto": s["senal"].map(sup),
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
    alto = bool(f["prob_mora"] >= config.UMBRAL_RIESGO_PRODUCTO)
    st.subheader(f"Hogar {foco}")
    segmento = str(f.get("segmento", "") or "").replace(" · ", ", ")
    if segmento and segmento != "nan":
        st.caption(segmento[:1].upper() + segmento[1:])
    sobre = f["kwh_mes"] - config.CONSUMO_SUBSISTENCIA_KWH
    estilo.cifras([
        ("ICE", num(f["ice"]), "de 100", f"puesto {int(f['posicion'])} de {n} (1 es el mejor)"),
        ("Consumo", num(f["kwh_mes"]), "kWh/mes",
         f"{num(abs(sobre))} {'por encima' if sobre > 0 else 'por debajo'} de la subsistencia"),
        ("Consumo permanente", num(f["base_w"]), "W", f"mediana de los hogares: {num(h['base_w'].median())} W"),
        ("En la hora pico", pct(f["pct_punta"]), None, "si fuera parejo, sería 17 %"),
    ])
    st.html("<p class='lapiz'>Riesgo de mora de la próxima factura: "
            + estilo.estado("rojo" if alto else "verde", "alto" if alto else "bajo") + "</p>")

    st.markdown("#### Plan sugerido")
    st.caption("Productos del portafolio de EPM que se le podrían ofrecer; el hogar no los tiene hoy. Las cifras son "
               "estimaciones con los supuestos de la pestaña Portafolio.")
    recs = r.recomendaciones[r.recomendaciones["id_hogar"] == foco].sort_values("prioridad")
    if recs.empty:
        st.caption("Sin señales que pidan un producto: el hogar ya está bien en todo lo que mide el ICE.")
    else:
        filas = []
        for rec in recs.itertuples():
            partes = []
            if rec.kwh_mes > 0:
                partes.append(f"{num(rec.kwh_mes)} kWh/mes")
            if rec.cop_cliente_mes > 0:
                partes.append(f"${num(rec.cop_cliente_mes)}/mes")
            if rec.kw_punta > 0:
                partes.append(f"{num(rec.kw_punta * 1000)} W en punta")
            filas.append({"orden": rec.prioridad, "titulo": g.corto_producto(rec.nombre),
                          "datos_html": "<br>".join(html.escape(p) for p in partes) or "Protege el pago",
                          "texto": para_el_cliente(sin_cifras(rec.justificacion)), "accion": rec.prioridad == 1})
        estilo.lista(filas)
    if r.siguiente is not None and foco in r.siguiente.index:
        texto = str(r.siguiente.loc[foco, "texto"]).removeprefix("Siguiente paso: ")
        st.html(f"<p><b>Siguiente paso.</b> <span class='lapiz'>{html.escape(texto[:1].upper() + texto[1:])}</span></p>")

    if r.capas is not None and foco in r.capas.index:
        cp = r.capas.loc[foco]
        filas = [{"titulo": "Coach hídrico", "datos": "para todos", "texto": cp.get("coach_texto", "")}]
        if str(cp.get("billetera_elegible", False)).lower() == "true" and isinstance(cp.get("billetera_texto"), str):
            filas.append({"titulo": "Billetera energética", "datos": "si la pide", "texto": cp["billetera_texto"]})
        st.markdown("**Sin instalar nada**")
        estilo.lista(filas, numerada=False)

    a, b = st.columns(2, gap="large")
    with a:
        st.markdown("**En qué se va la energía** (señales del medidor, no aparatos)")
        if foco in r.usos.index:
            u = r.usos.loc[foco]
            grafico(g.barra_usos(u), key="ficha_usos")
            senales = {"carga_base_alta": "consumo permanente alto", "ducha_electrica": "picos de mañana (ducha eléctrica u otro aparato potente)",
                       "lavado_frecuente": "motores frecuentes (lavadora u otros)", "solar": "tiene paneles solares"}
            activas = [t for k, t in senales.items() if str(u.get(k, False)).lower() == "true"]
            st.caption("Señales detectadas: " + (", ".join(activas) if activas else "ninguna fuera de lo común") + ".")
            ver_tabla(pd.DataFrame({"kWh/mes": [u.get(f"{k}_kwh_mes") for k, _ in g.USOS],
                                    "Participación": [u.get(f"pct_{k}") for k, _ in g.USOS]},
                                   index=[nombre for _, nombre in g.USOS]).round(3))
    with b:
        st.markdown("**Subíndices del ICE** (100 = bien)")
        grafico(g.subindices_hogar(f, h[r.subindices].median(), r.subindices, NOMBRES), key="ficha_sub")

    if r.perfil is not None and foco in r.perfil.index:
        a, b = st.columns(2, gap="large")
        with a:
            st.markdown("**Cuándo consume:** promedio por hora del día")
            grafico(g.perfil_24h(r.perfil, foco, config.HORAS_PUNTA), key="ficha_24h")
        with b:
            st.markdown("**Cómo va mes a mes**")
            if r.mensual is not None:
                grafico(g.consumo_mensual(r.mensual, foco), key="ficha_mes")

    if alzas:
        st.markdown("#### Si sube la tarifa")
        riesgo_h = pd.DataFrame({
            "Alza": [alza_txt(a) for a in alzas],
            "Riesgo de mora": ["alto" if str(f[f"en_riesgo_alza_{a}"]).lower() == "true" else "bajo" for a in alzas],
        }).set_index("Alza").T
        st.dataframe(riesgo_h)
        # Lo ve el cliente: sin porcentajes del modelo (están comprimidos; la pestaña Rigor los explica)
        st.caption("En riesgo: su riesgo de mora pasa a alto, o la factura nueva queda más de "
                   f"{pct(config.MARGEN_CAPACIDAD)} por encima de la más alta que ha pagado a tiempo.")

# === 3. El Niño ============================================================================
with pestanas[2]:
    pn = r.resumen.get("nino", {})
    base = pn.get("promedio_por_cliente")
    efectos = pn.get("efectos")
    st.subheader("Aporte ante El Niño")
    st.caption("Kilovatios que no se piden en la hora pico, energía que no se genera y agua que se queda en el embalse. "
               "Siempre por escenarios: nunca una sola cifra.")
    if base is None:
        st.info("Corre de nuevo el pipeline para habilitar la calculadora de escenarios.")
        st.dataframe(r.escenarios)
    else:
        c = st.columns(3, gap="large")
        clientes = c[0].number_input("Hogares a los que se escala", min_value=1_000, max_value=5_000_000,
                                     value=int(round(config.CLIENTES_EPM_TOTAL or base["clientes"])), step=10_000,
                                     help=f"Base del pipeline: {pn.get('base', '')}. Los 22 hogares no representan a "
                                          "todos los clientes de EPM: la cifra vale para hogares parecidos.")
        adopcion = c[1].slider("Adopción del plan", 1, 50, 15, step=1, format="%d %%",
                               help="Fracción de hogares que hace el cambio de su plan. Escenarios del pipeline: "
                                    + ", ".join(pct(a) for a in config.ADOPCION))
        adopcion = adopcion / 100
        meses = c[2].slider("Meses del episodio", 1, 12, int(pn.get("meses_episodio", config.MESES_EPISODIO)))

        por_capas = bool(efectos) and hasattr(nino, "capas_acumuladas")
        if por_capas:
            nombres_capas = list(getattr(nino, "VARIANTES", ("Plan por hogar", "+ Coach hídrico para todos",
                                                             "+ Efecto del prepago")))
            kw = nino.capas_acumuladas(adopcion, efectos, "kw_punta")
            kwh = nino.capas_acumuladas(adopcion, efectos, "kwh_mes")
            acumulado = [nino.impacto(kw[i], kwh[i], clientes, 1.0, meses) for i in range(len(nombres_capas))]
            cuenta = st.segmented_control(
                "Qué se cuenta", nombres_capas, default=nombres_capas[0], key="capa_nino",
                help="Capas acumuladas, de lo más medido a lo más supuesto. El plan sale de las señales de cada hogar; "
                     f"el coach le llega a todos y baja {pct(efectos.get('coach', 0))} de lo que queda (Opower); el prepago "
                     f"baja {pct(efectos.get('prepago', 0))} en los de riesgo alto que adoptan (Ciudad del Cabo). Ningún "
                     "kWh se cuenta dos veces.") or nombres_capas[0]
            e = acumulado[nombres_capas.index(cuenta)]
        else:
            e = nino.impacto(base["kw_punta"], base["kwh_mes"], clientes, adopcion, meses)
            e["hogares_que_adoptan"] = round(clientes * adopcion)
        e["hogares_que_adoptan"] = round(clientes * adopcion)

        estilo.titular(f"{num(e['mw_evitados_punta'], 2)} MW", "menos en la hora pico",
                       f"si {num(e['hogares_que_adoptan'])} de {num(clientes)} hogares ({pct(adopcion)}) adoptan su plan")
        estilo.cifras([("Energía que no se genera", num(e["gwh_ahorrados"], 2), "GWh", f"en {meses} meses"),
                       ("Agua que se queda en el embalse", num(e["agua_m3"] / 1e6, 2), "millones de m³",
                        f"caída de {num(config.CAIDA_M)} m, eficiencia {num(config.EFICIENCIA_TURBINA, 2)}"),
                       ("Piscinas olímpicas", num(e["piscinas_olimpicas"]), None, f"{num(config.PISCINA_OLIMPICA_M3)} m³ cada una"),
                       ("Hogares que adoptan", num(e["hogares_que_adoptan"]), None, f"de {num(clientes)}")])

        if por_capas:
            st.markdown("**De dónde sale cada MW** (capas acumuladas, de lo medido a lo supuesto)")
            inc_mw = [acumulado[0]["mw_evitados_punta"]] + [acumulado[i]["mw_evitados_punta"] - acumulado[i - 1]["mw_evitados_punta"]
                                                            for i in range(1, len(acumulado))]
            inc_gwh = [acumulado[0]["gwh_ahorrados"]] + [acumulado[i]["gwh_ahorrados"] - acumulado[i - 1]["gwh_ahorrados"]
                                                         for i in range(1, len(acumulado))]
            etiquetas = ["Plan por hogar", "Coach hídrico para todos", "Efecto del prepago"]
            a, b = st.columns(2, gap="large")
            with a:
                grafico(g.capas_apiladas(etiquetas, inc_mw, ",.2f", " MW", "MW menos en la hora pico"), key="capas_mw")
            with b:
                grafico(g.capas_apiladas(etiquetas, inc_gwh, ",.2f", " GWh", f"GWh que no se generan en {meses} meses"),
                        key="capas_gwh")
            st.caption(f"Plan por hogar: {num(base['kw_punta'] * 1000)} W menos en punta y {num(base['kwh_mes'], 1)} kWh/mes "
                       "por hogar que adopta (promedio de los planes). MW = hogares × kW de cada uno en la misma hora pico, "
                       "no los picos de cada uno sumados. Coach hídrico: el 2 % promedio de los reportes de Opower "
                       "(Allcott 2011), sobre lo que queda. Efecto del prepago: el 13 % de Ciudad del Cabo (Jack y Smith), "
                       "el supuesto más lejano de estos datos: va de último.")

        a, b = st.columns(2, gap="large")
        with a:
            st.markdown("**Qué producto aporta más MW del plan** (con la adopción elegida)")
            kwp = (r.recomendaciones.assign(producto=r.recomendaciones["nombre"].map(g.corto_producto))
                   .groupby("producto")["kw_punta"].sum())
            kwp = kwp[kwp > 0]
            plan_mw = acumulado[0]["mw_evitados_punta"] if por_capas else e["mw_evitados_punta"]
            if kwp.sum() > 0:
                mw = kwp / kwp.sum() * plan_mw
                grafico(g.barras_h(mw[mw >= 0.005], ",.2f", " MW", "MW evitados en punta"), key="nino_producto")
        with b:
            st.markdown("**Escenarios de referencia del pipeline**")
            if r.variantes is not None:
                esc = r.variantes.pivot_table(index="adopcion", columns="variante", values="mw_evitados_punta")
                esc = esc[[c for c in getattr(nino, "VARIANTES", esc.columns) if c in esc.columns]]
                corto = {"Plan por hogar": "Plan", "+ Coach hídrico para todos": "Con coach",
                         "+ Efecto del prepago": "Con prepago"}
                tabla_esc = esc.map(lambda x: num(x, 2)).rename(columns=lambda c: corto.get(c, c))
                tabla_esc.index = [pct(a) for a in esc.index]
                st.table(tabla_esc.rename_axis("Adopción"))
                st.caption("MW menos en la hora pico, por capa acumulada: cada columna suma la anterior.")
            else:
                esc = r.escenarios.rename(columns={"adopcion": "Adopción", "hogares_que_adoptan": "Hogares",
                                                   "mw_evitados_punta": "MW en punta", "gwh_ahorrados": "GWh",
                                                   "agua_m3": "Agua (m³)", "piscinas_olimpicas": "Piscinas"})
                st.dataframe(esc, hide_index=True, column_config={
                    "Adopción": st.column_config.NumberColumn(format="percent"),
                    **{c: st.column_config.NumberColumn(format="localized") for c in esc.columns if c != "Adopción"}})

    st.subheader("Clientes en riesgo si sube la tarifa")
    a, b = st.columns([2, 3], gap="large")
    with a:
        grafico(g.riesgo_tarifario(r.riesgo), key="nino_riesgo")
    with b:
        if alzas:
            elegida = st.segmented_control("Alza", alzas, default=alzas[-1], key="alza", format_func=alza_txt)
            elegida = elegida or alzas[-1]
            quienes = h[h[f"en_riesgo_alza_{elegida}"].astype(str).str.lower() == "true"]
            q = quienes.sort_values(f"prob_mora_alza_{elegida}", ascending=False)
            st.table(pd.DataFrame({"P(mora) hoy": q["prob_mora_alza_0%"].map(pct),
                                   "P(mora) con el alza": q[f"prob_mora_alza_{elegida}"].map(pct),
                                   "ICE": q["ice"].map(num),
                                   "Plan": q["productos"].str.replace(" · ", ", ")}, index=q.index).rename_axis("Hogar"))
            st.caption("En riesgo: P(mora) de al menos el doble de la mora promedio, o una factura nueva más de "
                       f"{pct(config.MARGEN_CAPACIDAD)} por encima de la más alta que ha pagado a tiempo. A los de riesgo "
                       "bajo con riesgo tarifario se les ofrece la billetera energética (pestaña Capa digital).")

# === 4. Portafolio =========================================================================
with pestanas[3]:
    st.subheader("Qué ofrecer y a cuántos")
    st.caption("Productos del portafolio de EPM que se le podrían ofrecer a cada hogar según las señales de su consumo. "
               "Los hogares no los tienen hoy, y los ahorros son estimaciones: abajo están los supuestos.")
    rc = r.recomendaciones
    if rc.empty:
        st.info("No hay recomendaciones.")
    else:
        estilo.cifras([("Recomendaciones", num(len(rc)), None, "hasta 3 por hogar"),
                       ("Ahorro estimado para los clientes", f"${num(rc['cop_cliente_mes'].sum())}", "/mes",
                        "al precio marginal del kWh de cada hogar"),
                       ("Hogares con al menos un producto", num(rc["id_hogar"].nunique()), f"de {n}", None)])
        grafico(g.portafolio(rc), key="portafolio")
        st.markdown("**Quién recibe qué** (1 = primera prioridad)")
        matriz = (rc.assign(producto=rc["nombre"].map(g.corto_producto))
                  .pivot_table(index="id_hogar", columns="producto", values="prioridad", aggfunc="min")
                  .reindex(h.sort_values("ice").index).rename_axis("Hogar"))
        st.dataframe(matriz.map(lambda v: "" if pd.isna(v) else str(int(v))))
        if "financiable_cop" in rc.columns and (rc["financiable_cop"] > 0).any():
            fin = rc[rc["financiable_cop"] > 0]
            st.markdown("**Plan Renueve:** cuánto puede costar el cambio de equipos para que lo pague su propio ahorro "
                        f"en {getattr(config, 'RENUEVE_CUOTAS', 36)} cuotas, sin que le suba la factura")
            st.caption(f"{fin['id_hogar'].nunique()} hogares; mediana ${num(fin['financiable_cop'].median())}. Con una tasa "
                       f"supuesta de {pct(getattr(config, 'RENUEVE_TASA_MENSUAL', 0.015), 1)} mensual. EPM no puede "
                       "financiar electrodomésticos (el Consejo de Estado tumbó el programa Somos en 2023): la cifra dice "
                       "cuánto se paga solo, y la financiación iría con aliados.")

    st.subheader("De dónde sale cada recomendación")
    nombres_producto = {i: g.corto_producto(nm) for i, nm in sintetico.PORTAFOLIO}
    nombres_producto.update({i: g.corto_producto(nm) for i, nm in zip(rc["id_producto"], rc["nombre"])})
    sup = portafolio.supuestos()
    sup["Producto"] = sup["Producto"].map(lambda c: nombres_producto.get(c, c))
    st.table(sup.drop(columns="senal").set_index("Producto"))
    st.markdown(
        "- **Lo que sale de los datos:** las señales de cada hogar (cuánto, cuándo y en qué consume), su riesgo "
        "de mora y si ya tiene paneles (se ve en la energía que inyecta).\n"
        "- **Lo que suponemos:** qué producto atiende cada señal, cuánto ahorra y qué tan probable es que el hogar lo "
        "adopte. El portafolio no trae ahorros ni costos de referencia; se le preguntará a EPM en el foro.\n"
        "- **Lo que no sabemos:** si un hogar ya tiene alguno de los productos (prepago, EPM a tu puerta, un "
        "diagnóstico). Los datos no lo dicen, así que se asume que no.\n"
        "- **En pesos:** el ahorro se valora al precio marginal del kWh de cada hogar (sin subsidio por encima de la "
        "subsistencia).\n"
        "- **Riesgo alto:** primero prepago con crédito y eficiencia. La ruta solar no se le niega: queda como siguiente "
        "paso, cuando lleve unos meses con riesgo bajo.")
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
        "1. **Recarga** al empezar el mes su **meta**: la mediana de su consumo diario en sus meses anteriores por los "
        "días del mes.\n"
        f"2. **Alerta** por la app cuando el saldo le alcanza para {config.DIAS_ALERTA_SALDO} días.\n"
        "3. Si se queda sin saldo, **crédito de energía** para los días que faltan: hasta su meta menos el ahorro "
        "objetivo, y nunca menos que su consumo permanente (la nevera). Se paga en las recargas siguientes: no es un "
        "regalo, para que no convenga recargar poco a propósito.\n"
        "4. Lo que pase del crédito se paga a la **tarifa por un factor**: un supuesto nuestro, inspirado en el "
        "programa transitorio de la CREG (Res. 101 120 de 2026).\n"
        "5. Si el mes siguiente cierra por debajo de la meta, se le **perdona** parte del crédito: el premio por ahorrar.\n"
        "6. La primera vez que se queda sin saldo, **diagnóstico de eficiencia** para ajustar su meta y su recarga.")
    if r.diario is None or r.precio is None:
        st.info("Corre de nuevo el pipeline para simular el prepago con el consumo diario de cada hogar.")
    else:
        en_plan = sorted(h.index[riesgo_alto].tolist())
        opciones_red = {f"Sin cambio de hábitos ({pct(config.REDUCCION_PREPAGO)})": float(config.REDUCCION_PREPAGO),
                        f"Como en Ciudad del Cabo ({pct(REDUCCION_EVIDENCIA)})": float(REDUCCION_EVIDENCIA)}
        eleccion = st.segmented_control(
            "Baja del consumo con prepago", list(opciones_red), default=list(opciones_red)[0], key="reduccion",
            help="Caso base: el hogar no cambia sus hábitos. Escenario: lo que midió el experimento aleatorio de Ciudad "
                 "del Cabo (Jack y Smith, NBER w22895: 13 %; 14 % en la versión publicada de 2020).") or list(opciones_red)[0]
        red = opciones_red[eleccion]
        c = st.columns(4, gap="large")
        rec = c[0].slider("Recarga (fracción de su meta)", 0.5, 1.2, float(config.RECARGA_SOBRE_META), 0.05, format="%.2f",
                          help="Cuánto alcanza a recargar al empezar el mes. Un hogar con dificultades puede no alcanzar su meta.")
        obj = c[1].slider("Ahorro objetivo", 0.0, 0.30, float(config.AHORRO_OBJETIVO), 0.01, format="%.2f",
                          help="El crédito llega hasta la meta menos este porcentaje.")
        fac = c[2].slider("Factor del exceso", 1.0, 2.0, float(config.FACTOR_EXCESO), 0.05, format="%.2f",
                          help="Supuesto nuestro (1,30), inspirado en el programa transitorio de la CREG (Res. 101 120 de 2026).")
        con = c[3].slider("Crédito que se perdona", 0.0, 1.0, float(config.CONDONACION_CREDITO), 0.05, format="%.2f",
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
                estilo.cifras([
                    ("Hogares en el plan", num(tot["hogares"]), None, f"{tot['meses_simulados']} meses simulados"),
                    ("Meses sin saldo antes de fin de mes", pct(tot["pct_meses_sin_saldo"]), None,
                     f"día mediano {num(tot['dia_sin_saldo_mediano'])}" if tot.get("dia_sin_saldo_mediano") else None),
                    ("Crédito por hogar", num(tot["credito_kwh_por_hogar_mes"], 1), "kWh/mes",
                     f"exceso a tarifa × factor: {num(tot['exceso_kwh_por_hogar_mes'], 1)} kWh/mes"),
                    ("Ahorro por hogar", num(tot["ahorro_kwh_por_hogar_mes"], 1), "kWh/mes",
                     "0 en el caso base: no se supone"),
                    ("Costo neto para EPM", f"${num(tot['costo_neto_epm_cop_por_hogar_mes'])}", "/mes",
                     "crédito perdonado menos el recargo del exceso")])

                a, b = st.columns([3, 2], gap="large")
                with a:
                    hogar_p = st.selectbox("Hogar", en_plan, index=en_plan.index(foco) if foco in en_plan else 0, key="hogar_prepago",
                                           format_func=lambda i: f"{i} (P(mora) {pct(h.loc[i, 'prob_mora'])})")
                    meses_h = sim[sim["id_hogar"] == hogar_p]
                    if meses_h.empty:
                        st.info("Este hogar no tiene historia suficiente para calcular su meta.")
                    else:
                        sin_saldo = meses_h[meses_h["dia_sin_saldo"].notna()]
                        por_defecto = (sin_saldo if len(sin_saldo) else meses_h)["mes"].iloc[-1]
                        lista_meses = meses_h["mes"].tolist()
                        mes_p = st.selectbox("Mes", lista_meses, index=lista_meses.index(por_defecto), key="mes_prepago",
                                             format_func=lambda m: m + (", se queda sin saldo" if m in set(sin_saldo["mes"]) else ""))
                        fila = meses_h[meses_h["mes"] == mes_p].iloc[0]
                        dmes = r.diario[(r.diario["id_hogar"] == hogar_p)
                                        & (r.diario["fecha"].dt.to_period("M").astype(str) == mes_p)].sort_values("fecha")
                        grafico(g.mes_prepago(dmes["kwh"].to_numpy() * (1 - red), fila, obj), key="mes_prepago_graf")
                        texto = (f"Meta de {num(fila['meta_kwh_dia'], 1)} kWh/día. Recargó {num(fila['recarga_kwh'])} kWh "
                                 f"y consumió {num(fila['consumo_kwh'])} kWh")
                        if pd.notna(fila["dia_sin_saldo"]):
                            texto += (f". Se quedó sin saldo el día {int(fila['dia_sin_saldo'])}: crédito de "
                                      f"{num(fila['credito_kwh'], 1)} kWh (${num(fila['credito_cop'])}) y exceso de "
                                      f"{num(fila['exceso_kwh'], 1)} kWh")
                        st.caption(texto + ".")
                with b:
                    st.markdown("**¿Y si no alcanza a recargar toda su meta?**")
                    niveles = [round(x, 2) for x in np.arange(0.6, 1.21, 0.05)]
                    sens = pd.DataFrame([{"recarga": nv, **prepago.totales(simular_prepago(r, clave, tuple(en_plan), red, nv, obj, fac, con))}
                                         for nv in niveles])
                    grafico(g.linea(sens["recarga"], sens["pct_meses_sin_saldo"], "Recarga (fracción de su meta)",
                                    "Meses sin saldo", marca_x=rec, porcentaje_y=True), key="sens_recarga")
                    st.caption("Si recarga su meta completa, el crédito casi no se usa: existe para los meses en que no "
                               "alcanza a recargar, que es el caso que de verdad lo pone a prueba.")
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
                           "CONDONACION_CREDITO). Fuentes: Jack y Smith, \"Charging Ahead\" (NBER w22895; AEJ: Applied, "
                           "2020). El factor del exceso se inspira en el programa transitorio de incentivos de la CREG "
                           "(Res. 101 120 de 2026, cuyo arranque se suspendió y se reprogramó): no es una norma del prepago.")

# === 6. Capa digital =======================================================================
with pestanas[5]:
    st.subheader("Una mecánica, tres intensidades")
    st.markdown("La misma meta (su consumo de siempre: la mediana de sus meses anteriores), una alerta antes de "
                "pasarse y un premio por cerrar por debajo. Cambia a quién le llega y cuánto se compromete el hogar.")
    capas_ok = r.capas is not None and r.seguimiento is not None
    elegibles = int(r.capas["billetera_elegible"].astype(str).str.lower().eq("true").sum()) if r.capas is not None else None
    estilo.lista([
        {"orden": 1, "titulo": "Coach hídrico", "datos": f"{n} hogares",
         "texto": "A todos, sin pedirlo. Semáforo de embalses, comparación con hogares parecidos y alerta a mitad de "
                  "mes. Efecto supuesto: 2 % del consumo (promedio de los reportes de Opower, Allcott 2011)."},
        {"orden": 2, "titulo": "Billetera energética", "datos": "—" if elegibles is None else f"{elegibles} hogares",
         "texto": "Para quien pide control: riesgo de mora bajo y estrato medio. Presupuesto en pesos con alertas al "
                  "50, 80 y 100 %. No suponemos ahorro: su valor es que un alza de tarifa no llegue por sorpresa."},
        {"orden": 3, "titulo": "Prepago con crédito", "datos": f"{int(riesgo_alto.sum())} hogares",
         "texto": f"Para el riesgo alto (P(mora) de {pct(config.UMBRAL_RIESGO_PRODUCTO)} o más): recarga su meta, "
                  "alerta, crédito de energía y premio. Detalle en la pestaña Prepago."},
    ])
    if not capas_ok:
        st.info("Corre de nuevo el pipeline para ver el coach hídrico y la billetera energética.")
    else:
        co = r.resumen.get("coach", {})
        st.markdown("#### Semáforo de embalses")
        a, b = st.columns([2, 3], gap="large")
        with a:
            nivel = st.slider("Volumen útil de los embalses", 10, 100, 55, 1, format="%d %%", key="embalse",
                              help="XM publica el volumen útil del sistema cada día. Los cortes del color son nuestros "
                                   "(config.SEMAFORO_EMBALSE).")
        nivel = nivel / 100
        color = coach.semaforo_embalse(nivel)
        mensajes = {"verde": ("Embalses bien", "Mes normal: el coach solo compara con hogares parecidos."),
                    "amarillo": ("Embalses bajando", "Mes de cuidado: alerta a mitad de mes a quien va a pasarse de su meta."),
                    "rojo": ("Escasez", "Mes de ahorro: alerta a todos y premio doble por cerrar por debajo de la meta.")}
        titulo_c, texto_c = mensajes[color]
        with b:
            st.html(f"<p style='font-size:1.15rem'>{estilo.estado(color, titulo_c)}</p>"
                    f"<p class='lapiz'>{html.escape(texto_c)} Cortes: verde desde {pct(config.SEMAFORO_EMBALSE['verde'])}, "
                    f"amarillo desde {pct(config.SEMAFORO_EMBALSE['amarillo'])}.</p>")

        al = co.get("alerta_mitad_de_mes", {})
        st.markdown(f"#### Alerta a mitad de mes (día {co.get('dia_alerta', config.COACH_DIA_ALERTA)})")
        if al.get("meses"):
            estilo.cifras([
                ("Acierta si el mes cierra por encima de la meta", pct(al.get("acierto")), None,
                 f"sin alerta (decir siempre lo mismo): {pct(al.get('acierto_sin_alerta'))}"),
                ("Avisa a tiempo", pct(al.get("avisa_a_tiempo")), None, "de los meses que se pasaron"),
                ("Falsas alarmas", pct(al.get("falsas_alarmas")), None, "de las alertas que dio"),
                ("Meses con premio", pct(al.get("pct_meses_con_premio")), None,
                 f"cierran {pct(config.AHORRO_OBJETIVO)} por debajo de su meta"),
            ])
            st.caption(f"{num(al['meses'])} meses de hogar. El acierto va siempre junto al de no alertar: con "
                       f"{pct(al.get('pct_meses_que_se_pasan'))} de meses que se pasan, decir siempre lo mismo ya acierta "
                       f"{pct(al.get('acierto_sin_alerta'))}.")
        grafico(g.semaforo_meses(r.seguimiento), key="semaforo_meses")

        st.markdown("#### Comparación con hogares parecidos")
        a, b = st.columns([3, 2], gap="large")
        with a:
            grafico(g.vecinos(r.capas, foco), key="vecinos")
        with b:
            if foco in r.capas.index:
                st.markdown(f"**Lo que le diría el coach al hogar {foco}**")
                st.html(f"<p class='lapiz'>{html.escape(str(r.capas.loc[foco, 'coach_texto']))}</p>")
            if co.get("pct_hogares_sobre_eficientes") is not None:
                st.caption(f"{pct(co['pct_hogares_sobre_eficientes'])} de los hogares consume más que sus eficientes "
                           "parecidos (el 20 % que menos consume en su grupo). En los reportes de Opower, el efecto fue "
                           "mayor en los que más consumen (6,3 % en el decil más alto, 0,3 % en el más bajo).")

        st.markdown("#### Billetera energética")
        if elegibles:
            bi = r.capas[r.capas["billetera_elegible"].astype(str).str.lower() == "true"]
            seg = r.seguimiento[r.seguimiento["id_hogar"].isin(bi.index)]
            dias_cruce = {f"{a}": seg[f"dia_{a}"].median() for a in (50, 80, 100) if f"dia_{a}" in seg}
            estilo.cifras([("Hogares a los que se ofrece", num(len(bi)), f"de {n}", "riesgo bajo y estrato medio")]
                          + [(f"Día mediano en que llega al {k} %", num(v), None, "de su presupuesto")
                             for k, v in dias_cruce.items() if pd.notna(v)])
            st.table(pd.DataFrame({
                "Su factura con un alza de 20 %": bi["billetera_alza_cop_mes"].map(lambda x: f"+${num(x)}/mes"),
                "Meses en que se pasa de su meta": bi["billetera_pct_meses_se_pasa"].map(pct),
                "Día en que llega al 80 %": bi["billetera_dia_80_mediano"].map(num)}, index=bi.index).rename_axis("Hogar"))
            if foco in bi.index:
                st.caption(f"Lo que le diría la billetera al hogar {foco}: {bi.loc[foco, 'billetera_texto']}")
        else:
            st.caption("Ningún hogar cumple hoy las condiciones de la billetera.")

        sup_capas = datos._csv(carpeta, "supuestos_capas.csv")
        if sup_capas is not None:
            with st.expander("Supuestos de la capa digital"):
                st.table(sup_capas.drop(columns="codigo", errors="ignore").set_index("Propuesta"))

# === 7. ICE ================================================================================
with pestanas[6]:
    st.subheader("Tabla del ICE")
    a, b = st.columns([3, 2], gap="large")
    with a:
        st.caption("Cada fila es un hogar, del mejor (arriba) al de más oportunidad. Las celdas oscuras son donde está "
                   "la mejora.")
        grafico(g.mapa_ice(h, r.subindices, foco), key="mapa_ice")
    with b:
        st.markdown("**Cuánto pesa cada subíndice**")
        pesos = r.pesos.set_index("nombre")["peso"]
        grafico(g.barras_h(pesos * 100, ".0f", " %", "Peso en el ICE", rango=[0, float(pesos.max()) * 130]), key="pesos")
        st.caption(f"Las palancas de energía pesan según los kWh recuperables en la muestra; la salud de pago pesa "
                   f"{pct(config.PESO_FINANCIERO)} fijo.")
        tau = r.resumen.get("ice", {}).get("kendall_tau_minimo_sensibilidad")
        if tau is not None:
            estilo.cifras([(f"Estabilidad del orden con pesos ±{pct(config.SENSIBILIDAD_PESOS)}", num(tau, 3), None,
                            "tau de Kendall mínimo; 1 = el orden no cambia")])
        anclas = pd.DataFrame([{"Subíndice": NOMBRES[k], "100 (bien)": v[0], "0 (mal)": v[1]} for k, v in config.ANCLAS.items()])
        with st.expander("Umbrales fijos de cada subíndice"):
            st.dataframe(anclas, hide_index=True)
            st.caption("Fijos, no comparando con los otros hogares: el ICE de un hogar no cambia cuando entra otro.")
    ver_tabla(h[["posicion", "ice", "segmento", *r.subindices]].sort_values("posicion"), "Ver la tabla del ICE")

# === 8. Exploración ========================================================================
with pestanas[7]:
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
            texto = (f"{num(p.get('muestras', 0))} semanas agrupadas en {p.get('k')} tipos, silueta {num(p.get('silueta', 0), 2)} "
                     f"y estabilidad {num(p.get('estabilidad_ari', 0), 2)} (1 = los mismos grupos con otra muestra)")
            if p.get("estabilidad_ari", 1) < 0.8:
                st.warning(f"{texto}. Estabilidad baja: los tipos cambian con otra muestra; no conviene decidir con ellos.")
            else:
                st.caption(texto + ".")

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

# === 9. Rigor y supuestos ==================================================================
with pestanas[8]:
    pago = r.resumen.get("pago", {})
    arg = pago.get("argumento", {})
    st.subheader(f"Por qué mora es más de {arg.get('mora_mas_de_dias')} días y riesgo alto desde "
                 f"{pct(arg.get('corte_riesgo_alto'))}" if arg else "Salud de pago: ¿el modelo le gana a una regla simple?")
    if arg:
        dias_venc = arg.get("dias_emision_a_vencimiento")
        st.markdown(
            f"Mora = factura con **más de {arg.get('mora_mas_de_dias')} días** de atraso: separa a quien paga unos días "
            "tarde por costumbre de quien se atrasa de verdad. Riesgo alto = **P(mora) de "
            f"{pct(arg.get('corte_riesgo_alto'))} o más**. Así le va a ese corte con facturas que el modelo no vio:")
        filas = []
        for clave, nombre in (("meses_posteriores", "Meses posteriores"), ("hogares_nuevos", "Hogares que el modelo no vio")):
            v = arg.get(clave)
            if not v or not v.get("corte"):
                continue
            c_, cr = v["corte"], v.get("contra_regla") or {}
            texto = (f"Marca el {pct(c_.get('pct_marcadas'))} de las facturas y ahí está el "
                     f"{pct(c_.get('exhaustividad'))} de la mora (IC 95 %: {pct(c_.get('ic95_exh_bajo'))} a "
                     f"{pct(c_.get('ic95_exh_alto'))}, con {c_.get('facturas_en_mora')} facturas en mora): "
                     f"{num(c_.get('veces_azar'), 1)} veces lo que atraparía marcar al azar.")
            extras = []
            if cr:
                extras.append(html.escape(
                    f"Marcando las mismas {cr.get('facturas_marcadas')} facturas que la regla simple (repetir lo último "
                    f"que se sabía), el modelo atrapa {pct(cr.get('modelo_exhaustividad'))} de la mora y la regla "
                    f"{pct(cr.get('regla_exhaustividad'))}."))
            filas.append({"titulo": nombre, "datos": f"{pct(c_.get('exhaustividad'))} de la mora", "texto": texto,
                          "extras": extras})
        estilo.lista(filas, numerada=False)
        if dias_venc:
            st.caption(f"Anticipación: se marca el día de la emisión. Entre la emisión y el vencimiento hay {num(dias_venc)} "
                       f"días (mediana), así que la alerta llega unos {num(dias_venc + arg.get('mora_mas_de_dias', 15))} días "
                       "antes de que la factura pase a mora. Con 22 hogares los intervalos son anchos: se dice "
                       "\"alrededor de\", y se revisa con la respuesta del foro.")

    st.markdown("#### ¿El modelo le gana a la regla simple, con cada definición de mora?")
    st.caption("Regla simple: repetir el último resultado que se conocía al emitir la factura. Validación con meses posteriores "
               "y con hogares que el modelo no vio. Se muestran las cuatro definiciones para que se vea que el resultado aguanta.")
    fig = g.auc_por_umbral(pago.get("por_umbral", []))
    if fig is not None:
        grafico(fig, key="auc")
    a, b = st.columns(2, gap="large")
    with a:
        if pago.get("coeficientes"):
            st.markdown("**Qué empuja la P(mora)** (coeficientes estandarizados)")
            coef = pd.Series(pago["coeficientes"]).rename(lambda k: modelo_pago.NOMBRES.get(k, k))
            grafico(g.barras_signo(coef, "Coeficiente", "Sube la mora", "Baja la mora"), key="coef")
    with b:
        t = pago.get("meses_posteriores", {})
        items = []
        if t:
            items.append(("AUC en meses posteriores", num(t["modelo"]["auc"], 2), None,
                          f"{num(t['modelo']['auc'] - t['regla_simple']['auc'], 2)} sobre la regla simple"))
            items.append(("AUC-PR", num(t["modelo"]["auc_pr"], 2), None,
                          f"mora promedio {pct(pago.get('prevalencia_mora'))}"))
        items.append(("Facturas para entrenar", num(pago.get("facturas", 0)), None, f"de {pago.get('hogares', '¿?')} hogares"))
        estilo.cifras(items)

    st.subheader("Calidad de los datos")
    lim, conc = r.calidad.get("limpieza", {}), r.calidad.get("conciliacion", {})
    cob = cal.get("cobertura_del_periodo", {})
    coh = r.resumen.get("usos_coherencia", {})
    estilo.cifras([
        ("Horas medidas válidas", num(lim.get("filas_limpias", 0)), None,
         f"de {num(lim.get('filas_entrada', 0))}; {num(lim.get('duplicados', 0))} duplicadas"),
        ("Cobertura del periodo", pct(cob.get("mediana")), None, f"mediana por hogar; mínima {pct(cob.get('min'))}"),
        ("Error medidor contra factura", pct(conc.get("error_mediano"), 1), None,
         f"mediana de {num(conc.get('meses_comparados', 0))} meses; p90 {pct(conc.get('error_p90'), 1)}"),
        ("Los usos suman el total", "Sí" if coh.get("componentes_negativos", 1) == 0 else "No", None,
         f"diferencia máxima {num(coh.get('max_diferencia_kwh'), 2)} kWh"),
    ])
    if r.detectores is not None:
        st.markdown("**Detectores de señales contra la verdad conocida** (solo en datos sintéticos)")
        st.dataframe(r.detectores.rename(columns={
            "detector": "Detector", "verdaderos": "Hogares que lo tienen", "acertados": "Acertados",
            "falsos_positivos": "Falsos positivos", "perdidos": "Perdidos", "precision": "Precisión",
            "exhaustividad": "Exhaustividad"}), hide_index=True)

    st.subheader("Supuestos por confirmar")
    supuestos = pd.DataFrame([
        ("Hora pico", f"{min(config.HORAS_PUNTA)}:00 a {max(config.HORAS_PUNTA) + 1}:00", "Confirmar con EPM"),
        ("Mora", f"más de {config.MORA_DIAS_UMBRAL} días de atraso", "Decidido (1 dic); se revisa con la respuesta del foro"),
        ("Corte de riesgo alto", f"P(mora) de {pct(config.UMBRAL_RIESGO_PRODUCTO)} o más", "Decidido (1 dic)"),
        ("Consumo de subsistencia", f"{config.CONSUMO_SUBSISTENCIA_KWH} kWh/mes", "Municipios a 1.000 msnm o más"),
        ("Duración del episodio de El Niño", f"{config.MESES_EPISODIO} meses", "Supuesto"),
        ("Base para escalar", r.resumen.get("nino", {}).get("base", ""), "Pedir a EPM"),
        ("Valor de 1 kW menos en punta", f"${num(config.VALOR_KW_PUNTA_COP_MES)}/mes", "Supuesto del puntaje del portafolio"),
        ("Caída y eficiencia de la central", f"{num(config.CAIDA_M)} m, {num(config.EFICIENCIA_TURBINA, 2)}", "Central de referencia"),
        ("Peso de la salud de pago en el ICE", pct(config.PESO_FINANCIERO), "Decisión del equipo"),
        ("Ahorro de cada producto", "ver la pestaña Portafolio", "Pedir cifras de referencia a EPM (foro)"),
        ("Baja del consumo con prepago", f"{pct(config.REDUCCION_PREPAGO)} (caso base); {pct(REDUCCION_EVIDENCIA)} como escenario",
         "Jack y Smith, Ciudad del Cabo"),
        ("Factor del exceso en prepago", num(config.FACTOR_EXCESO, 2), "Supuesto, inspirado en la CREG 101 120 de 2026"),
        ("Efecto del coach hídrico", pct(getattr(config, "EFECTO_COACH", 0.02)), "Opower (Allcott 2011)"),
        ("Productos que el hogar ya tiene", "se asume que ninguno", "No vienen en los datos"),
    ], columns=["Supuesto", "Valor", "Estado"])
    st.table(supuestos.set_index("Supuesto"))
    st.caption("Todos viven en ice/config.py: si EPM responde en el foro, se cambian ahí y se corre de nuevo el pipeline.")
