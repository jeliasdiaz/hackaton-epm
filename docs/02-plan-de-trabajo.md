# 02 · Plan de trabajo

Cronograma, reparto y preguntas para la organización. Se actualiza a medida que avanzamos.

## Estado (martes 1, noche)

**Hecho:**
- Los datos reales están cargados y validados en la máquina de José: el medidor cuadra con las facturas, y la foto de mora de EPM (`dias_mora.csv`) cuadra con lo que calculamos.
- El adaptador del formato de EPM (`ice/epm.py`) y todo el pipeline corren con los datos reales y con el portafolio real.
- Salud de pago sin fuga de información, comparada con una regla simple justa, con cuatro definiciones de mora.

**Decisiones del equipo antes de seguir:**
1. **Definición de mora.** Propuesta: más de 30 días de atraso.
2. **Matriz señal → producto** (`config.PRODUCTO_POR_SENAL`). La valida José.
3. **Perfiles.** La forma del día no separa bien a los hogares. Propuesta: segmentar por nivel, carga base y tendencia.
4. **Pesos del ICE.** La hora pico pesa poco, y es la palanca de El Niño. Hay que decidir si se le da peso por su valor en punta.

**Atrasado frente al cronograma:** la exploración con gráficos (martes 11:30–14:00).

## Estado (martes 1, 6 p. m.)

**Hecho:**
- Tablero de decisiones (`app/tablero.py`): resumen y prioridades, ficha del hogar, El Niño, portafolio, prepago, ICE, exploración y rigor. Corre en local.
- Política del portafolio por riesgo: riesgo alto → prepago con crédito y eficiencia; riesgo bajo → paneles (con batería si consume más de noche) o solar comunitaria.
- Prepago con crédito simulado con el consumo diario real (`ice/prepago.py`).
- La P(mora) se explica: fórmula, desglose por hogar, calibración y qué tanto acierta cada corte.
- Notebook de punta a punta sobre los sintéticos (`notebooks/ice_de_punta_a_punta.ipynb`).

**Decisiones pendientes:**
1. **Definición de mora y corte de riesgo alto.** El pipeline imprime, con cada definición, qué tanto acierta cada corte y cuántos hogares irían a prepago. Con los reales, "más de 15 días" le gana a la regla simple en las dos validaciones. Hoy: más de 0 días y corte de 30 %.
2. **Matriz señal → producto** con la nueva política (`config.PRODUCTO_POR_SENAL`). La valida José.
3. **Peso de la hora pico en el ICE** (5 %): es la palanca de El Niño.
4. **Vigencia de la Resolución CREG 101 120 de 2026** (factor 1,30 del exceso en prepago).
5. Perfiles: siguen inestables con los reales (no se usan para decidir).

## Fechas que mandan (portal)

| Cuándo | Qué |
|---|---|
| Mar 1 dic, 8:00–10:00 | Inauguración por Teams (obligatoria). 8:25 reglas · 8:45 explicación del reto · 9:45 preguntas y respuestas |
| Mar 1 dic, 8:00 | Se habilitan los datos y el portafolio |
| Mié 2 dic, 8:00–17:00 | Foro con los jurados (respuestas públicas) |
| **Jue 3 dic, antes de las 10:00** | **Entrega:** link del pitch en YouTube (3 min), link del repo, nombre, descripción y documentos opcionales |
| Jue 3 dic, 4:00 p. m. | Anuncio de los 10 finalistas |
| Vie 4 dic, 2:00 p. m. | Final: 3 min por equipo y preguntas del jurado |

Los términos dicen jueves a las 5:00 p. m.; el portal, jueves a las 10:00 a. m. Se planea con la más temprana.

## Reparto

- **José (producto):**
  - portafolio (señal → producto, y la tensión entre el ahorro del cliente y las ventas de EPM);
  - ficha por cliente como tarjeta móvil;
  - dashboard;
  - historia y cifras de El Niño;
  - guion, video y foro.
- **Yader (datos):**
  - corre todo lo que use datos reales;
  - exploración, perfiles, modelo de mora, calibración del ICE y señales de uso.
- **Claude:** código y pruebas sobre datos sintéticos, y documentación (ver `CLAUDE.md`).

Los dos deben poder explicar y defender todo (términos §13).

## Cronograma

### Martes 1

| Hora | Qué | Quién |
|---|---|---|
| 8:00–10:00 | Inauguración. **Hecho:** no hablaron de IA con los datos; solo pidieron declarar su uso | los dos |
| 10:00–11:30 | Cargar los datos a `data/raw/`, `uv run python -m ice.cargar data/raw --describir` y `uv run python -m ice.pipeline --datos data/raw`. A Claude se le pega solo la salida (conteos y agregados). **Hecho**, en tres corridas: el formato real pidió un adaptador (`ice/epm.py`) | José |
| 11:30–14:00 | Exploración: Claude prepara los gráficos con una guía de qué buscar; Yader los lee y cuenta lo que ve. **Pendiente** | Yader |
| 11:30–14:00 | Matriz señal → producto con el portafolio real. **Propuesta** en `config.PRODUCTO_POR_SENAL`; falta que José la valide | José |
| 14:00–19:00 | Perfiles, carga base y señales de uso. **Corren con datos reales**; los perfiles salen inestables (decisión pendiente) | Yader + Claude |
| 19:00–22:30 | Salud de pago: definición de mora, comparación con la regla simple y validación. **Hecho**; falta elegir la definición de mora | Yader + Claude |
| 22:30 | Preguntas del foro listas. **Actualizadas** abajo | José |

### Miércoles 2

| Hora | Qué | Quién |
|---|---|---|
| 8:00 | Publicar las preguntas en el foro; revisarlo cada 2 horas | José |
| 8:00–12:00 | ICE (umbrales, pesos, sensibilidad) y portafolio | los dos |
| 12:00–16:00 | El Niño: plan por hogar, escenarios, escalamiento, agua y riesgo tarifario | José + Claude |
| 16:00–19:00 | Dashboard y fichas con resultados reales. Nombre de la solución | José |
| 19:00–23:00 | Guion (≈420 palabras), storyboard, borrador, revisión y grabación | los dos |

### Jueves 3

| Hora | Qué |
|---|---|
| 6:30–8:30 | Ajustes del video y subida a YouTube |
| 8:30–9:15 | Repo: README, notebook con datos sintéticos, verificar que no haya datos en el historial y decidir la visibilidad |
| **9:15** | **Entregar en el portal** (no a las 9:59). En "Documentos adicionales": tabla del ICE, fichas y reporte de El Niño con datos reales |
| 16:00 | Si quedamos finalistas: ensayo de 3 min y defensa técnica |

## Estructura del pitch (3 min)

| Tiempo | Bloque |
|---|---|
| 0:00–0:20 | Gancho: El Niño y una cifra propia |
| 0:20–1:10 | Cómo leemos cada hogar: perfiles y señales de uso |
| 1:10–1:50 | ICE y salud de pago: la ficha de un hogar |
| 1:50–2:35 | Impacto: MW, GWh, m³ de agua y clientes en riesgo, por escenario |
| 2:35–3:00 | Escalabilidad (hogares por minuto, canal: app de EPM) y cierre |

## Preguntas

### Martes, Q&A de la inauguración

Ya pasó. En las reglas no hablaron de IA con los datos; solo pidieron declarar su uso. Eso no es una aprobación para que la IA lea los datos, así que seguimos en modo ciego.

### Miércoles, foro

Las respuestas son públicas: se pregunta por definiciones y criterios, no por nuestras ideas. Máximo 5 preguntas en el día, en este orden:

1. ¿Cómo definen la mora: cualquier día de atraso o desde cierto número de días (por ejemplo, más de 30)?
2. ¿Contra qué base escalamos el aporte de todos los clientes? Número de clientes residenciales de EPM (y por estrato, si se puede).
3. ¿Qué horas toman como punta para los MW evitados?
4. ¿Hay un escenario de alza tarifaria de referencia para El Niño?
5. ¿Los productos del portafolio tienen costos o ahorros de referencia?

Si queda espacio:
- ¿Vale un repo con el notebook ejecutado sobre datos sintéticos, y los resultados reales en "Documentos adicionales"?
- Si José lo decide: ¿podemos usar un asistente de IA que lea los datos, si lo declaramos?

No preguntar qué son los "usos" (lo define la página), cuánto dura el pitch, ni nada de "pérdidas de gas" (es un error de plantilla en los términos).

## Lista para entregar

- [ ] Video en YouTube de máximo 3 min, **público** (en la inauguración dijeron que si no está público, se descalifica)
- [ ] Repo sin datos: `git log --all --stat` sin CSV, ZIP ni salidas
- [ ] README con "Uso de IA" al día
- [x] Notebook de punta a punta (sobre los sintéticos; con los reales no se sube)
- [ ] Tabla del ICE, fichas y reporte de El Niño (documentos adicionales)
- [ ] Nombre y descripción de la solución
- [ ] Entregado antes de las 9:15
