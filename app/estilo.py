"""El look del tablero: un plano del embalse (cianotipo). Tinta de fondo, tiza para el texto y ámbar
para la acción. Los colores también están en .streamlit/config.toml (tema) y en app/graficos.py.

Reglas (las mismas en todas las pestañas):
- El fondo es el agua. Lo que solo se lee va sobre el plano, sin caja: separado con aire y líneas finas.
  La caja es para lo que se toca (controles, tablas).
- Tiza para el texto principal; lápiz (gris azulado) para el secundario. La jerarquía sale del
  tamaño y el peso, no de la opacidad.
- Ámbar = la acción: lo que se le ofrece al hogar, la decisión, el hogar en foco. Solo una cosa
  por vista.
- Semáforo (verde, amarillo, rojo) solo para estados (embalse, riesgo), y siempre con su palabra:
  nunca el color solo.
- Las cifras-dato van en mono (.num). Una cifra en mitad de una frase, no.
"""
from __future__ import annotations

import html

import streamlit as st

TINTA = "#042240"        # el plano: fondo
SUPERFICIE = "#0B3660"   # lo que se apoya encima
LINEA = "#165489"        # línea de plano
TIZA = "#F2EDE1"         # texto
LAPIZ = "#A9BACE"        # texto secundario
AZUL = "#59A6F4"         # lo medido, los enlaces
AMBAR = "#FFB454"        # la acción
VERDE, AMARILLO, ROJO = "#4FD78F", "#F5B53D", "#F28579"   # semáforo
MONO = '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace'
TITULAR = '"Space Grotesk", "Plus Jakarta Sans", system-ui, sans-serif'

CSS = f"""
<style>
@import url("https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&family=Plus+Jakarta+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap");
[data-testid="stDecoration"] {{ display: none; }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stMainBlockContainer"] {{ padding-top: 2.75rem; max-width: 1360px; }}
h1, h2, h3, h4 {{ letter-spacing: -0.015em; }}
h1 {{ font-size: 2.35rem !important; }}
[data-testid="stMetricValue"] {{ font-family: {MONO}; font-variant-numeric: tabular-nums; font-size: 1.65rem; }}
[data-testid="stMetricLabel"] p {{ color: {LAPIZ}; }}
[data-baseweb="tab-list"] {{ gap: 1.4rem; }}
[data-baseweb="tab"] p {{ font-size: 0.95rem; }}
.num {{ font-family: {MONO}; font-variant-numeric: tabular-nums; }}
.lapiz {{ color: {LAPIZ}; }}

/* Cifras de una vista: rótulo, valor en mono y nota. Sin cajas: se apoyan en el plano. */
.cifras {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 1.1rem 2.25rem;
          margin: 0.4rem 0 1.4rem; }}
.cifra .rotulo {{ color: {LAPIZ}; font-size: 0.86rem; line-height: 1.3; }}
.cifra .valor {{ font-family: {MONO}; font-variant-numeric: tabular-nums; font-size: 1.55rem; color: {TIZA};
                line-height: 1.25; margin-top: 0.15rem; }}
.cifra .valor small {{ font-family: "Plus Jakarta Sans", system-ui, sans-serif; font-size: 0.88rem; color: {LAPIZ};
                      margin-left: 0.3rem; }}
.cifra .nota {{ color: {LAPIZ}; font-size: 0.8rem; margin-top: 0.15rem; }}

/* Lista agrupada: filas separadas por líneas finas, en un solo bloque. */
.lista {{ border-top: 1px solid {LINEA}; margin: 0.25rem 0 1rem; }}
.lista .fila {{ display: grid; grid-template-columns: 2rem minmax(0, 1fr) auto; gap: 0.2rem 1.25rem;
               padding: 0.85rem 0; border-bottom: 1px solid {LINEA}; }}
.lista .orden {{ font-family: {MONO}; color: {LAPIZ}; padding-top: 0.05rem; }}
.lista .fila.accion .orden {{ color: {AMBAR}; }}
.lista .titulo {{ font-weight: 600; color: {TIZA}; }}
.lista .datos {{ font-family: inherit; font-variant-numeric: tabular-nums; text-align: right; color: {TIZA};
                white-space: nowrap; font-size: 0.92rem; }}
.lista .texto {{ grid-column: 2 / 4; color: {LAPIZ}; font-size: 0.92rem; line-height: 1.5; }}
.lista .extra {{ grid-column: 2 / 4; color: {TIZA}; font-size: 0.92rem; line-height: 1.5; }}
.lista .ids {{ grid-column: 2 / 4; font-family: {MONO}; color: {LAPIZ}; font-size: 0.8rem; }}
.lista.sin-orden .fila {{ grid-template-columns: minmax(0, 1fr) auto; }}
.lista.sin-orden .fila.accion .titulo {{ color: {AMBAR}; }}
.lista.sin-orden .texto, .lista.sin-orden .extra, .lista.sin-orden .ids {{ grid-column: 1 / 3; }}
@media (max-width: 640px) {{
  .lista .fila {{ grid-template-columns: 1.6rem minmax(0, 1fr); }}
  .lista.sin-orden .fila {{ grid-template-columns: minmax(0, 1fr); }}
  .lista.sin-orden .datos, .lista.sin-orden .texto, .lista.sin-orden .extra, .lista.sin-orden .ids {{ grid-column: 1; }}
  .lista .datos {{ grid-column: 2; text-align: left; white-space: normal; }}
  .lista .texto, .lista .extra, .lista .ids {{ grid-column: 2; }}
}}

/* Estado: punto y palabra (el color nunca va solo). */
.estado {{ display: inline-flex; align-items: center; gap: 0.45rem; font-weight: 600; }}
.estado::before {{ content: ""; width: 0.62rem; height: 0.62rem; border-radius: 999px; background: currentColor;
                  flex: none; }}
.estado.verde {{ color: {VERDE}; }} .estado.amarillo {{ color: {AMARILLO}; }} .estado.rojo {{ color: {ROJO}; }}
.estado.neutro {{ color: {LAPIZ}; }}

/* El titular de una vista: la cifra que importa dentro de su frase. */
.titular {{ font-family: {TITULAR}; color: {TIZA}; font-size: 1.3rem; line-height: 1.3; margin: 0.6rem 0 1rem; }}
.titular .num {{ font-size: 2.7rem; font-weight: 500; margin-right: 0.35rem; letter-spacing: -0.02em; }}
.titular .lapiz {{ font-family: "Plus Jakarta Sans", system-ui, sans-serif; font-weight: 400; font-size: 1rem;
                   margin-top: 0.2rem; }}
.aviso {{ color: {LAPIZ}; font-size: 0.92rem; margin: 0.1rem 0 1rem; }}
.aviso b {{ color: {AMARILLO}; font-weight: 600; }}
.cota {{ font-family: {MONO}; color: {AMBAR}; font-size: 0.78rem; letter-spacing: 0.04em; }}
</style>
"""


def aplicar() -> None:
    st.html(CSS)


def _e(x) -> str:
    return html.escape(str(x))


def cifras(items: list[tuple]) -> None:
    """Fila de cifras sin cajas. Cada item: (rótulo, valor[, unidad[, nota]])."""
    partes = []
    for item in items:
        rotulo, valor, unidad, nota = (list(item) + [None, None])[:4]
        u = f"<small>{_e(unidad)}</small>" if unidad else ""
        n = f"<div class='nota'>{_e(nota)}</div>" if nota else ""
        partes.append(f"<div class='cifra'><div class='rotulo'>{_e(rotulo)}</div>"
                      f"<div class='valor'>{_e(valor)}{u}</div>{n}</div>")
    st.html(f"<div class='cifras'>{''.join(partes)}</div>")


def lista(filas: list[dict], numerada: bool = True) -> None:
    """Lista agrupada: orden, título, datos a la derecha y texto debajo. 'accion': la fila en ámbar.
    'texto' e 'ids' se escapan; 'extras' (lista) y 'datos_html' ya vienen armados en HTML."""
    partes = []
    for f in filas:
        clase = "fila accion" if f.get("accion") else "fila"
        bloques = [f"<div class='orden'>{_e(f.get('orden', ''))}</div>"] if numerada else []
        bloques += [f"<div class='titulo'>{_e(f['titulo'])}</div>",
                   f"<div class='datos'>{f.get('datos_html', _e(f.get('datos', '')))}</div>"]
        if f.get("texto"):
            bloques.append(f"<div class='texto'>{_e(f['texto'])}</div>")
        for extra in f.get("extras", []):
            bloques.append(f"<div class='extra'>{extra}</div>")
        if f.get("ids"):
            bloques.append(f"<div class='ids'>{_e(f['ids'])}</div>")
        partes.append(f"<div class='{clase}'>{''.join(bloques)}</div>")
    st.html(f"<div class='lista{'' if numerada else ' sin-orden'}'>{''.join(partes)}</div>")


def estado(nivel: str, texto: str) -> str:
    """HTML de un estado del semáforo: nivel = verde | amarillo | rojo | neutro."""
    return f"<span class='estado {nivel}'>{_e(texto)}</span>"


def titular(cifra: str, frase: str, detalle: str = "") -> None:
    d = f"<div class='lapiz'>{_e(detalle)}</div>" if detalle else ""
    st.html(f"<div class='titular'><span class='num'>{_e(cifra)}</span>{_e(frase)}{d}</div>")


def aviso(negrita: str, texto: str) -> None:
    st.html(f"<div class='aviso'><b>{_e(negrita)}</b> {_e(texto)}</div>")
