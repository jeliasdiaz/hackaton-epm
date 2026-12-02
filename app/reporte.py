"""Reporte para "Documentos adicionales" de la entrega: un HTML autocontenido que se imprime a PDF.

Uso (desde la raíz del repo):
    uv run python -m app.reporte --resultados salidas/real        # escribe salidas/real/reporte.html
    uv run python -m app.reporte --resultados salidas/sintetico

Luego se abre en el navegador y se imprime a PDF (Ctrl+P → Guardar como PDF). Lleva:
la tabla del ICE, El Niño por capas, clientes en riesgo, el argumento de la mora, una ficha por hogar
y los supuestos. Lee solo lo que escribe el pipeline. Con datos reales, el HTML se queda en salidas/real
(fuera de git) y va solo al formulario de la entrega, nunca al repositorio.

Es de fondo claro a propósito: se imprime. Usa la misma tinta y el mismo ámbar del tablero.
"""
from __future__ import annotations

import argparse
import html
from datetime import date
from pathlib import Path

import pandas as pd

from app import datos
from app.graficos import corto_producto
from ice import config, indice, portafolio

TINTA, LAPIZ, LINEA, AZUL, AMBAR = "#042240", "#4A5D73", "#D5DEE8", "#3085DC", "#C77A1E"
VERDE, AMARILLO, ROJO = "#2E9E62", "#C99317", "#D64A3F"


def _e(x) -> str:
    return html.escape("" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x))


def _num(x, dec: int = 0) -> str:
    if x is None or pd.isna(x):
        return "—"
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(x, dec: int = 0) -> str:
    return "—" if x is None or pd.isna(x) else f"{_num(100 * x, dec)} %"


def _tabla(df: pd.DataFrame, clase: str = "") -> str:
    cab = "".join(f"<th>{_e(c)}</th>" for c in df.columns)
    filas = "".join("<tr>" + "".join(f"<td>{v if str(v).startswith('<') else _e(v)}</td>" for v in fila) + "</tr>"
                    for fila in df.itertuples(index=False))
    return f"<table class='{clase}'><thead><tr>{cab}</tr></thead><tbody>{filas}</tbody></table>"


def _barra(valor: float, maximo: float = 100, color: str = AZUL) -> str:
    ancho = 0 if pd.isna(valor) or maximo <= 0 else max(0.0, min(100.0, 100 * valor / maximo))
    return (f"<span class='barra'><span style='width:{ancho:.1f}%;background:{color}'></span></span>"
            f"<span class='num'>{_num(valor)}</span>")


def _riesgo(p: float) -> str:
    alto = p >= config.UMBRAL_RIESGO_PRODUCTO
    return f"<span class='estado' style='color:{ROJO if alto else VERDE}'>● {'alto' if alto else 'bajo'}</span>"


def _resumen(r: datos.Resultados) -> str:
    h, rs = r.hogares, r.resumen
    esc = r.escenarios.set_index("adopcion")
    ref = 0.15 if 0.15 in esc.index else esc.index[len(esc) // 2]
    e = esc.loc[ref]
    riesgo = r.riesgo.set_index("alza_tarifa")
    alza = max(riesgo.index)
    cifras = [
        ("ICE mediano", f"{_num(h['ice'].median())} de 100", "0 a 100, con umbrales fijos"),
        (f"MW menos en la hora pico", _num(e["mw_evitados_punta"], 2), f"si adopta el {_pct(ref)} · {_e(rs['nino']['base'])}"),
        ("Agua que se queda en el embalse", f"{_num(e['agua_m3'] / 1e6, 2)} millones de m³",
         f"{_num(e['gwh_ahorrados'], 2)} GWh en {config.MESES_EPISODIO} meses"),
        (f"En riesgo si la tarifa sube {_pct(alza)}", f"{int(riesgo.loc[alza, 'hogares_en_riesgo'])} de {len(h)}",
         f"hoy: {int(riesgo.loc[0.0, 'hogares_en_riesgo'])}" if 0.0 in riesgo.index else ""),
    ]
    return "<div class='cifras'>" + "".join(
        f"<div><p class='rotulo'>{_e(a)}</p><p class='cifra num'>{_e(b)}</p><p class='nota'>{c}</p></div>"
        for a, b, c in cifras) + "</div>"


def _tabla_ice(r: datos.Resultados) -> str:
    h = r.hogares.sort_values("ice", ascending=False)
    nombres = indice.NOMBRES
    filas = pd.DataFrame({
        "Hogar": h.index,
        "ICE": [_barra(v, 100, AMBAR) for v in h["ice"]],
        **{nombres.get(s, s): [_num(v) for v in h[s]] for s in r.subindices},
        "Riesgo de mora": [_riesgo(p) for p in h["prob_mora"]],
        "kWh/mes": [_num(v) for v in h["kwh_mes"]],
        "Plan": [_e(" · ".join(corto_producto(x) for x in str(p).split(" · ") if x)) for p in h["productos"]],
    })
    pesos = " · ".join(f"{_e(row.nombre)} {_pct(row.peso)}" for row in r.pesos.itertuples())
    return _tabla(filas, "ice") + f"<p class='nota'>Pesos: {pesos}. Cada subíndice va de 0 (mal) a 100 (bien) con umbrales fijos.</p>"


def _nino(r: datos.Resultados) -> str:
    partes = [_tabla(r.escenarios.assign(
        adopcion=lambda d: d["adopcion"].map(_pct), hogares_que_adoptan=lambda d: d["hogares_que_adoptan"].map(_num),
        mw_evitados_punta=lambda d: d["mw_evitados_punta"].map(lambda x: _num(x, 2)),
        gwh_ahorrados=lambda d: d["gwh_ahorrados"].map(lambda x: _num(x, 2)),
        agua_m3=lambda d: d["agua_m3"].map(_num), piscinas_olimpicas=lambda d: d["piscinas_olimpicas"].map(_num),
    ).rename(columns={"adopcion": "Adopción", "hogares_que_adoptan": "Hogares que adoptan",
                      "mw_evitados_punta": "MW en punta", "gwh_ahorrados": "GWh", "agua_m3": "Agua (m³)",
                      "piscinas_olimpicas": "Piscinas olímpicas"}))]
    if r.variantes is not None:
        v = r.variantes
        for col, titulo, dec in (("mw_evitados_punta", "MW menos en la hora pico", 2), ("gwh_ahorrados", "GWh ahorrados", 2)):
            t = v.pivot_table(index="variante", columns="adopcion", values=col)
            t = t.reindex([x for x in ("Plan por hogar", "+ Coach hídrico para todos", "+ Efecto del prepago") if x in t.index])
            t.columns = [f"Adopción {_pct(a)}" for a in t.columns]
            t = t.map(lambda x: _num(x, dec)).reset_index().rename(columns={"variante": f"Capas: {titulo}"})
            partes.append(_tabla(t))
        partes.append("<p class='nota'>Cada capa se aplica sobre lo que deja la anterior: el mismo kWh no se cuenta dos "
                      "veces. La cifra conservadora es la del plan por hogar. El coach (2 %) sale de los reportes de "
                      "Opower (Allcott, 2011) y le llega a todos; el efecto del prepago (~13 %), del experimento de Ciudad "
                      "del Cabo (Jack y Smith, 2020), en los hogares de riesgo alto que lo adoptan.</p>")
    riesgo = r.riesgo.assign(alza_tarifa=lambda d: d["alza_tarifa"].map(lambda a: "Sin alza" if a == 0 else f"+{_pct(a)}"),
                             pct_hogares=lambda d: d["pct_hogares"].map(_pct))
    partes.append("<h3>Clientes en riesgo si sube la tarifa</h3>" + _tabla(riesgo.rename(columns={
        "alza_tarifa": "Alza", "hogares_en_riesgo": "Hogares en riesgo", "pct_hogares": "% de hogares"})))
    return "".join(partes)


def _argumento(r: datos.Resultados) -> str:
    a = r.resumen.get("pago", {}).get("argumento", {})
    if not a:
        return "<p class='nota'>Corre de nuevo el pipeline para incluir el argumento.</p>"
    filas = []
    for prueba, nombre in (("meses_posteriores", "Meses posteriores"), ("hogares_nuevos", "Hogares que el modelo no vio")):
        x = a.get(prueba) or {}
        c, cr = x.get("corte"), x.get("contra_regla") or {}
        if not c:
            continue
        filas.append({"Validación": nombre, "Facturas marcadas": _pct(c["pct_marcadas"]),
                      "Mora atrapada": _pct(c["exhaustividad"]),
                      "IC 95 %": f"{_pct(c.get('ic95_exh_bajo'))} a {_pct(c.get('ic95_exh_alto'))}",
                      "Veces el azar": _num(c.get("veces_azar"), 2),
                      "Regla simple: marca / atrapa": f"{_pct(cr.get('pct_marcadas'))} / {_pct(cr.get('regla_exhaustividad'))}",
                      "Modelo marcando las mismas": _pct(cr.get("modelo_exhaustividad"))})
    d = a.get("dias_emision_a_vencimiento")
    anticipa = (f"Se marca el día de la emisión: el vencimiento llega {_num(d)} días después (mediana) y la mora, "
                f"{a['mora_mas_de_dias']} días más tarde.") if d is not None else ""
    return (f"<p>Mora = factura con más de <b>{a['mora_mas_de_dias']} días</b> de atraso; riesgo alto desde "
            f"<b>{_pct(a['corte_riesgo_alto'])}</b>. Pagar unos días tarde es costumbre; pasar de 15 días ya es atrasarse "
            "de verdad. Las cuatro definiciones (0, 15, 30 y 60 días) se compararon como prueba de robustez.</p>"
            + _tabla(pd.DataFrame(filas)) + f"<p class='nota'>{anticipa} Marcando al azar el mismo número de facturas se "
            "atraparía la misma parte de la mora que se marca: por eso va «veces el azar». Los porcentajes del modelo "
            "se leen como orden, no como probabilidad literal.</p>")


def _ficha(r: datos.Resultados, hogar: str) -> str:
    f = r.hogares.loc[hogar]
    recs = r.recomendaciones[r.recomendaciones["id_hogar"] == hogar].sort_values("prioridad")
    plan = "".join(f"<li><b>{_e(x.nombre)}</b><br><span class='nota'>{_e(x.justificacion)}</span></li>"
                   for x in recs.itertuples()) or "<li class='nota'>Sin productos sugeridos.</li>"
    extra = []
    if r.siguiente is not None and hogar in r.siguiente.index:
        extra.append(f"<p><b>Siguiente paso.</b> {_e(str(r.siguiente.loc[hogar, 'texto']).removeprefix('Siguiente paso: '))}</p>")
    if r.capas is not None and hogar in r.capas.index:
        cp = r.capas.loc[hogar]
        extra.append(f"<p><b>Coach hídrico.</b> {_e(cp.get('coach_texto'))}</p>")
        if str(cp.get("billetera_elegible")).lower() == "true" and str(cp.get("billetera_texto", "")) not in ("", "nan"):
            extra.append(f"<p><b>Billetera energética.</b> {_e(cp.get('billetera_texto'))}</p>")
    subs = "".join(f"<tr><td>{_e(indice.NOMBRES.get(s, s))}</td><td>{_barra(f[s], 100, AZUL)}</td></tr>"
                   for s in r.subindices)
    return f"""
<section class="ficha">
  <h3>Hogar {_e(hogar)} <span class="nota">· ICE <b class="num">{_num(f['ice'])}</b> de 100 · riesgo de mora {_riesgo(f['prob_mora'])}</span></h3>
  <div class="dos">
    <div>
      <p class="rotulo">Consumo</p><p class="num">{_num(f['kwh_mes'])} kWh/mes · permanente {_num(f['base_w'])} W ·
      {_pct(f['pct_punta'])} en la hora pico</p>
      <table class="subs">{subs}</table>
    </div>
    <div><p class="rotulo">Plan sugerido (no tiene hoy estos productos)</p><ol>{plan}</ol>{''.join(extra)}</div>
  </div>
</section>"""


def _supuestos(r: datos.Resultados) -> str:
    t = portafolio.supuestos().drop(columns="senal")
    capas = r.carpeta / "supuestos_capas.csv"
    extra = _tabla(pd.read_csv(capas).drop(columns="codigo")) if capas.exists() else ""
    generales = pd.DataFrame([
        ("Hora pico", f"{min(config.HORAS_PUNTA)}:00 a {max(config.HORAS_PUNTA) + 1}:00", "Confirmar con EPM"),
        ("Episodio de El Niño", f"{config.MESES_EPISODIO} meses", "Supuesto"),
        ("Base para escalar", r.resumen.get("nino", {}).get("base", ""), "Falta la cifra de clientes de EPM"),
        ("Agua por GWh", f"caída {_num(config.CAIDA_M)} m, eficiencia {_num(config.EFICIENCIA_TURBINA, 2)}", "Central de referencia"),
        ("Baja del consumo con prepago", f"caso base {_pct(config.REDUCCION_PREPAGO)}; escenario "
         f"{_pct(config.REDUCCION_PREPAGO_EVIDENCIA)}", "Jack y Smith (2020), Ciudad del Cabo"),
        ("Exceso en prepago", f"tarifa × {_num(config.FACTOR_EXCESO, 2)}", "Supuesto nuestro, inspirado en el programa transitorio de la CREG"),
    ], columns=["Supuesto", "Valor", "Fuente o estado"])
    return _tabla(generales) + "<h3>Productos: señal, ahorro y adopción supuestos</h3>" + _tabla(t) + (
        "<h3>Propuestas fuera del catálogo</h3>" + extra if extra else "")


CSS = f"""
@page {{ size: A4; margin: 14mm 12mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif; color: {TINTA}; margin: 0;
        background: #fff; font-size: 12.5px; line-height: 1.5; }}
main {{ max-width: 1080px; margin: 0 auto; padding: 32px 28px 60px; }}
h1 {{ font-size: 28px; margin: 0 0 4px; letter-spacing: -0.01em; }}
h2 {{ font-size: 19px; margin: 38px 0 10px; padding-top: 8px; border-top: 2px solid {TINTA}; }}
h3 {{ font-size: 14.5px; margin: 22px 0 8px; }}
p {{ margin: 6px 0; }}
.nota {{ color: {LAPIZ}; font-weight: 400; }}
.rotulo {{ color: {LAPIZ}; margin: 0; font-size: 11.5px; }}
.num {{ font-family: "JetBrains Mono", ui-monospace, Menlo, monospace; font-variant-numeric: tabular-nums; }}
.aviso {{ color: {AMBAR}; font-weight: 600; }}
.cifras {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 18px; margin: 18px 0; }}
.cifra {{ font-size: 20px; margin: 2px 0; }}
table {{ width: 100%; border-collapse: collapse; margin: 8px 0 4px; font-size: 11.5px; }}
th {{ text-align: left; font-weight: 600; color: {LAPIZ}; border-bottom: 1px solid {TINTA}; padding: 5px 6px; }}
td {{ border-bottom: 1px solid {LINEA}; padding: 5px 6px; vertical-align: top; }}
table.ice td:nth-child(2) {{ min-width: 130px; }}
.barra {{ display: inline-block; width: 70px; height: 7px; background: {LINEA}; border-radius: 4px; margin-right: 6px;
          vertical-align: middle; overflow: hidden; }}
.barra span {{ display: block; height: 100%; border-radius: 4px; }}
.estado {{ font-weight: 600; white-space: nowrap; }}
.ficha {{ border-top: 1px solid {LINEA}; padding: 10px 0 14px; break-inside: avoid; }}
.dos {{ display: grid; grid-template-columns: 1fr 1.4fr; gap: 24px; }}
.subs td {{ border: 0; padding: 2px 6px 2px 0; }}
ol {{ margin: 4px 0; padding-left: 18px; }} li {{ margin-bottom: 6px; }}
.salto {{ break-before: page; }}
@media print {{ main {{ padding: 0; }} h2 {{ break-after: avoid; }} }}
"""


def generar(carpeta: Path | str) -> Path:
    c = Path(carpeta)
    r = datos.cargar(c)
    h = r.hogares
    sintetico = datos.es_sintetico(c)
    aviso = ("<p class='aviso'>Datos sintéticos: cifras de demostración, no describen a los hogares de EPM.</p>"
             if sintetico else "<p class='nota'>Datos del reto (22 hogares anonimizados). Documento para el jurado: "
                               "no se publica.</p>")
    fichas = "".join(_ficha(r, hogar) for hogar in h.sort_values("ice").index)
    cuerpo = f"""
<main>
  <h1>Embalse en casa</h1><p><b>ICE · Índice de Comportamiento Energético del hogar</b></p>
  <p class="nota">Hackatón Innóvate Grupo EPM 2026 · José Elías Díaz Marín y Yader Alejandro Vega Sabogal ·
  {len(h)} hogares · generado el {date.today():%d/%m/%Y}</p>
  {aviso}
  {_resumen(r)}
  <p><b>Cómo leerlo.</b> El ICE va de 0 a 100: alto es un hogar eficiente, poco concentrado en la hora pico y al día con
  sus pagos. Cada hogar trae su plan de hasta 3 productos del portafolio, con la señal de consumo que lo origina y su
  ahorro estimado. El aporte ante El Niño va por escenarios de adopción y por capas, de lo medido a lo supuesto.</p>

  <h2>1. Tabla del ICE</h2>{_tabla_ice(r)}
  <h2>2. Estrategia ante El Niño</h2>{_nino(r)}
  <h2>3. Salud de pago: por qué mora es más de 15 días</h2>{_argumento(r)}
  <h2 class="salto">4. Fichas por hogar (del ICE más bajo al más alto)</h2>{fichas}
  <h2 class="salto">5. Supuestos</h2>{_supuestos(r)}
</main>"""
    salida = c / "reporte.html"
    salida.write_text(f"<!doctype html><html lang='es'><head><meta charset='utf-8'>"
                      f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
                      f"<title>Embalse en casa · Reporte ICE</title><style>{CSS}</style></head><body>{cuerpo}</body></html>",
                      encoding="utf-8")
    return salida


def main() -> None:
    a = argparse.ArgumentParser(description="Reporte HTML para los documentos adicionales de la entrega.")
    a.add_argument("--resultados", required=True, help="carpeta que escribió el pipeline (p. ej. salidas/real)")
    print(f"Reporte en {generar(a.parse_args().resultados)} · ábrelo en el navegador y guárdalo como PDF (Ctrl+P).")


if __name__ == "__main__":
    main()
