"""Correcciones de la revisión y propuestas nuevas: argumento de la mora, ruta solar, Plan Renueve,
El Niño por capas y capa digital (coach hídrico y billetera)."""
import json

import numpy as np
import pandas as pd
import pytest

from ice import coach, config, nino, pago, pipeline, portafolio


@pytest.fixture(scope="module")
def salida(tablas, tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("propuestas")
    pipeline.correr_tablas(tablas, carpeta, verbose=False)
    return carpeta


# --- El argumento de la mora -------------------------------------------------------------

def test_intervalo_de_wilson():
    assert pago._wilson(0, 0) is None
    bajo, alto = pago._wilson(10, 20)
    assert bajo < 0.5 < alto and 0 <= bajo and alto <= 1
    assert pago._wilson(20, 20)[1] == 1.0                       # no se sale de [0, 1]


def test_veces_el_azar_y_el_corte_de_hoy():
    y = np.array([1, 1, 0, 0, 0, 0, 0, 0, 0, 0])
    p = np.array([0.9, 0.8, 0.7, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1])
    filas = {f["umbral"]: f for f in pago._umbral_alto(y, p)}
    assert config.UMBRAL_RIESGO_PRODUCTO in filas
    f = filas[0.5]                                              # marca 3 de 10 y atrapa las 2 en mora
    assert f["pct_marcadas"] == 0.3 and f["exhaustividad"] == 1.0
    assert f["veces_azar"] == pytest.approx(1 / 0.3, abs=0.01)


def test_comparacion_justa_con_la_regla():
    """Con el mismo número de facturas marcadas: un modelo perfecto atrapa toda la mora; uno que repite la
    regla atrapa lo mismo que ella."""
    y = np.array([1, 1, 1, 0, 0, 0, 0, 0])
    regla = np.array([1, 0, 0, 1, 1, 0, 0, 0])
    perfecto = pago._contra_regla(y, y.astype(float), regla)
    assert perfecto["facturas_marcadas"] == 3 and perfecto["modelo_exhaustividad"] == 1.0
    assert perfecto["regla_exhaustividad"] == pytest.approx(1 / 3, abs=0.001)
    igual = pago._contra_regla(y, regla + np.linspace(0, 0.01, 8), regla)
    assert igual["modelo_exhaustividad"] == igual["regla_exhaustividad"]


def test_argumento_en_el_resumen(salida):
    a = json.loads((salida / "resumen.json").read_text())["pago"]["argumento"]
    assert a["mora_mas_de_dias"] == config.MORA_DIAS_UMBRAL
    assert a["corte_riesgo_alto"] == config.UMBRAL_RIESGO_PRODUCTO
    assert a["dias_emision_a_vencimiento"] > 0
    for prueba in ("meses_posteriores", "hogares_nuevos"):
        if prueba in a:
            assert a[prueba]["corte"]["umbral"] == config.UMBRAL_RIESGO_PRODUCTO


# --- Ruta solar: el riesgo alto no se excluye, se gradúa ---------------------------------

def test_siguiente_paso_solo_para_riesgo_alto(salida):
    paso = pd.read_csv(salida / "siguiente_paso.csv")
    p = pd.read_csv(salida / "prob_mora.csv", index_col="id_hogar")["prob_mora"]
    assert len(paso) > 0
    assert (paso["id_hogar"].map(p) >= config.UMBRAL_RIESGO_PRODUCTO).all()
    assert set(paso["id_producto"]) <= {"SOLAR", "SOLAR_BATERIAS", "SOLAR_COMUNITARIA"}
    assert not paso["texto"].str.contains("robabilidad").any()   # al cliente no se le habla de probabilidad


def test_la_ruta_solar_es_la_misma_que_recibe_el_riesgo_bajo(salida, tablas):
    """La señal solar de un hogar de riesgo bajo en `senales` es la que dice `_ruta_solar`: el siguiente paso
    del riesgo alto usa la misma regla, así que no puede prometer algo distinto."""
    solares = {"solar_de_dia", "solar_de_noche", "solar_sin_instalar", "excedente_solar"}
    s = pd.read_csv(salida / "senales.csv")
    s = s[s["senal"].isin(solares)].set_index("id_hogar")["senal"]
    p = pd.read_csv(salida / "prob_mora.csv", index_col="id_hogar")["prob_mora"]
    v = pd.read_csv(salida / "variables_hogar.csv", index_col=0)
    det = pd.read_csv(salida / "usos_hogar.csv", index_col=0)
    estr = portafolio.estrato_hogar(tablas).reindex(v.index).astype("Float64").fillna(3).astype(float)
    ruta = portafolio._ruta_solar(v, det, estr)
    bajo = p.reindex(v.index).fillna(0) < config.UMBRAL_RIESGO_PRODUCTO
    assert len(s) > 0
    assert dict(s) == dict(ruta[bajo].dropna())
    paso = pd.read_csv(salida / "siguiente_paso.csv").set_index("id_hogar")["senal"]
    assert dict(paso) == dict(ruta[~bajo].dropna())


# --- Plan Renueve -------------------------------------------------------------------------

def test_monto_financiable():
    assert portafolio.financiable(1000, cuotas=36, tasa=0)[()] == 36_000
    con_interes = portafolio.financiable(1000, cuotas=36, tasa=0.015)[()]
    assert 25_000 < con_interes < 36_000                         # el interés baja lo que el ahorro alcanza a pagar


def test_renueve_solo_en_eficiencia_y_epm_a_tu_puerta(salida):
    r = pd.read_csv(salida / "recomendaciones.csv")
    con_monto = r[r["financiable_cop"] > 0]
    assert len(con_monto) > 0
    assert set(con_monto["id_producto"]) <= set(config.RENUEVE_PRODUCTOS)
    assert con_monto["justificacion"].str.contains("Plan Renueve").all()


# --- El Niño por capas -------------------------------------------------------------------

def test_capas_acumuladas_no_bajan(salida):
    v = pd.read_csv(salida / "nino_variantes.csv")
    for _, g in v.groupby("adopcion"):
        g = g.set_index("variante").loc[list(nino.VARIANTES)]
        assert g["mw_evitados_punta"].is_monotonic_increasing
        assert g["gwh_ahorrados"].is_monotonic_increasing
    plan = v[v["variante"] == nino.VARIANTES[0]].sort_values("adopcion")
    esc = pd.read_csv(salida / "nino_escenarios.csv").sort_values("adopcion")
    assert np.allclose(plan["gwh_ahorrados"], esc["gwh_ahorrados"], atol=0.002)   # la primera capa = escenarios


def test_el_coach_llega_aunque_nadie_adopte():
    efectos = {"coach": 0.02, "prepago": 0.13, "ahorro_plan_por_cliente": {"kwh_mes": 10.0},
               "consumo_por_cliente": {"kwh_mes": 150.0}, "consumo_restante_riesgo_alto_por_cliente": {"kwh_mes": 40.0}}
    plan, mas_coach, mas_prepago = nino.capas_acumuladas(0.0, efectos, "kwh_mes")
    assert plan == 0 and mas_coach == pytest.approx(3.0) and mas_prepago == pytest.approx(3.0)
    plan, mas_coach, mas_prepago = nino.capas_acumuladas(0.3, efectos, "kwh_mes")
    assert mas_coach == pytest.approx(3.0 + 0.02 * (150 - 3.0))
    assert mas_prepago == pytest.approx(mas_coach + 0.3 * 0.13 * 0.98 * 40)


# --- Capa digital ------------------------------------------------------------------------

def _diario(kwh_por_mes: list[float], hogar: str = "H1") -> pd.DataFrame:
    filas = []
    for m, k in enumerate(kwh_por_mes):
        mes = pd.Timestamp("2025-01-01") + pd.DateOffset(months=m)
        filas += [(hogar, mes + pd.Timedelta(days=d), k) for d in range(mes.days_in_month)]
    return pd.DataFrame(filas, columns=["id_hogar", "fecha", "kwh"])


def test_semaforo_de_embalses():
    assert coach.semaforo_embalse(0.75) == "verde"
    assert coach.semaforo_embalse(0.50) == "amarillo"
    assert coach.semaforo_embalse(0.20) == "rojo"


def test_alerta_de_mitad_de_mes():
    seg = coach.seguimiento(_diario([5, 5, 5, 5, 6, 4]))
    assert len(seg) == 3                                          # 3 meses de historia para la meta
    abril, mayo, junio = seg.to_dict("records")
    assert abril["color"] == "verde" and abril["cierra_en_meta"] and not abril["gana_premio"]
    assert mayo["color"] == "rojo" and not mayo["cierra_en_meta"]   # 6 frente a 5: 20 % arriba
    assert junio["gana_premio"]                                    # 4 frente a 5: 20 % abajo
    assert mayo["dia_50"] <= mayo["dia_80"] <= mayo["dia_100"]
    al = coach.acierto_alerta(seg)
    assert al["acierto"] == 1.0 and 0.5 <= al["acierto_sin_alerta"] <= 1


def test_comparacion_con_hogares_parecidos():
    v = pd.DataFrame({"kwh_mes": [100.0, 120, 140, 160, 300]}, index=list("ABCDE"))
    c = coach.vecinos(v, pd.Series(3, index=v.index))
    assert (c["coach_eficientes"] <= c["coach_mediana_parecidos"]).all()
    assert c.loc["A", "coach_vs_eficientes"] <= 0 and c.loc["E", "coach_vs_eficientes"] > 1
    assert "más que los hogares eficientes" in c.loc["E", "coach_texto"]


def test_billetera_solo_riesgo_bajo_y_estrato_medio(salida):
    c = pd.read_csv(salida / "capas_digitales.csv", index_col=0)
    p = pd.read_csv(salida / "prob_mora.csv", index_col="id_hogar")["prob_mora"]
    elegibles = c.index[c["billetera_elegible"]]
    assert (p.reindex(elegibles) < config.UMBRAL_RIESGO_PRODUCTO).all()
    assert c.loc[elegibles, "billetera_texto"].str.len().gt(0).all()
    assert c["coach_texto"].str.len().gt(0).all()                 # el coach le llega a todos


# --- Piloto con grupo de control ---------------------------------------------------------

def test_tamano_de_muestra_del_piloto():
    from ice import piloto
    # Con un cambio trimestral de ±12 %, ver un 2 % pide unos 565 hogares por grupo (fórmula clásica)
    assert 560 <= piloto.hogares_por_grupo(0.12, 0.02) <= 570
    assert piloto.hogares_por_grupo(0.12, 0.05) < piloto.hogares_por_grupo(0.12, 0.02)   # efecto más grande, menos hogares
    assert piloto.facturas_por_grupo(0.5, 0.5) < piloto.facturas_por_grupo(0.5, 0.2)


def test_piloto_en_el_resumen(salida):
    pl = json.loads((salida / "resumen.json").read_text())["piloto"]
    assert pl["coach"]["hogares_por_grupo_2pct"] > pl["coach"]["hogares_por_grupo_5pct"] > 0
