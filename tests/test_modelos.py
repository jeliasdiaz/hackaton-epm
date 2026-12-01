"""Perfiles, usos, pago e ICE."""
import numpy as np
import pandas as pd
import pytest

from ice import features, indice, pago, perfiles, usos


@pytest.fixture(scope="module")
def variables(ami_limpio, tablas):
    return features.variables_hogar(ami_limpio, tablas["temperatura"])


def test_usos_suman_el_consumo_total(ami_limpio, variables):
    u = usos.estimar_usos(ami_limpio, variables["base_w"])
    suma = u[usos.COMPONENTES].sum(axis=1)
    assert np.allclose(suma, u["total"], atol=1e-9)
    assert (u[usos.COMPONENTES] >= -1e-12).all().all()


def test_detectores_contra_la_verdad(ami_limpio, variables, tablas):
    u = usos.estimar_usos(ami_limpio, variables["base_w"])
    val = usos.validar_detectores(usos.detectores(u, variables), tablas["verdad"]).set_index("detector")
    assert val.loc["carga_base_alta", "exhaustividad"] >= 0.8
    assert val.loc["solar", "exhaustividad"] == 1.0
    assert (val["falsos_positivos"] <= 1).all()


def test_perfiles_estables_y_con_nombre(ami_limpio, variables):
    solares = variables.index[variables["exporta_kwh_mes"] > 1].tolist()
    semanas = perfiles.curvas_semanales(perfiles.curvas_diarias(ami_limpio, excluir=solares))
    assert np.allclose(semanas.sum(axis=1), 1)
    etiquetas, centroides, met = perfiles.agrupar(semanas)
    nombres = perfiles.nombrar_tipos(centroides)
    assert 3 <= met["k"] <= 6
    assert len(set(nombres.values())) == len(nombres)        # nombres únicos
    seg = perfiles.segmentos(etiquetas, nombres, variables, solares)
    assert set(seg.index) == set(variables.index)            # todos los hogares tienen segmento


def test_pago_sin_fuga_de_informacion(tablas):
    """Cambiar facturas futuras no puede cambiar las variables de facturas anteriores."""
    f1 = pago.tabla_facturas(tablas["facturas"], tablas["pagos"], tablas["hogares"])
    periodos = sorted(tablas["facturas"]["periodo"].unique())
    corte = periodos[len(periodos) // 2]
    facturas2 = tablas["facturas"].copy()
    pagos2 = tablas["pagos"].copy()
    futuro_f = facturas2["periodo"] > corte
    facturas2.loc[futuro_f, "valor_cop"] *= 10
    pagos2.loc[pagos2["periodo"] > corte, "dias_mora"] = 99
    f2 = pago.tabla_facturas(facturas2, pagos2, tablas["hogares"])
    pasado = f1["periodo"] <= corte
    pd.testing.assert_frame_equal(f1.loc[pasado, pago.VARIABLES], f2.loc[pasado, pago.VARIABLES])


def test_pago_sin_fuga_de_pagos_tardios(tablas):
    """Las facturas emitidas mientras una anterior seguía sin pagar no pueden saber cuándo se pagó:
    con 100 o con 400 días de mora en esa factura, sus variables son las mismas."""
    pagos = tablas["pagos"].sort_values(["id_hogar", "periodo"])
    quedan = pagos.groupby("id_hogar").cumcount(ascending=False)       # facturas que vienen después
    j = pagos.index[(pagos["dias_mora"] > 0) & (quedan >= 3)][0]
    hogar, periodo = pagos.loc[j, ["id_hogar", "periodo"]]
    vence = tablas["facturas"].set_index(["id_hogar", "periodo"]).loc[(hogar, periodo), "fecha_vencimiento"]
    variantes = []
    for dias in (100, 400):
        p = tablas["pagos"].copy()
        p.loc[j, "dias_mora"] = dias
        variantes.append(pago.tabla_facturas(tablas["facturas"], p, tablas["hogares"]))
    a, b = variantes
    antes = (a["id_hogar"] == hogar) & (a["fecha_emision"] < vence + pd.Timedelta(days=100))
    assert (antes & (a["periodo"] > periodo)).sum() >= 2       # sí hay facturas emitidas mientras tanto
    pd.testing.assert_frame_equal(a.loc[antes, pago.VARIABLES], b.loc[antes, pago.VARIABLES])


def test_factura_abierta_bajo_el_umbral_no_tiene_desenlace(tablas):
    """Abierta al corte con 20 días: con umbral 0 ya es mora; con umbral 30 todavía no se sabe."""
    pagos = tablas["pagos"].copy()
    j = pagos.index[0]
    pagos.loc[j, "dias_mora"] = 20
    pagos.loc[j, "fecha_pago"] = pd.NaT
    clave = (pagos.loc[j, "id_hogar"], pagos.loc[j, "periodo"])
    for umbral, esperado in ((0, 1.0), (30, None)):
        f = pago.tabla_facturas(tablas["facturas"], pagos, tablas["hogares"], umbral=umbral)
        mora = f.set_index(["id_hogar", "periodo"]).loc[clave, "mora"]
        assert (pd.isna(mora) if esperado is None else mora == esperado)


def test_pago_valida_contra_la_regla_simple(tablas):
    f = pago.tabla_facturas(tablas["facturas"], tablas["pagos"], tablas["hogares"])
    met = pago.validar(f)
    assert "hogares_nuevos" in met
    assert "regla_simple" in met["hogares_nuevos"]
    prob = pago.predecir(pago.entrenar(f), pago.siguiente(f))
    assert prob.between(0, 1).all()


def test_ice_en_rango_y_robusto(variables, tablas):
    f = pago.tabla_facturas(tablas["facturas"], tablas["pagos"], tablas["hogares"])
    prob = pago.predecir(pago.entrenar(f), pago.siguiente(f))
    sub = indice.subindices(variables, prob)
    assert sub.min().min() >= 0 and sub.max().max() <= 100
    pesos = indice.pesos_por_impacto(variables)
    assert abs(pesos.sum() - 1) < 1e-3
    ice = indice.calcular(sub, pesos)
    assert ice.between(0, 100).all()
    _, tau = indice.sensibilidad(sub, pesos)
    assert -1 <= tau <= 1


def test_ice_no_depende_de_los_demas_hogares(variables, tablas):
    """Umbrales fijos: quitar hogares no cambia el subíndice energético de los que quedan."""
    prob = pd.Series(0.1, index=variables.index)
    todos = indice.subindices(variables, prob)
    mitad = variables.iloc[: len(variables) // 2]
    parcial = indice.subindices(mitad, prob.loc[mitad.index])
    cols = ["s_base", "s_punta", "s_nivel", "s_tendencia"]
    pd.testing.assert_frame_equal(todos.loc[mitad.index, cols], parcial[cols])


def test_calibracion_en_grupos_del_mismo_tamano():
    """Cuatro grupos con la misma cantidad de facturas, ordenados por probabilidad; en cada uno, el promedio de
    lo que dijo el modelo y la parte que cayó en mora."""
    rng = np.random.default_rng(0)
    p = rng.uniform(0, 1, 100)
    y = (rng.uniform(0, 1, 100) < p).astype(float)        # un modelo perfectamente calibrado
    cal = pago._calibracion(y, p)
    assert [c["facturas"] for c in cal] == [25, 25, 25, 25]
    assert all(a["hasta"] <= b["desde"] for a, b in zip(cal, cal[1:]))   # grupos ordenados y sin traslape
    orden = np.argsort(p)
    primero = orden[:25]
    assert cal[0]["predicho"] == pytest.approx(p[primero].mean(), abs=1e-3)
    assert cal[0]["observado"] == pytest.approx(y[primero].mean(), abs=1e-3)
    assert all(abs(c["predicho"] - c["observado"]) < 0.2 for c in cal)
