"""Prepago con crédito: la simulación hace las cuentas que promete."""
import pandas as pd
import pytest

from ice import config, prepago


def _diario(kwh_dia_por_mes: list[float], hogar: str = "H1", inicio: str = "2025-01-01") -> pd.DataFrame:
    """Consumo diario constante dentro de cada mes."""
    filas = []
    for m, k in enumerate(kwh_dia_por_mes):
        mes = pd.Timestamp(inicio) + pd.DateOffset(months=m)
        filas += [(hogar, mes + pd.Timedelta(days=d), k) for d in range(mes.days_in_month)]
    return pd.DataFrame(filas, columns=["id_hogar", "fecha", "kwh"])


BASE = pd.Series({"H1": 50.0})       # 50 W de consumo permanente = 1,2 kWh/día
PRECIO = pd.Series({"H1": 800.0})


def test_la_meta_no_mira_el_mes_que_se_simula():
    d = _diario([5, 5, 5, 5, 5])
    otra = _diario([5, 5, 5, 5, 50])          # el quinto mes cambia; su meta no puede cambiar
    assert prepago.metas(d).equals(prepago.metas(otra))
    assert prepago.metas(d).dropna().index.get_level_values("mes").min() == pd.Period("2025-04", "M")


def test_si_consume_su_meta_no_se_queda_sin_saldo():
    sim = prepago.simular(_diario([5, 5, 5, 5, 5, 5]), BASE, PRECIO, reduccion=0.0, recarga=1.0)
    assert len(sim) == 3                      # los 3 primeros meses solo sirven para la meta
    assert sim["dia_sin_saldo"].isna().all() and (sim["credito_kwh"] == 0).all()


def test_credito_y_exceso_cuando_se_le_acaba_el_saldo():
    # Mayo (31 días): meta 5 kWh/día → recarga 155 kWh; consume 10 kWh/día → se acaba el día 16
    sim = prepago.simular(_diario([5, 5, 5, 5, 10]), BASE, PRECIO, reduccion=0.0, recarga=1.0,
                          objetivo=0.05, factor=1.3)
    mayo = sim.iloc[-1]
    assert mayo["dia_sin_saldo"] == 16 and mayo["dias_con_credito"] == 16
    necesidad = 310 - 155
    assert mayo["credito_kwh"] == pytest.approx(5 * 0.95 * 16)          # hasta la meta menos el ahorro objetivo
    assert mayo["credito_kwh"] + mayo["exceso_kwh"] == pytest.approx(necesidad)
    assert mayo["recargo_exceso_cop"] == pytest.approx(mayo["exceso_kwh"] * 800 * 0.3)
    assert mayo["dia_alerta"] < mayo["dia_sin_saldo"]                   # la alerta llega antes


def test_nunca_menos_que_el_consumo_permanente():
    sim = prepago.simular(_diario([1, 1, 1, 1, 10]), pd.Series({"H1": 500.0}), PRECIO,   # 500 W = 12 kWh/día
                          reduccion=0.0, recarga=1.0)
    mayo = sim.iloc[-1]
    # meta 1 kWh/día → recarga 31 kWh; consume 10 kWh/día → se acaba el día 4. Con la meta sola, el crédito
    # serían 0,95 × 28 días; con el mínimo garantizado son 12 × 28 = 336 kWh, que cubren los 279 que necesita.
    assert mayo["dia_sin_saldo"] == 4
    assert mayo["credito_kwh"] == pytest.approx(310 - 31) and mayo["exceso_kwh"] == pytest.approx(0)


def test_premio_si_el_mes_siguiente_cumple_la_meta():
    sim = prepago.simular(_diario([5, 5, 5, 5, 10, 3]), BASE, PRECIO, reduccion=0.0, recarga=1.0, condonacion=0.5)
    mayo, junio = sim.iloc[-2], sim.iloc[-1]
    assert junio["cumple_meta"]
    assert junio["condonado_cop"] == pytest.approx(0.5 * mayo["credito_cop"])


def test_mas_reduccion_menos_meses_sin_saldo():
    d = pd.concat([_diario([5, 5, 5, 5, 5.5, 6, 5.2], hogar=h) for h in ("H1", "H2")])
    base, precio = pd.Series({"H1": 50.0, "H2": 50.0}), pd.Series({"H1": 800.0, "H2": 800.0})
    sin = prepago.totales(prepago.simular(d, base, precio, reduccion=0.0))
    con = prepago.totales(prepago.simular(d, base, precio, reduccion=config.REDUCCION_PREPAGO_EVIDENCIA))
    assert con["pct_meses_sin_saldo"] <= sin["pct_meses_sin_saldo"]
    assert con["ahorro_kwh_por_hogar_mes"] > 0 == sin["ahorro_kwh_por_hogar_mes"]


def test_caso_base_sin_baja_de_consumo():
    """El caso base no supone que el prepago cambie el hábito: así se prueba que el crédito funciona solo.
    La baja medida en Ciudad del Cabo va aparte, como escenario."""
    assert config.REDUCCION_PREPAGO == 0.0 < config.REDUCCION_PREPAGO_EVIDENCIA
    sim = prepago.simular(_diario([5, 5, 5, 5, 5, 5]), BASE, PRECIO)
    assert (sim["ahorro_kwh"] == 0).all()
