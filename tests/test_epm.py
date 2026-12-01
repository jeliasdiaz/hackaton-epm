"""Adaptador del formato de EPM: ida y vuelta con datos sintéticos (nunca con los reales)."""
import numpy as np
import pandas as pd
import pytest

from ice import config, epm, portafolio, sintetico
from ice.cargar import cargar, normalizar

# Los sintéticos vencen el 20 de cada mes. Un corte justo después de un vencimiento deja facturas
# vencidas y sin pagar (la foto real de dias_mora.csv trae 32); el corte real (día 14) deja
# facturas sin vencer, sin desenlace todavía.
CORTE = pd.Timestamp("2026-05-23")


@pytest.fixture(scope="module")
def sinteticos():
    return sintetico.generar_tablas(22, 12, semilla=3, sucio=False)


@pytest.fixture(scope="module")
def ida_y_vuelta(sinteticos):
    crudas = sintetico.a_formato_epm(sinteticos, corte=CORTE)
    return sinteticos, crudas, normalizar(epm.a_canonico(crudas, corte=CORTE, verbose=False))


def test_consumos_vuelven_igual(ida_y_vuelta):
    t, _, c = ida_y_vuelta
    assert len(c["ami"]) == len(t["ami"])
    assert c["ami"]["kwh"].sum() == pytest.approx(t["ami"]["kwh"].sum())
    assert c["ami"]["kwh_exportada"].sum() == pytest.approx(t["ami"]["kwh_exportada"].sum())
    assert c["ami"]["corriente_a"].sum() == pytest.approx(t["ami"]["corriente_a"].sum())   # suma de fases
    assert c["ami"]["voltaje_v"].mean() == pytest.approx(t["ami"]["voltaje_v"].mean())     # fases sin uso en 0


def test_kwh_y_estrato_salen_de_los_conceptos(ida_y_vuelta):
    t, _, c = ida_y_vuelta
    orig = t["facturas"].set_index(["id_hogar", "periodo"])
    nuevo = c["facturas"].set_index(["id_hogar", "periodo"])
    assert nuevo.index.isin(orig.index).all()               # periodo = mes de emisión − 1
    # «Energía activa» en una línea, en componentes o repetida: los kWh y la tarifa vuelven iguales,
    # y los "Ajuste …" no suman
    assert np.allclose(nuevo["kwh_facturado"], orig.loc[nuevo.index, "kwh_facturado"])
    assert np.allclose(nuevo["tarifa_cop_kwh"], orig.loc[nuevo.index, "tarifa_cop_kwh"], rtol=1e-3)
    estrato = portafolio.derivar_estrato(c["facturas"])
    solar = t["verdad"].set_index("id_hogar")["solar"]
    sin_solar = estrato.index[~solar.loc[estrato.index].to_numpy()]
    verdad = t["hogares"].set_index("id_hogar")["estrato"].clip(upper=5)   # la contribución no separa el 5 del 6
    assert (estrato[sin_solar] == verdad[sin_solar]).all()


def test_mora_a_la_fecha_de_corte(ida_y_vuelta):
    _, crudas, c = ida_y_vuelta
    p = c["pagos"].merge(c["facturas"][["id_hogar", "periodo", "fecha_vencimiento"]], on=["id_hogar", "periodo"])
    pagadas = p["fecha_pago"].notna()
    esperado = (p["fecha_pago"] - p["fecha_vencimiento"]).dt.days.clip(lower=0)
    assert (p.loc[pagadas, "dias_mora"] == esperado[pagadas]).all()
    abiertas = ~pagadas & (p["fecha_vencimiento"] < CORTE)
    assert abiertas.sum() >= 3                                     # la prueba sí ejercita este caso
    assert (p.loc[abiertas, "dias_mora"] == (CORTE - p.loc[abiertas, "fecha_vencimiento"]).dt.days).all()
    assert abiertas.sum() == len(crudas["dias_mora"])               # cuadra con la foto de dias_mora.csv


def test_sin_desenlace_con_el_corte_real(sinteticos):
    crudas = sintetico.a_formato_epm(sinteticos)                    # corte de config: 14 de septiembre
    c = normalizar(epm.a_canonico(crudas, verbose=False))
    p = c["pagos"].merge(c["facturas"][["id_hogar", "periodo", "fecha_vencimiento"]], on=["id_hogar", "periodo"])
    sin_desenlace = p["dias_mora"].isna()
    assert sin_desenlace.sum() >= 3
    assert (p.loc[sin_desenlace, "fecha_vencimiento"] >= pd.Timestamp(config.FECHA_CORTE)).all()
    assert p.loc[sin_desenlace, "fecha_pago"].isna().all()


def test_canceladas_sin_pago_se_descartan(ida_y_vuelta):
    _, crudas, c = ida_y_vuelta
    f = crudas["facturas"]
    anuladas = (f["state"] == "Cancelada") & f["date_payment"].isna()
    assert anuladas.sum() == 2 and (f["state"] == "Cancelada").sum() > 2   # también hay canceladas pagadas
    assert len(c["facturas"]) == len(f) - anuladas.sum()
    assert not c["facturas"].duplicated(["id_hogar", "periodo"]).any()


@pytest.mark.parametrize("estado, abono", [("Cancelada", False), ("Pendiente", True)])
def test_lo_que_epm_tiene_en_mora_sigue_abierto(ida_y_vuelta, estado, abono):
    """Una cancelada sin pago, o una pendiente con abono parcial (trae fecha de pago), que están en
    dias_mora.csv siguen vencidas y sin pagar: ni anuladas ni saldadas."""
    _, crudas, _ = ida_y_vuelta
    crudas = {k: v.copy() for k, v in crudas.items()}
    f, dm, puente = crudas["facturas"], crudas["dias_mora"], crudas["fecha_pago"]
    hogar = puente.set_index("id_bill").loc[dm["id_bill"].iloc[0], "id_service"]
    fila = f.index[(f["id_service"] == hogar) & (f["date_expiration"] == dm["due_date"].iloc[0])
                   & f["date_payment"].isna()][0]
    f.loc[fila, "state"] = estado
    if abono:
        f.loc[fila, "date_payment"] = dm["due_date"].iloc[0]
    c = normalizar(epm.a_canonico(crudas, corte=CORTE, verbose=False))
    p = c["pagos"].merge(c["facturas"][["id_hogar", "periodo", "fecha_vencimiento"]], on=["id_hogar", "periodo"])
    vence = pd.Timestamp(dm["due_date"].iloc[0])
    sigue = p[(p["id_hogar"] == hogar) & (p["fecha_vencimiento"] == vence)]
    assert len(sigue) == 1 and sigue["dias_mora"].iloc[0] == (CORTE - vence).days
    assert sigue["fecha_pago"].isna().all()


def test_periodos_sin_choques_cuando_la_emision_se_corre():
    hogar = pd.Series(["H01"] * 5)
    emision = pd.Series(pd.to_datetime(["2025-05-19", "2025-06-18", "2025-07-17", "2025-08-16", "2025-09-15"]))
    assert list(epm._periodos(hogar, emision, 18)) == ["2025-05", "2025-06", "2025-07", "2025-08", "2025-09"]
    reexpedida = pd.Series(pd.to_datetime(["2025-05-19", "2025-05-24", "2025-06-18"]))   # dos en 5 días
    assert list(epm._periodos(hogar[:3], reexpedida, 18)) == ["2025-05", "2025-05", "2025-06"]


def test_portafolio_con_la_matriz_de_senales(ida_y_vuelta):
    _, _, c = ida_y_vuelta
    cat = c["portafolio"]
    assert set(cat["senal"]) == set(config.PRODUCTO_POR_SENAL)
    assert dict(zip(cat["senal"], cat["id_producto"])) == config.PRODUCTO_POR_SENAL


def test_uso_de_la_app_sin_fuga(ida_y_vuelta):
    from ice import pago
    _, _, c = ida_y_vuelta
    f = pago.tabla_facturas(c["facturas"], c["pagos"], c["hogares"])
    primera = f.groupby("id_hogar").head(1)
    assert (primera["usa_app"] == 0).all()   # en la primera factura aún no se sabe si paga por la app


def test_lee_los_csv_del_formato_epm(tmp_path):
    t = sintetico.generar_tablas(4, 3, semilla=5)   # sucio: duplicados, errores y horas en UTC
    for nombre, df in sintetico.a_formato_epm(t).items():
        df.to_csv(tmp_path / f"{nombre}.csv", index=False)
    tablas = cargar(tmp_path)
    assert {"ami", "facturas", "pagos", "hogares"} <= set(tablas)
    assert tablas["ami"]["ts"].dt.tz is None


def test_portafolio_publicado_aparte_en_la_carpeta_de_arriba(tmp_path):
    """El portafolio se publicó aparte del .zip: si no está junto a los datos, se toma de la carpeta de arriba."""
    datos = tmp_path / "datos-reto"
    datos.mkdir()
    for nombre, df in sintetico.a_formato_epm(sintetico.generar_tablas(4, 3, semilla=5)).items():
        df.to_csv((tmp_path if nombre == "portafolio" else datos) / f"{nombre}.csv", index=False)
    assert "portafolio" in cargar(datos)


def test_listas_de_python_vacias_o_ilegibles():
    assert epm._lista("[{'concept': 'Subsidios', 'unit_value': nan}]") == [{"concept": "Subsidios", "unit_value": None}]
    assert epm._lista("") == [] and epm._lista(float("nan")) == []
    assert epm._lista("esto no es una lista") is None
