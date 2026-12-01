"""Carga, normalización y limpieza."""
import pandas as pd

from ice import calidad, sintetico
from ice.cargar import describir, normalizar
from ice.esquema import ESQUEMA


def test_esquema_canonico(tablas):
    for tabla, (obligatorias, _) in ESQUEMA.items():
        assert tabla in tablas
        assert set(obligatorias) <= set(tablas[tabla].columns)


def test_horas_utc_pasan_a_hora_local(ami_limpio):
    """Los sintéticos vienen en UTC: tras normalizar, el valle del consumo debe caer en la madrugada."""
    assert ami_limpio["ts"].dt.tz is None
    valle = ami_limpio.groupby(ami_limpio["ts"].dt.hour)["kwh"].mean().idxmin()
    assert 1 <= valle <= 5


def test_limpieza_quita_duplicados_y_errores(tablas, ami_limpio):
    assert not ami_limpio.duplicated(["id_hogar", "ts"]).any()
    assert ami_limpio["kwh"].between(0, 15).all()
    _, conteos = calidad.limpiar_ami(tablas["ami"])
    assert conteos["duplicados"] > 0 and conteos["errores_medicion"] > 0


def test_curva_calibrada_con_el_portal(ami_limpio):
    """El promedio diario sintético debe parecerse a los 5,06 kWh/día de la curva del portal."""
    kwh_dia = ami_limpio.groupby(ami_limpio["ts"].dt.hour)["kwh"].mean().sum()
    assert 4.0 < kwh_dia < 6.2


def test_wh_se_convierte_a_kwh():
    t = sintetico.generar_tablas(n_hogares=3, meses=2, semilla=1, sucio=False)
    t["ami"] = t["ami"].assign(kwh=t["ami"]["kwh"] * 1000)
    n = normalizar(t)
    assert n["ami"]["kwh"].median() < 5


def test_facturas_cuadran_con_el_medidor(tablas, ami_limpio):
    r = calidad.reporte(tablas, ami_limpio, {"filas_entrada": 0, "duplicados": 0, "errores_medicion": 0,
                                            "negativos_a_exportada": 0, "vacios_descartados": 0, "filas_limpias": 0})
    assert r["conciliacion"]["error_mediano"] < 0.05
    assert isinstance(r["ami"]["desde"], str)
    assert pd.Timestamp(r["ami"]["hasta"]) > pd.Timestamp(r["ami"]["desde"])


def test_describir_lee_todo_y_no_muestra_valores(tmp_path, capsys):
    t = sintetico.generar_tablas(16, 3, semilla=1)
    for nombre in ("ami", "facturas"):
        t[nombre].to_csv(tmp_path / f"{nombre}.csv", index=False)
    describir(tmp_path)
    salida = capsys.readouterr().out
    assert len(t["ami"]) > 20_000                   # más filas que la muestra que se leía antes
    hogares = t["ami"]["id_hogar"].nunique()        # algunos hogares no alcanzan a tener historia en 3 meses
    assert f"id_hogar: str · 0.0% vacíos · {hogares} valores distintos" in salida   # cuenta con el archivo completo
    assert "no se pudo leer" not in salida
    assert not any(i in salida for i in t["ami"]["id_hogar"].unique())   # ningún identificador de hogar
