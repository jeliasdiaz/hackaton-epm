"""Parámetros del ICE.

Todo lo que dependa de una respuesta de EPM o de un supuesto vive aquí, para cambiarlo en un
minuto si el jurado responde en el foro. Lo marcado con ⚠️ es un supuesto por confirmar
(ver docs/01-problema.md).
"""

ZONA_HORARIA = "America/Bogota"

# --- Horas (locales) -------------------------------------------------------------------
HORAS_PUNTA = range(18, 22)      # 18:00–21:59 ⚠️ confirmar con EPM
HORAS_BASE = range(1, 5)         # 1:00–4:59: madrugada, para medir la carga base
HORAS_NOCHE = range(18, 24)      # ventana de iluminación y TV
HORAS_MANANA = range(5, 9)       # ventana típica de duchas
HORAS_SOL = range(9, 16)         # ventana de generación solar

# --- Calidad de datos ------------------------------------------------------------------
MAX_KWH_HORA = 15.0              # más que esto en una hora residencial es error de medición
FACTOR_ATIPICO_P99 = 5.0         # o más de 5 veces el percentil 99 del propio hogar
MIN_HORAS_DIA = 20               # un día con menos horas válidas no entra a los perfiles

# --- Perfiles y usos -------------------------------------------------------------------
PERCENTIL_BASE = 10              # la carga base es el percentil 10 de la madrugada...
VENTANA_BASE_DIAS = 30           # ...de cada ventana de 30 días (se toma la mediana)
K_TIPOS_DIA = range(3, 7)        # 3 a 6 tipos de día: cada uno debe poder nombrarse y explicarse en el pitch
UMBRAL_BASE_ALTA_W = 150         # ⚠️ "consumo permanente alto"; calibrar con datos reales
TAN_PHI_MOTOR = 0.9              # Q/P típico de un motor (factor de potencia ≈ 0,74)
MIN_EXCESO_KVARH = 0.08          # reactiva por encima de lo típico que cuenta como motor
UMBRAL_PICO_MAD = 3.0            # un pico supera la mediana de su hora en 3 MAD...
MIN_PICO_KWH = 0.6               # ...y la carga base en al menos 0,6 kWh
UMBRAL_DUCHA_DIAS = 0.30         # fracción de días con pico en la mañana para marcar ducha
UMBRAL_MOTOR_HORAS_SEMANA = 2.5  # horas de motor por semana para marcar lavado frecuente

# --- Pago ------------------------------------------------------------------------------
MORA_DIAS_UMBRAL = 0             # mora = días de mora > umbral ⚠️ con 0, el 52 % de las facturas reales es "mora"
UMBRALES_MORA_A_COMPARAR = (0, 15, 30, 60)   # el pipeline muestra prevalencia y desempeño con cada uno
MESES_ENTRENAMIENTO = 12         # validación temporal: entrena con los primeros 12 periodos
# Formato de EPM (diccionario de datos de la hackatón)
FECHA_CORTE = "2026-09-14"       # extracción de facturación y mora (dias_mora.csv cuadra 32 de 32 con ella)
DIAS_PERIODO_ANTES_DE_EMISION = 18   # ⚠️ el consumo que cobra una factura se centra ~18 días antes de
                                     #    emitirla; lo confirma la conciliación medidor vs factura

# --- Tarifa ----------------------------------------------------------------------------
CONSUMO_SUBSISTENCIA_KWH = 130   # ⚠️ municipios a 1.000 msnm o más
SUBSIDIO_REFERENCIA = {1: 0.60, 2: 0.50, 3: 0.15}   # ⚠️ se verifica con las facturas
CONTRIBUCION_REFERENCIA = 0.20   # estratos 5 y 6 ⚠️

# --- ICE -------------------------------------------------------------------------------
# (valor "bueno", valor "malo"): bueno → 100, malo → 0, lineal en medio.
ANCLAS = {
    "s_base": (50.0, 250.0),                        # W de carga base
    "s_punta": (4 / 24, 0.35),                      # fracción del día en horas punta (plano = 4/24)
    "s_nivel": (float(CONSUMO_SUBSISTENCIA_KWH), 330.0),  # kWh/mes
    "s_tendencia": (0.95, 1.25),                    # últimos 6 meses / mismos meses del año anterior
}
PESO_FINANCIERO = 0.25           # bloque de salud de pago; el energético pesa el resto ⚠️
# Fracción del potencial que de verdad se puede recuperar con cada palanca ⚠️ supuestos
FACTOR_RECUPERABLE = {"s_base": 0.6, "s_punta": 0.3, "s_nivel": 0.15, "s_tendencia": 1.0}
SENSIBILIDAD_PESOS = 0.20        # se mueven los pesos ±20 % para ver si cambia el orden

# --- Portafolio ------------------------------------------------------------------------
VALOR_KW_PUNTA_COP_MES = 20_000  # ⚠️ valor para EPM de 1 kW menos en punta, por mes
UMBRAL_RIESGO_PRODUCTO = 0.30    # P(mora) desde la que se ofrecen productos de pago
MAX_PRODUCTOS = 3
# Matriz señal → producto, con los códigos del portafolio real. ⚠️ Propuesta: la valida José.
PRODUCTO_POR_SENAL = {
    "carga_base_alta": "EFICIENCIA",         # el diagnóstico encuentra la nevera vieja o lo que queda prendido
    "noche_alta": "EFICIENCIA",              # iluminación y TV
    "picos_alta_potencia": "EPM_A_TU_PUERTA",  # pasar ducha o calentador eléctrico a gas (gasodomésticos)
    "motores_reactiva": "EPM_A_TU_PUERTA",   # mantenimiento de lavadora y otros motores
    "punta_concentrada": "SOLAR_COMUNITARIA",  # respuesta de la demanda: correr consumo fuera de la punta
    "consumo_diurno": "SOLAR",               # consume cuando el sol produce
    "excedente_solar": "SOLAR_BATERIAS",     # ya tiene paneles: guardar el sol del día para la noche
    "riesgo_mora": "PREPAGO",                # controlar el gasto
}

# --- El Niño ---------------------------------------------------------------------------
ADOPCION = (0.05, 0.15, 0.30)    # escenarios: fracción de hogares que adopta el plan
MESES_EPISODIO = 6               # ⚠️ duración del episodio
ALZAS_TARIFA = (0.10, 0.20, 0.30)  # ⚠️ escenarios de alza
FACTOR_RIESGO_PREVALENCIA = 2.0  # riesgo alto = P(mora) de al menos el doble de la mora promedio
MARGEN_CAPACIDAD = 0.25          # o factura nueva 25 % por encima de la más alta pagada a tiempo
# Base para escalar. ⚠️ Pedir a EPM. Mientras sea None, todo se reporta "por cada 100.000 hogares".
CLIENTES_EPM_TOTAL = None
CLIENTES_EPM_POR_ESTRATO = None  # {estrato: clientes}, para reponderar la muestra
HOGARES_REFERENCIA = 100_000
CAIDA_M = 600.0                  # ⚠️ caída de una central de referencia
EFICIENCIA_TURBINA = 0.9         # ⚠️
PISCINA_OLIMPICA_M3 = 2_500.0

# --- Clima -----------------------------------------------------------------------------
COORDENADAS_MEDELLIN = (6.2518, -75.5636)
