"""Corre todo el proceso de punta a punta y escribe los resultados.

    uv run python -m ice.pipeline --datos data/sintetico     → salidas/sintetico/
    uv run python -m ice.pipeline --datos <carpeta real>     → salidas/real/   (solo el equipo)

Lo que imprime son agregados de toda la muestra (sin valores de ningún hogar): se puede pegar
en el chat con Claude.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from ice import calidad, clima, config, features, indice, nino, pago, perfiles, portafolio, prepago, sintetico, usos
from ice.cargar import cargar


def _guardar_json(datos: dict, ruta: Path) -> None:
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def origen(datos: Path | str) -> str:
    """Solo data/sintetico cuenta como sintético. Cualquier otra carpeta se trata como real y sus
    resultados van a salidas/real/, que Claude no lee, sin importar dónde se descompriman los datos."""
    return "sintetico" if "sintetico" in Path(datos).parts else "real"


def correr(datos: Path | str, salida: Path | str | None = None, semilla: int = 42, verbose: bool = True) -> dict:
    datos = Path(datos)
    salida = Path(salida) if salida else Path("salidas") / origen(datos)
    return correr_tablas(cargar(datos), salida, semilla, verbose)


def correr_tablas(tablas: dict[str, pd.DataFrame], salida: Path | str, semilla: int = 42, verbose: bool = True) -> dict:
    t0 = time.perf_counter()
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)

    # 0. Calidad
    ami, conteos = calidad.limpiar_ami(tablas["ami"])
    rep_calidad = calidad.reporte(tablas, ami, conteos)
    _guardar_json(rep_calidad, salida / "calidad.json")
    if verbose:
        calidad.imprimir(rep_calidad)

    # 1. Perfiles de consumo y usos
    temperatura = clima.temperatura(tablas, ami)
    variables = features.variables_hogar(ami, temperatura)
    solares = variables.index[variables["exporta_kwh_mes"] > 1].tolist()
    semanas = perfiles.curvas_semanales(perfiles.curvas_diarias(ami, excluir=solares))
    etiquetas, centroides, met_perfiles = perfiles.agrupar(semanas, semilla)
    nombres = perfiles.nombrar_tipos(centroides)
    segmentos = perfiles.segmentos(etiquetas, nombres, variables, solares)

    u = usos.estimar_usos(ami, variables["base_w"])
    usos_hogar = usos.por_hogar(u)
    coherencia = usos.coherencia(u)
    detectores = usos.detectores(u, variables)

    # 2. Salud de pago
    hogares = tablas.get("hogares")
    facturas = pago.tabla_facturas(tablas["facturas"], tablas["pagos"], hogares)
    met_pago = pago.validar(facturas, semilla)
    modelo = pago.entrenar(facturas)
    met_pago["coeficientes"] = pago.coeficientes(modelo)
    met_pago["modelo"] = pago.describir_modelo(modelo)          # la fórmula completa, para el tablero
    met_pago["mora_dias_umbral"] = config.MORA_DIAS_UMBRAL
    met_pago["por_umbral"] = pago.comparar_umbrales(tablas["facturas"], tablas["pagos"], hogares, semilla)
    sig = pago.siguiente(facturas)
    prob_mora = pago.predecir(modelo, sig)

    # 3. ICE
    sub = indice.subindices(variables, prob_mora)
    pesos = indice.pesos_por_impacto(variables)
    tabla_ice = indice.tabla_ice(sub, pesos, segmentos)
    sensibilidad, tau_min = indice.sensibilidad(sub, pesos)

    # 4. Portafolio
    estrato = portafolio.estrato_hogar(tablas)
    precio = portafolio.precio_marginal(tablas["facturas"], estrato, variables["kwh_mes"])
    senales = portafolio.senales(variables, usos_hogar, detectores, prob_mora, estrato, precio, sig["valor_ref_cop"])
    catalogo = tablas.get("portafolio")
    if catalogo is None:
        print("Aviso: no hay portafolio.csv; se usan los códigos del portafolio guardados en el código.")
        catalogo = pd.DataFrame(sintetico.PORTAFOLIO, columns=["id_producto", "nombre"])
    # Qué señal atiende cada producto lo dice siempre config.PRODUCTO_POR_SENAL, no una columna vieja del archivo
    catalogo = portafolio.catalogo(catalogo.drop(columns="senal", errors="ignore").drop_duplicates("id_producto"))
    recomendaciones = portafolio.recomendar(senales, catalogo)

    # 4b. Prepago con crédito para los hogares de riesgo alto (simulación con su consumo diario real)
    diario = prepago.consumo_diario(ami)
    en_riesgo = prob_mora.index[prob_mora >= config.UMBRAL_RIESGO_PRODUCTO]
    sim_prepago = prepago.simular(diario, variables["base_w"], precio, hogares=en_riesgo)

    # 5. El Niño
    plan = nino.plan_por_hogar(recomendaciones, variables.index)
    escenarios, base_escala = nino.escenarios(plan, estrato)
    por_cliente = nino.promedio_por_cliente(plan, estrato)
    riesgo_hogar, riesgo = nino.riesgo_tarifario(modelo, sig, facturas)

    # Escribir resultados
    variables.to_csv(salida / "variables_hogar.csv")
    # Series para el tablero (app/tablero.py)
    features.perfil_horario(ami).to_csv(salida / "perfil_horario.csv")
    features.consumo_mensual(ami, temperatura).to_csv(salida / "consumo_mensual.csv", index=False)
    features.mapa_hora_mes(ami).to_csv(salida / "mapa_hora_mes.csv")
    pago.explicar(modelo, sig).to_csv(salida / "pago_explicacion.csv")
    diario.to_csv(salida / "consumo_diario.csv", index=False)          # el tablero vuelve a simular el prepago
    precio.rename("precio_kwh").to_csv(salida / "precio_kwh.csv")
    sim_prepago.to_csv(salida / "prepago_simulacion.csv", index=False)
    prepago.por_hogar(sim_prepago).to_csv(salida / "prepago_hogar.csv")
    centroides.assign(nombre=centroides.index.map(nombres)).to_csv(salida / "perfiles_tipos.csv")
    segmentos.to_csv(salida / "segmentos.csv")
    usos_hogar.join(detectores).to_csv(salida / "usos_hogar.csv")
    prob_mora.to_csv(salida / "prob_mora.csv")
    tabla_ice.to_csv(salida / "tabla_ice.csv")
    pesos.rename("peso").to_frame().assign(nombre=lambda d: d.index.map(indice.NOMBRES)).to_csv(salida / "pesos_ice.csv")
    indice.potencial(variables).to_csv(salida / "potencial_por_palanca.csv")
    sensibilidad.to_csv(salida / "sensibilidad_ice.csv", index=False)
    senales.to_csv(salida / "senales.csv", index=False)
    recomendaciones.to_csv(salida / "recomendaciones.csv", index=False)
    plan.join(riesgo_hogar).to_csv(salida / "nino_plan_hogar.csv")
    escenarios.to_csv(salida / "nino_escenarios.csv", index=False)
    riesgo.to_csv(salida / "riesgo_tarifario.csv", index=False)

    resumen = {
        "perfiles": met_perfiles, "tipos": list(nombres.values()),
        "segmentos": segmentos["segmento"].value_counts().to_dict(),
        "usos_coherencia": coherencia,
        "usos_participacion_promedio": usos_hogar[[f"pct_{c}" for c in usos.COMPONENTES]].mean().round(3).to_dict(),
        "pago": met_pago,
        "ice": {"pesos": pesos.to_dict(), "mediana": round(float(tabla_ice["ice"].median()), 1),
                "min": float(tabla_ice["ice"].min()), "max": float(tabla_ice["ice"].max()),
                "kendall_tau_minimo_sensibilidad": round(tau_min, 3)},
        "portafolio": recomendaciones["nombre"].value_counts().to_dict(),
        "prepago": {**prepago.totales(sim_prepago), "umbral_riesgo": config.UMBRAL_RIESGO_PRODUCTO,
                    "supuestos": {"reduccion": config.REDUCCION_PREPAGO, "recarga_sobre_meta": config.RECARGA_SOBRE_META,
                                  "ahorro_objetivo": config.AHORRO_OBJETIVO, "factor_exceso": config.FACTOR_EXCESO,
                                  "condonacion": config.CONDONACION_CREDITO},
                    # ¿Y si no alcanza a recargar toda su meta? El caso que de verdad pone a prueba el crédito
                    "si_recarga": [{"recarga_sobre_meta": f, **prepago.totales(prepago.simular(
                        diario, variables["base_w"], precio, recarga=f, hogares=en_riesgo))} for f in (0.9, 0.8, 0.7)]},
        "estrato": {str(k): int(v) for k, v in estrato.value_counts(dropna=False).sort_index().items()},
        "estrato_diagnostico": portafolio.diagnostico_estrato(tablas["facturas"]),
        "nino": {"base": base_escala, "escenarios": escenarios.to_dict("records"),
                 "promedio_por_cliente": por_cliente,   # sin redondear: el tablero recalcula los escenarios con él
                 "meses_episodio": config.MESES_EPISODIO,
                 "riesgo_tarifario": riesgo.to_dict("records")},
        "segundos": round(time.perf_counter() - t0, 1),
    }
    if "verdad" in tablas:   # solo con datos sintéticos: los detectores contra la verdad conocida
        validacion = usos.validar_detectores(detectores, tablas["verdad"])
        validacion.to_csv(salida / "validacion_detectores.csv", index=False)
        resumen["validacion_detectores"] = validacion.to_dict("records")
    _guardar_json(resumen, salida / "resumen.json")
    if verbose:
        imprimir(resumen, salida)
    return resumen


def _met(m: dict) -> str:
    return f"AUC {m.get('auc')} · AUC-PR {m.get('auc_pr')}"


def imprimir(r: dict, salida: Path) -> None:
    p = r["perfiles"]
    print("\n== Perfiles (semanas de cada hogar) ==")
    print(f"{p['muestras']:,} semanas → {p['k']} tipos: {', '.join(r['tipos'])} "
          f"(silueta {p['silueta']}, estabilidad {p['estabilidad_ari']}; silueta por k: {p['silueta_por_k']})")
    if p["estabilidad_ari"] < 0.8:
        print("  Ojo: estabilidad baja. Con otra muestra los tipos cambian; no conviene apoyar el pitch en ellos.")
    print("Segmentos:", ", ".join(f"{k}: {v}" for k, v in r["segmentos"].items()))
    print("\n== Usos estimados ==")
    print("Participación promedio:", ", ".join(f"{k[4:]} {v:.0%}" for k, v in r["usos_participacion_promedio"].items()))
    print(f"Coherencia: diferencia máxima con el total {r['usos_coherencia']['max_diferencia_kwh']:.1e} kWh, "
          f"{r['usos_coherencia']['componentes_negativos']} negativos")
    if "validacion_detectores" in r:
        print("Detectores contra la verdad sintética:")
        for d in r["validacion_detectores"]:
            print(f"  {d['detector']}: {d['acertados']}/{d['verdaderos']} acertados, "
                  f"{d['falsos_positivos']} falsos positivos")
    g = r["pago"]
    print("\n== Salud de pago ==")
    print(f"{g['facturas']} facturas de {g['hogares']} hogares · mora {g['prevalencia_mora']:.0%}")
    if "meses_posteriores" in g:
        t = g["meses_posteriores"]
        print(f"Meses posteriores (desde {t['prueba_desde']}): modelo {_met(t['modelo'])} "
              f"[IC95 AUC-PR {t['modelo']['ic95_auc_pr']}] · regla simple {_met(t['regla_simple'])}")
    if "hogares_nuevos" in g:
        h = g["hogares_nuevos"]
        print(f"Hogares nuevos: modelo {_met(h['modelo'])} · regla simple {_met(h['regla_simple'])}")
    print("Coeficientes:", ", ".join(f"{k} {v:+.2f}" for k, v in g["coeficientes"].items()))
    print("Según la definición de mora (AUC modelo / regla):")
    for u in g["por_umbral"]:
        pruebas = " · ".join(f"{n.replace('_', ' ')} {u[n]['modelo_auc']} / {u[n]['regla_auc']}"
                             for n in ("meses_posteriores", "hogares_nuevos") if n in u) or "muy pocos casos para validar"
        print(f"  más de {u['umbral_dias']} días → {u['prevalencia']:.0%} de las facturas · {pruebas}")
    print("Para elegir la definición de mora y el corte de riesgo alto (facturas que el modelo no vio):")
    for u in g["por_umbral"]:
        if not u.get("umbral_alto") or not u.get("hogares_desde"):
            continue
        actual = " ← la de hoy" if u["umbral_dias"] == config.MORA_DIAS_UMBRAL else ""
        print(f"  mora = más de {u['umbral_dias']} días ({u['prevalencia']:.0%} de las facturas){actual}:")
        if u.get("calibracion"):
            print("    ¿creíble? 4 grupos con las mismas facturas (probabilidades del grupo: lo que dijo en promedio → lo que ocurrió):")
            print("      " + " · ".join(f"{c['desde']:.0%}–{c['hasta']:.0%}: {c['predicho']:.0%} → {c['observado']:.0%}"
                                        f" ({c['facturas']} fact.)" for c in u["calibracion"]))
        lineas = [a for a in u["umbral_alto"] if u["hogares_desde"].get(str(a["umbral"])) is not None and a["pct_marcadas"]]
        if not lineas:
            print("    ningún corte marca facturas: con esta definición, la mora es muy rara para elegir un corte")
        for a in lineas:
            hogares = u["hogares_desde"][str(a["umbral"])]
            corte = " ← corte de hoy" if a["umbral"] == config.UMBRAL_RIESGO_PRODUCTO and actual else ""
            print(f"    desde {a['umbral']:.0%}: {hogares} de {u['hogares_total']} hogares a prepago · marca el "
                  f"{a['pct_marcadas']:.0%} de las facturas · {a['precision']:.0%} de las marcadas cayó en mora · "
                  f"atrapa el {a['exhaustividad']:.0%} de la mora{corte}")
    i = r["ice"]
    print("\n== ICE ==")
    print("Pesos:", ", ".join(f"{indice.NOMBRES[k]} {v:.0%}" for k, v in i["pesos"].items()))
    print(f"ICE: min {i['min']} · mediana {i['mediana']} · max {i['max']} · "
          f"tau mínimo con pesos ±{config.SENSIBILIDAD_PESOS:.0%}: {i['kendall_tau_minimo_sensibilidad']}")
    print("\n== Portafolio ==")
    print("Estrato (deducido del subsidio o la contribución):", ", ".join(f"{k}: {v}" for k, v in r["estrato"].items()))
    for clave, valor in r.get("estrato_diagnostico", {}).items():
        print(f"  {clave}: {valor}")
    print("Recomendaciones:", ", ".join(f"{k}: {v}" for k, v in r["portafolio"].items()))
    pp = r["prepago"]

    def linea_prepago(x: dict) -> str:
        dia = f", día mediano {x['dia_sin_saldo_mediano']:.0f}" if x.get("dia_sin_saldo_mediano") else ""
        costo = f"{x['costo_neto_epm_cop_por_hogar_mes']:,}".replace(",", ".")
        return (f"sin saldo antes de fin de mes en el {x['pct_meses_sin_saldo']:.0%} de los meses{dia} · crédito "
                f"{x['credito_kwh_por_hogar_mes']} kWh y exceso {x['exceso_kwh_por_hogar_mes']} kWh por hogar-mes · "
                f"costo neto para EPM ${costo} por hogar-mes")

    if pp.get("hogares"):
        print(f"\nPrepago con crédito (P(mora) ≥ {pp['umbral_riesgo']:.0%}): {pp['hogares']} hogares, "
              f"{pp['meses_simulados']} meses simulados; ahorro {pp['ahorro_kwh_por_hogar_mes']} kWh por hogar-mes")
        print(f"  Si recarga el {pp['supuestos']['recarga_sobre_meta']:.0%} de su meta: {linea_prepago(pp)}")
        for x in pp.get("si_recarga", []):
            print(f"  Si recarga el {x['recarga_sobre_meta']:.0%} de su meta: {linea_prepago(x)}")
    else:
        print("\nPrepago con crédito: ningún hogar de riesgo alto con historia suficiente para simular.")
    n = r["nino"]
    print(f"\n== El Niño ({n['base']}; episodio de {config.MESES_EPISODIO} meses) ==")
    for e in n["escenarios"]:
        print(f"Adopción {e['adopcion']:.0%}: {e['mw_evitados_punta']} MW en punta · {e['gwh_ahorrados']} GWh · "
              f"{e['agua_m3']:,} m³ de agua ({e['piscinas_olimpicas']} piscinas olímpicas)".replace(",", "."))
    print("Riesgo por alza tarifaria:", ", ".join(
        f"{'sin alza' if x['alza_tarifa'] == 0 else format(x['alza_tarifa'], '+.0%')} → {x['hogares_en_riesgo']} hogares "
        f"({x['pct_hogares']:.0%})" for x in n["riesgo_tarifario"]))
    print(f"\nResultados en {salida}/ ({r['segundos']} s)")


def main() -> None:
    a = argparse.ArgumentParser(description="ICE de punta a punta.")
    a.add_argument("--datos", required=True, help="carpeta con los CSV (p. ej. data/sintetico)")
    a.add_argument("--salida", default=None)
    a.add_argument("--semilla", type=int, default=42)
    args = a.parse_args()
    correr(args.datos, args.salida, args.semilla)


if __name__ == "__main__":
    main()
