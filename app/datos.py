"""Carga los resultados del pipeline para el tablero.

El tablero solo lee lo que escribe `ice.pipeline` en salidas/<origen>/: nunca los CSV de EPM.
Con datos reales corre solo en la máquina del equipo (salidas/real/ está fuera de git).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
SALIDAS = RAIZ / "salidas"
REQUERIDO = "tabla_ice.csv"
# Los generan versiones recientes del pipeline; si faltan, el tablero lo avisa y sigue.
OPCIONALES = ("perfil_horario.csv", "consumo_mensual.csv", "mapa_hora_mes.csv", "pago_explicacion.csv",
              "consumo_diario.csv", "precio_kwh.csv")
# Capa digital, ruta de graduación y El Niño por capas: si faltan, cada vista lo avisa por su cuenta.
NUEVOS = ("siguiente_paso.csv", "capas_digitales.csv", "coach_seguimiento.csv", "nino_variantes.csv")


def carpetas() -> list[Path]:
    """Carpetas con resultados. ICE_RESULTADOS fuerza una (la usan las pruebas)."""
    forzada = os.environ.get("ICE_RESULTADOS")
    if forzada:
        return [Path(forzada)]
    if not SALIDAS.exists():
        return []
    encontradas = [p for p in sorted(SALIDAS.iterdir()) if (p / REQUERIDO).exists()]
    return sorted(encontradas, key=lambda p: p.name != "real")   # la real primero, si existe


def es_sintetico(carpeta: Path) -> bool:
    return "sintetico" in carpeta.name


@dataclass
class Resultados:
    carpeta: Path
    hogares: pd.DataFrame                 # una fila por hogar: ICE, variables, pago, plan y riesgo
    subindices: list[str]
    pesos: pd.DataFrame
    sensibilidad: pd.DataFrame
    recomendaciones: pd.DataFrame
    escenarios: pd.DataFrame
    riesgo: pd.DataFrame
    tipos: pd.DataFrame
    usos: pd.DataFrame
    resumen: dict
    calidad: dict
    perfil: pd.DataFrame | None = None    # hogares × 24 horas
    mensual: pd.DataFrame | None = None
    mapa: pd.DataFrame | None = None      # meses × 24 horas
    detectores: pd.DataFrame | None = None
    explicacion: pd.DataFrame | None = None   # desglose de la P(mora) de cada hogar
    senales: pd.DataFrame | None = None       # todas las señales de cada hogar, con su ahorro estimado
    diario: pd.DataFrame | None = None        # kWh por hogar y día: el tablero vuelve a simular el prepago
    precio: pd.Series | None = None           # $ por kWh de cada hogar (precio marginal)
    siguiente: pd.DataFrame | None = None     # riesgo alto: el producto solar que le tocaría cuando baje su riesgo
    capas: pd.DataFrame | None = None         # coach hídrico y billetera energética, por hogar
    seguimiento: pd.DataFrame | None = None   # coach: cómo iba cada hogar a mitad de cada mes
    variantes: pd.DataFrame | None = None     # El Niño por capas acumuladas
    faltan: list[str] = field(default_factory=list)


def _csv(carpeta: Path, nombre: str, **kw) -> pd.DataFrame | None:
    ruta = carpeta / nombre
    return pd.read_csv(ruta, **kw) if ruta.exists() else None


def _json(carpeta: Path, nombre: str) -> dict:
    ruta = carpeta / nombre
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}


def alzas(columnas) -> list[str]:
    """Etiquetas de alza presentes en el plan ('0%', '10%', ...), en orden."""
    etiquetas = [c.removeprefix("prob_mora_alza_") for c in columnas if c.startswith("prob_mora_alza_")]
    return sorted(etiquetas, key=lambda e: float(e.rstrip("%")))


def cargar(carpeta: Path | str) -> Resultados:
    c = Path(carpeta)
    ice = pd.read_csv(c / REQUERIDO, index_col="id_hogar")
    variables = pd.read_csv(c / "variables_hogar.csv", index_col="id_hogar")
    prob = pd.read_csv(c / "prob_mora.csv", index_col="id_hogar")["prob_mora"]
    plan = pd.read_csv(c / "nino_plan_hogar.csv", index_col="id_hogar").rename(columns={
        "kwh_mes": "ahorro_kwh_mes", "kw_punta": "ahorro_kw_punta", "cop_mes": "ahorro_cop_mes"})
    plan["productos"] = plan["productos"].fillna("")
    usos = pd.read_csv(c / "usos_hogar.csv", index_col="id_hogar")
    segmentos = pd.read_csv(c / "segmentos.csv", index_col="id_hogar")

    subindices = [s for s in ice.columns if s.startswith("s_")]
    hogares = (ice.join(variables[[x for x in variables.columns if x not in ice.columns]])
               .join(prob).join(plan).join(segmentos[["tipo_dominante"]]))
    hogares["ahorro_kwh_mes"] = hogares["ahorro_kwh_mes"].fillna(0.0)
    hogares["ahorro_kw_punta"] = hogares["ahorro_kw_punta"].fillna(0.0)

    perfil = _csv(c, "perfil_horario.csv", index_col="id_hogar")
    if perfil is not None:
        perfil.columns = perfil.columns.astype(int)
    mapa = _csv(c, "mapa_hora_mes.csv", index_col="mes")
    if mapa is not None:
        mapa.columns = mapa.columns.astype(int)
    tipos = pd.read_csv(c / "perfiles_tipos.csv", index_col=0)

    r = Resultados(
        carpeta=c, hogares=hogares, subindices=subindices,
        pesos=pd.read_csv(c / "pesos_ice.csv", index_col=0),
        sensibilidad=pd.read_csv(c / "sensibilidad_ice.csv"),
        recomendaciones=pd.read_csv(c / "recomendaciones.csv"),
        escenarios=pd.read_csv(c / "nino_escenarios.csv"),
        riesgo=pd.read_csv(c / "riesgo_tarifario.csv"),
        tipos=tipos, usos=usos,
        resumen=_json(c, "resumen.json"), calidad=_json(c, "calidad.json"),
        perfil=perfil, mensual=_csv(c, "consumo_mensual.csv"), mapa=mapa,
        detectores=_csv(c, "validacion_detectores.csv"),
        explicacion=_csv(c, "pago_explicacion.csv", index_col="id_hogar"),
        senales=_csv(c, "senales.csv"),
        diario=_csv(c, "consumo_diario.csv", parse_dates=["fecha"]),
    )
    precio = _csv(c, "precio_kwh.csv", index_col=0)
    r.precio = precio.iloc[:, 0] if precio is not None else None
    r.siguiente = _csv(c, "siguiente_paso.csv", index_col="id_hogar")
    r.capas = _csv(c, "capas_digitales.csv", index_col="id_hogar")
    r.seguimiento = _csv(c, "coach_seguimiento.csv")
    r.variantes = _csv(c, "nino_variantes.csv")
    r.faltan = [n for n in OPCIONALES if not (c / n).exists()]
    return r


# --- Mapa de acción ---------------------------------------------------------------------
CUADRANTES = {
    # (ahorro alto, riesgo alto): (nombre, qué hacer)
    (True, True): ("Ahorro que protege", "Prepago con crédito y eficiencia: el prepago evita que la factura se "
                                         "venza y la eficiencia le baja el monto."),
    (True, False): ("Ofrecer ahorro", "Diagnóstico, solar o solar comunitaria: hay kWh para ganar y paga bien."),
    (False, True): ("Acompañar el pago", "Prepago con crédito, acuerdos de pago y alertas por la app antes del "
                                         "vencimiento."),
    (False, False): ("Mantener", "Coach hídrico por la app: semáforo de embalses y alerta a mitad de mes."),
}


def cuadrante(ahorro_kwh_mes: pd.Series, prob_mora: pd.Series, corte_ahorro: float, umbral_riesgo: float) -> pd.Series:
    alto = ahorro_kwh_mes >= corte_ahorro
    riesgo = prob_mora >= umbral_riesgo
    return pd.Series([CUADRANTES[(a, r)][0] for a, r in zip(alto, riesgo)], index=ahorro_kwh_mes.index)
