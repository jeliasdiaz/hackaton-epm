"""Proceso de punta a punta y protección de los datos reales."""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from ice import config, nino, pipeline

RAIZ = Path(__file__).resolve().parents[1]
HOOK = RAIZ / ".claude" / "hooks" / "bloquear-datos-reales.py"


def test_punta_a_punta(tablas, tmp_path):
    r = pipeline.correr_tablas(tablas, tmp_path, verbose=False)
    for archivo in ("tabla_ice.csv", "recomendaciones.csv", "nino_escenarios.csv", "riesgo_tarifario.csv",
                    "usos_hogar.csv", "segmentos.csv", "resumen.json", "calidad.json", "siguiente_paso.csv",
                    "capas_digitales.csv", "coach_seguimiento.csv", "nino_variantes.csv", "supuestos_capas.csv"):
        assert (tmp_path / archivo).exists(), archivo
    resumen = json.loads((tmp_path / "resumen.json").read_text())
    assert resumen["usos_coherencia"]["componentes_negativos"] == 0
    esc = resumen["nino"]["escenarios"]
    assert [e["adopcion"] for e in esc] == sorted(e["adopcion"] for e in esc)
    assert esc[0]["mw_evitados_punta"] <= esc[-1]["mw_evitados_punta"]   # más adopción, más MW
    en_riesgo = [x["hogares_en_riesgo"] for x in resumen["nino"]["riesgo_tarifario"]]
    assert en_riesgo == sorted(en_riesgo)                                # más alza, nunca menos riesgo
    recs = pd.read_csv(tmp_path / "recomendaciones.csv")
    assert not recs.duplicated(["id_hogar", "id_producto"]).any()       # un producto, una vez por hogar
    assert set(recs["id_producto"]) <= set(config.PRODUCTO_POR_SENAL.values())
    assert r["ice"]["min"] >= 0 and r["ice"]["max"] <= 100

    # Política del portafolio: riesgo alto → prepago y luego eficiencia, nada solar; solar solo para riesgo bajo
    p = pd.read_csv(tmp_path / "prob_mora.csv", index_col="id_hogar")["prob_mora"]
    alto = recs["id_hogar"].map(p) >= config.UMBRAL_RIESGO_PRODUCTO
    solares = {"SOLAR", "SOLAR_BATERIAS", "SOLAR_COMUNITARIA"}
    assert not recs.loc[alto, "id_producto"].isin(solares).any()
    for _, plan in recs[alto].groupby("id_hogar"):
        assert plan.sort_values("prioridad")["id_producto"].tolist()[:2] == ["PREPAGO", "EFICIENCIA"]
    assert not recs.loc[~alto, "id_producto"].eq("PREPAGO").any()
    assert r["prepago"]["hogares"] == int((p >= config.UMBRAL_RIESGO_PRODUCTO).sum())


def test_agua_por_gwh():
    """1 GWh con 600 m de caída y 90 % de eficiencia ≈ 680 mil m³."""
    assert 670_000 < nino.agua_m3(1.0) < 690_000


def _hook(payload: dict) -> int:
    return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), text=True,
                          capture_output=True).returncode


# El hook protege el entorno de trabajo con Claude; la imagen de Docker no lo lleva (.dockerignore).
# Sin este salto, la prueba de bloqueo pasaría por accidente: Python sale con 2 si no encuentra el script.
sin_hook = pytest.mark.skipif(not HOOK.exists(), reason="el hook de Claude no va en la imagen de Docker")


@sin_hook
def test_hook_bloquea_los_datos_reales():
    real = "data/" + "raw/consumo.csv"          # armado por partes para no disparar el hook al editar
    salida_real = "salidas/" + "real/tabla_ice.csv"
    assert _hook({"tool_name": "Read", "tool_input": {"file_path": real}}) == 2
    assert _hook({"tool_name": "Bash", "tool_input": {"command": f"head {real}"}}) == 2
    assert _hook({"tool_name": "Read", "tool_input": {"file_path": salida_real}}) == 2
    assert _hook({"tool_name": "Write", "tool_input": {"file_path": real, "content": "x"}}) == 2
    # lista blanca: los reales quedan bloqueados aunque caigan en otra carpeta
    otra = "data/" + "original/consumo.csv"
    assert _hook({"tool_name": "Read", "tool_input": {"file_path": otra}}) == 2
    assert _hook({"tool_name": "Bash", "tool_input": {"command": "ls data/" + "*"}}) == 2
    assert _hook({"tool_name": "Bash", "tool_input": {"command": "cat Data/" + "Raw/x.csv"}}) == 2


@sin_hook
def test_hook_deja_pasar_lo_demas():
    assert _hook({"tool_name": "Read", "tool_input": {"file_path": "data/sintetico/ami.csv"}}) == 0
    assert _hook({"tool_name": "Read", "tool_input": {"file_path": "data/externos/temperatura_medellin.csv"}}) == 0
    assert _hook({"tool_name": "Read", "tool_input": {"file_path": "salidas/sintetico/tabla_ice.csv"}}) == 0
    assert _hook({"tool_name": "Bash", "tool_input": {"command": "uv run pytest"}}) == 0
    # escribir código o documentación que MENCIONA la ruta no es leer los datos
    assert _hook({"tool_name": "Write", "tool_input": {"file_path": "README.md", "content": "data/" + "raw"}}) == 0


def test_solo_lo_sintetico_se_trata_como_sintetico():
    assert pipeline.origen("data/sintetico") == "sintetico"
    assert pipeline.origen("data/" + "original") == "real"    # sus resultados no caen en la carpeta sintética
    assert pipeline.origen("data/" + "raw") == "real"
