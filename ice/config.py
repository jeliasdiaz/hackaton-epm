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
MORA_DIAS_UMBRAL = 15            # mora = más de 15 días de atraso. Decisión del equipo (1 dic), por lo que significa:
                                 # pagar unos días tarde es costumbre común y barata; pasar de 15 días ya es atrasarse de
                                 # verdad. Con esa definición el modelo sirve: el día de la emisión marca una parte chica
                                 # de las facturas y ahí está buena parte de la mora (pago.argumento). Las cuatro
                                 # definiciones se muestran como prueba de robustez. Se revisa con el foro (pregunta 1).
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
UMBRAL_RIESGO_PRODUCTO = 0.25    # P(mora) desde la que el hogar es de riesgo alto. Decisión del equipo (1 dic): con mora
                                 # de más de 15 días, el modelo separa el cuarto de facturas de más riesgo y ese cuarto
                                 # empieza cerca de 25 % (ver la calibración y los cortes que imprime el pipeline).
                                 # El modelo comprime los porcentajes hacia el medio: se leen como orden ("riesgo alto"),
                                 # no como probabilidad literal. Al cliente nunca se le dice "probabilidad de X %".
MESES_GRADUACION = 3             # meses seguidos bajo el corte para pasar de prepago y eficiencia a la ruta solar
MAX_PRODUCTOS = 3
# Matriz señal → producto, con los códigos del portafolio real. ⚠️ Propuesta: la valida José.
# Política por grupo:
# - Riesgo alto (P(mora) ≥ UMBRAL_RIESGO_PRODUCTO): prepago con crédito + eficiencia, siempre primero; nada solar.
# - Riesgo bajo y potencial solar alto: paneles. Con batería si consume más de noche (la batería lleva el sol
#   a la hora pico); sin batería si consume más de día.
# - Riesgo bajo y potencial solar bajo: solar comunitaria (sin instalar nada).
PRODUCTO_POR_SENAL = {
    "carga_base_alta": "EFICIENCIA",         # el diagnóstico encuentra la nevera vieja o lo que queda prendido
    "noche_alta": "EFICIENCIA",              # iluminación y TV
    "picos_alta_potencia": "EPM_A_TU_PUERTA",  # pasar ducha o calentador eléctrico a gas (gasodomésticos)
    "motores_reactiva": "EPM_A_TU_PUERTA",   # mantenimiento de lavadora y otros motores
    "solar_de_dia": "SOLAR",                 # potencial alto, paga bien y consume más cuando el sol produce
    "solar_de_noche": "SOLAR_BATERIAS",      # potencial alto, paga bien y consume más de noche
    "excedente_solar": "SOLAR_BATERIAS",     # ya tiene paneles: guardar el sol del día para la noche
    "solar_sin_instalar": "SOLAR_COMUNITARIA",  # potencial bajo y paga bien: planta solar virtual y respuesta de la demanda
    "riesgo_mora": "PREPAGO",                # prepago con crédito (ice/prepago.py)
    "prepago_acompanado": "EFICIENCIA",      # acompaña el prepago: diagnóstico si se queda sin saldo
}
PAQUETE_RIESGO = ("riesgo_mora", "prepago_acompanado")   # van primero en el plan de los hogares de riesgo alto
# Los hogares NO tienen hoy estos productos: se sugiere qué ofrecerles. El portafolio no trae ahorros ni
# costos de referencia, así que lo que sigue son supuestos nuestros ⚠️ (pregunta 5 del foro).
# Desde cuándo se marca cada señal (la carga base usa UMBRAL_BASE_ALTA_W y el riesgo, UMBRAL_RIESGO_PRODUCTO):
UMBRAL_SENAL = {
    "noche_alta": 12.0,              # kWh/mes de iluminación y TV
    "picos_alta_potencia": 10.0,     # kWh/mes en picos (o ducha detectada)
    "motores_reactiva": 6.0,         # kWh/mes de motores (o lavado frecuente)
    "excedente_solar": 10.0,         # kWh/mes inyectados que podrían cubrir la punta
}
# Potencial solar alto: más de estos kWh/mes y estrato 3 o más. Por debajo, el kWh que reemplazaría un panel
# lleva subsidio (es barato) y el panel tarda demasiado en pagarse.
POTENCIAL_SOLAR_KWH_MES = 150.0
# Fracción del uso que revela cada señal que se ahorra con el producto (la carga base usa FACTOR_RECUPERABLE):
AHORRO_SENAL = {
    "noche_alta": 0.5,               # iluminación LED y apagar lo que no se usa
    "picos_alta_potencia": 0.7,      # ducha o calentador eléctrico pasados a gas
    "motores_reactiva": 0.3,         # mantenimiento de lavadora y otros motores
    "solar_de_dia": 0.7,             # consumo de 9 a. m. a 4 p. m. que cubren los paneles
    "solar_de_noche": 0.5,           # además, consumo en la punta que cubre la batería
    "solar_sin_instalar": 0.15,      # consumo en punta que se corre a otra hora (no baja los kWh)
}
TOPE_SOLAR_CONSUMO = 0.5             # los paneles no cubren más de la mitad del consumo del mes
# Qué tan probable es que el hogar adopte el producto; pondera el puntaje. A los productos solares se les resta
# por el riesgo de mora: factibilidad × (1 − P(mora)).
FACTIBILIDAD = {
    "carga_base_alta": 0.8, "noche_alta": 0.9, "picos_alta_potencia": 0.7, "motores_reactiva": 0.5,
    "solar_de_dia": 0.6, "solar_de_noche": 0.5, "excedente_solar": 0.5, "solar_sin_instalar": 0.6,
    "riesgo_mora": 0.8, "prepago_acompanado": 0.8,
}
VALOR_MORA_EVITADA = 0.3             # parte de la factura en riesgo que vale para EPM ofrecer prepago

# --- Prepago con crédito (ice/prepago.py) ⚠️ supuestos ---------------------------------
# Baja del consumo al pasar a prepago. Caso base: 0 % (no suponemos que cambie el hábito; así se prueba que el
# crédito funciona solo). La evidencia va como escenario: ~13 % en el experimento aleatorio de Ciudad del Cabo
# (Jack y Smith, NBER w22895; 14 % en la versión publicada, AEJ: Applied 2020). Allá el cambio fue obligatorio;
# aquí sería voluntario, y quien lo elige puede ser distinto. Allá la empresa ganó más con los clientes de
# historia de mora: los mismos a los que se les ofrece aquí.
REDUCCION_PREPAGO = 0.0
REDUCCION_PREPAGO_EVIDENCIA = 0.13
RECARGA_SOBRE_META = 1.0         # cuánto recarga al empezar el mes, como fracción de su meta
AHORRO_OBJETIVO = 0.10           # premio si cierra por debajo del 90 % de su meta, como el programa de la CREG, que
                                 # reconoce ahorro por debajo del 90 % de la meta (Circular CREG 348 de 2026, que
                                 # desarrolla la Res. 101 120). El crédito llega hasta ese 90 % (nunca menos que la nevera)
FACTOR_EXCESO = 1.30             # lo que pasa del crédito se paga a tarifa × este factor. ⚠️ Supuesto nuestro, inspirado
                                 # en el programa transitorio de incentivos de la CREG (Res. 101 120 de 2026, que cobra
                                 # de más el consumo sobre la meta). Ese programa no es de prepago, su arranque se
                                 # suspendió (Circular 326 de 2026) y se movió (Res. 101 126): verificar antes de citarlo
CONDONACION_CREDITO = 0.5        # parte del crédito que se perdona si el mes siguiente cierra por debajo de la meta
MESES_HISTORIA_META = 3          # la meta es la mediana de sus consumos promedio diarios de los meses anteriores, como en
                                 # el programa de la CREG (que usa los 12 meses anteriores); aquí pide al menos 3
MIN_DIAS_MES = 25                # un mes con menos días medidos no se simula
DIAS_ALERTA_SALDO = 3            # se le avisa por la app cuando el saldo le alcanza para estos días

# --- Capa digital (ice/coach.py): propuestas fuera del catálogo ⚠️ -----------------------
# Coach hídrico (AHORRO_INTELIGENTE): le llega a todos sin pedirlo (se puede salir), como los reportes de Opower.
# En sus experimentos aleatorios (~600 mil hogares) el consumo bajó 2,0 % en promedio; 6,3 % en el decil que más
# consume y 0,3 % en el que menos (Allcott 2011, J. Public Economics). Es el efecto que suponemos.
EFECTO_COACH = 0.02
COACH_DIA_ALERTA = 15            # la alerta de mitad de mes: proyecta el mes con lo consumido hasta este día
COACH_TOLERANCIA = 0.10          # proyección hasta 10 % sobre la meta: amarillo; más: rojo. Es la banda del programa de
                                 # la CREG: hasta 110 % de la meta no hay cobro adicional (Circular CREG 348 de 2026)
PERCENTIL_EFICIENTES = 0.20      # "hogares eficientes parecidos": el 20 % que menos consume en su grupo (como Opower)
MIN_HOGARES_GRUPO = 5            # un grupo (estrato) con menos hogares se compara con toda la muestra
# Semáforo de embalses: volumen útil del sistema (lo publica XM a diario). ⚠️ Cortes nuestros, no oficiales.
SEMAFORO_EMBALSE = {"verde": 0.60, "amarillo": 0.40}   # ≥ 60 % verde · 40–60 % amarillo · < 40 % rojo
# Billetera energética (CONTROL_CONSUMO): el hogar fija un presupuesto en pesos y recibe alertas. Se le ofrece
# al de riesgo de mora bajo y estrato medio (2 a 4). No suponemos ahorro: su valor es que un alza no llegue por
# sorpresa. La evidencia de retroalimentación (alertas, visores) es de un dígito y muy dispersa.
BILLETERA_ALERTAS = (0.5, 0.8, 1.0)
BILLETERA_ESTRATOS = (2, 3, 4)
ALZA_REFERENCIA = 0.20           # el alza con la que se le muestra cuánto subiría su factura

# --- Plan Renueve: cuánto puede costar el cambio de equipos para pagarse con su ahorro ⚠️ -
# EPM no puede financiar electrodomésticos en la factura: el Consejo de Estado tumbó el programa Somos (EPM lo
# cerró el 26 may 2023) porque eso se sale de su objeto. Por eso aquí no se propone un crédito de EPM: se calcula
# el monto que el ahorro paga solo, sin que la factura suba, para que lo financie un aliado, o EPM dentro del
# servicio (la conexión a gas, por ejemplo). ⚠️ Verificar con EPM qué puede ir en la factura.
RENUEVE_PRODUCTOS = ("EFICIENCIA", "EPM_A_TU_PUERTA")
RENUEVE_CUOTAS = 36
RENUEVE_TASA_MENSUAL = 0.015     # ⚠️ supuesto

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
