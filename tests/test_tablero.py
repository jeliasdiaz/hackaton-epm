"""El tablero corre de punta a punta sobre los resultados sintéticos, sin errores."""
import json
import shutil
import sys
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from ice import config, nino, pipeline, portafolio

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))
import datos  # noqa: E402

TABLERO = str(RAIZ / "app" / "tablero.py")


@pytest.fixture(scope="module")
def salida(tablas, tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("salidas") / "sintetico"
    pipeline.correr_tablas(tablas, carpeta, verbose=False)
    return carpeta


def test_series_para_el_tablero(salida):
    perfil = pd.read_csv(salida / "perfil_horario.csv", index_col="id_hogar")
    assert perfil.shape[1] == 24
    mensual = pd.read_csv(salida / "consumo_mensual.csv")
    assert {"id_hogar", "mes", "kwh_dia", "pct_punta"} <= set(mensual.columns)
    assert mensual["kwh_dia"].gt(0).all()
    mapa = pd.read_csv(salida / "mapa_hora_mes.csv", index_col="mes")
    assert mapa.shape[1] == 24 and mapa.notna().all().all()


def test_carga(salida):
    r = datos.cargar(salida)
    assert r.faltan == []
    assert r.hogares.index.is_unique and len(r.hogares) == len(r.perfil)
    assert {"ice", "prob_mora", "ahorro_kwh_mes", "ahorro_kw_punta", "en_riesgo_alza_0%"} <= set(r.hogares.columns)
    assert datos.alzas(r.hogares.columns)[0] == "0%"


def test_calculadora_reproduce_los_escenarios_del_pipeline(salida):
    """El tablero recalcula con nino.impacto: con la adopción del pipeline debe dar sus mismas cifras."""
    resumen = json.loads((salida / "resumen.json").read_text(encoding="utf-8"))
    base = resumen["nino"]["promedio_por_cliente"]
    for esc in resumen["nino"]["escenarios"]:
        e = nino.impacto(base["kw_punta"], base["kwh_mes"], base["clientes"], esc["adopcion"], config.MESES_EPISODIO)
        assert e == esc


def test_supuestos_cubren_todas_las_senales():
    """La tabla de supuestos del tablero explica cada señal que puede llevar a un producto."""
    sup = portafolio.supuestos()
    assert set(sup["senal"]) == set(config.PRODUCTO_POR_SENAL)
    assert sup.notna().all().all()


def test_cuadrantes():
    ahorro = pd.Series([10.0, 10.0, 1.0, 1.0])
    prob = pd.Series([0.9, 0.1, 0.9, 0.1])
    assert datos.cuadrante(ahorro, prob, 5.0, 0.5).tolist() == [
        "Ahorro que protege", "Ofrecer ahorro", "Acompañar el pago", "Mantener"]


def test_tablero_con_resultados_de_una_version_anterior(salida, tmp_path, monkeypatch):
    """Resultados escritos antes de que el pipeline guardara las series del tablero: abre y avisa."""
    vieja = tmp_path / "vieja"
    shutil.copytree(salida, vieja)
    for nombre in ("perfil_horario.csv", "consumo_mensual.csv", "mapa_hora_mes.csv"):
        (vieja / nombre).unlink()
    resumen = json.loads((vieja / "resumen.json").read_text(encoding="utf-8"))
    del resumen["nino"]["promedio_por_cliente"]
    (vieja / "resumen.json").write_text(json.dumps(resumen), encoding="utf-8")
    monkeypatch.setenv("ICE_RESULTADOS", str(vieja))
    at = AppTest.from_file(TABLERO, default_timeout=120).run()
    assert not at.exception, at.exception
    assert any("corre de nuevo el pipeline" in i.value for i in at.info)


def test_tablero_sin_errores(salida, monkeypatch):
    monkeypatch.setenv("ICE_RESULTADOS", str(salida))
    at = AppTest.from_file(TABLERO, default_timeout=120).run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 9
    # cambiar de hogar y de alza no rompe nada
    foco = at.selectbox(key="foco")
    foco.select_index(len(foco.options) - 1).run()
    assert not at.exception, at.exception
    # la vista por eje, con el desglose de la probabilidad de mora y del ahorro
    at.segmented_control(key="vista").set_value("Por eje").run()
    assert not at.exception, at.exception
    assert any("Por qué el hogar" in m.value for m in at.markdown)


def test_desglose_reproduce_la_probabilidad(salida):
    """z = β0 + Σ aportes y P = 1/(1+e^−z) dan exactamente la P(mora) del modelo."""
    e = pd.read_csv(salida / "pago_explicacion.csv", index_col="id_hogar")
    p = pd.read_csv(salida / "prob_mora.csv", index_col="id_hogar")["prob_mora"]
    assert (e["prob_mora"] - p.reindex(e.index)).abs().max() < 1e-9
    aportes = e[[c for c in e.columns if c.startswith("aporte_")]].sum(axis=1)
    assert (e["intercepto"] + aportes - e["z"]).abs().max() < 1e-9


def test_reporte_para_documentos_adicionales(salida):
    """El reporte imprimible trae las cinco partes y no le habla de probabilidad a nadie en las fichas."""
    from app import reporte
    html = reporte.generar(salida).read_text(encoding="utf-8")
    for parte in ("Tabla del ICE", "Estrategia ante El Niño", "más de 15 días", "Fichas por hogar", "Supuestos"):
        assert parte in html, parte
    fichas = html.split("Fichas por hogar")[1].split("5. Supuestos")[0]
    assert "robabilidad" not in fichas
