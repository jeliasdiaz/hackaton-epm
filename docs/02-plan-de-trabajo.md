# 02 · Plan de trabajo

Cronograma, reparto y preguntas para la organización. Se actualiza a medida que avanzamos.

## Estado (martes 1, noche)

**Hecho:**
- **Datos reales:** cargados y validados en la máquina de José. El medidor cuadra con las facturas, y la foto de mora de EPM (`dias_mora.csv`) cuadra con lo que calculamos. El adaptador (`ice/epm.py`) y todo el pipeline corren con los datos y el portafolio reales.
- **Salud de pago:**
  - sin fuga de información y comparada con una regla simple justa;
  - explicada con la fórmula, el desglose por hogar, la calibración y qué tanto acierta cada corte;
  - el argumento de la definición de mora sale impreso, listo para decirlo (ver abajo).
- **Tablero de decisiones** (`app/tablero.py`, solo local): resumen y prioridades, ficha del hogar, El Niño, portafolio, prepago, ICE, exploración y rigor.
- **Portafolio por riesgo:**
  - riesgo alto → prepago con crédito y eficiencia, y la ruta solar como siguiente paso (no se le niega);
  - riesgo bajo → paneles (con batería si consume más de noche) o solar comunitaria.
- **Prepago con crédito** simulado con el consumo diario real (`ice/prepago.py`). El caso base no supone que baje el consumo.
- **Propuestas fuera del catálogo:**
  - coach hídrico para todos y billetera energética para riesgo bajo (`ice/coach.py`);
  - Plan Renueve: cuánto puede costar el cambio de equipos para que lo pague su propio ahorro.
- **El Niño por capas:** plan medido, + coach para todos, + efecto del prepago, cada capa sobre lo que deja la anterior.
- **Notebook** de punta a punta sobre los sintéticos (`notebooks/ice_de_punta_a_punta.ipynb`).

**Decidido (1 de diciembre):** mora = más de 15 días de atraso, y riesgo alto = P(mora) de 25 % o más. Se revisa si EPM responde otra definición en el foro (pregunta 1); cambiarla es una línea en `config.py`.

**Cómo se defiende la mora de más de 15 días.** Primero por lo que significa: pagar unos días tarde es costumbre común y barata, y pasar de 15 días ya es atrasarse de verdad. Después, con lo que imprime el pipeline (bloque "Argumento de hoy"), en meses posteriores y en hogares que el modelo no vio:
- qué parte de las facturas marca el corte y qué parte de la mora queda ahí, con su intervalo de 95 %;
- cuántas veces es eso lo que atraparía marcar al azar;
- qué atrapa la regla simple marcando las mismas facturas;
- con cuántos días de anticipación llega la alerta.

No basta con "atrapamos la mitad": marcando la mitad de las facturas al azar también se atraparía la mitad.

**Decidido el 2 de diciembre:**
- **Nombre:** Embalse en casa.
- **Pitch:** las propuestas van como una sola mecánica (meta, alerta y premio) en tres intensidades: coach para todos, billetera para quien la pide y prepago con crédito para el riesgo alto. El Plan Renueve va como una frase.
- **Video:** la ficha que se muestra es la de un hogar sintético.

**Lo que respondió el foro (2 de diciembre, respuestas públicas):**
- **Definición de mora y facturas "Cancelada":** quedan a criterio de cada equipo, con los supuestos documentados.
- **Fichas por hogar:** se pueden mostrar en el repo y en el video con los códigos H01–H22. No se pueden publicar los archivos ni extractos: ni CSV ni tablas de lecturas horarias o de facturas.
- **Notificaciones, estrato, ubicación y tipo de vivienda:** no se entregan. Cualquier supuesto sobre ellos va explícito.
- **Parámetros de EPM o la CREG:** se pueden usar citando la fuente (entidad, documento, enlace y fecha). El reto no fija valores de crédito ni de recargo.
- **Impacto ante El Niño:** sirve punta, energía o clientes en riesgo, bien justificado y con el escalamiento explícito.
- **Documentos adicionales:** PDF, pptx, docx, xlsx, ZIP o imágenes; hasta 5 archivos de máximo 4 MB cada uno.
- **Final:** 3 minutos de pitch y 3 de preguntas. Se pueden usar diapositivas.
- **Revisión:** no hay herramienta preferida. Lo importante es que se pueda ejecutar con instrucciones claras en el README; Docker ayuda.
- **Piloto con grupo de control:** suma como complemento.

**Pendientes:**
1. **Peso de la hora pico en el ICE.** Propuesta revisada: dejarlo como está y explicarlo. El ICE mide la oportunidad de ahorrar energía; los MW en punta se cuentan aparte en El Niño. Además, mostrar cuánto cambia el orden si la punta pesara más.
2. **Alinear con la CREG (Circular 348 de 2026).** La meta es la misma (mediana de los consumos promedio diarios). La CREG no cobra hasta el 110 % y reconoce ahorro por debajo del 90 %. Hay que decidir si el premio del prepago y del coach pasa del 95 % al 90 % para citarla tal cual.
3. **Modo claro del tablero:** si se agrega o no. El reporte PDF ya es claro.
4. **Perfiles:** siguen inestables; no se usan para decidir.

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
| 0:20–1:10 | Cómo leemos cada hogar: señales de uso y el mapa ahorro × riesgo (los perfiles no, porque son inestables) |
| 1:10–1:50 | La ficha de un hogar: ICE, riesgo alto o bajo, y su plan. Una mecánica (meta, alerta y premio) en tres intensidades: coach para todos, billetera, prepago con crédito |
| 1:50–2:35 | Impacto por capas: plan medido, + coach para todos, + prepago. MW, GWh, m³ de agua y clientes en riesgo, por escenario |
| 2:35–3:00 | Escalabilidad (hogares por minuto, canal: app de EPM) y cierre |

## Preguntas

### Martes, Q&A de la inauguración

Ya pasó. En las reglas no hablaron de IA con los datos; solo pidieron declarar su uso. Eso no es una aprobación para que la IA lea los datos, así que seguimos en modo ciego.

### Miércoles, foro

Las respuestas son públicas: se pregunta por definiciones y criterios, no por nuestras ideas. Máximo 5 preguntas en el día, en este orden:

1. ¿Cómo definen la mora: cualquier día de atraso o desde cierto número de días (por ejemplo, más de 30)?
2. ¿Contra qué base escalamos el aporte de todos los clientes? Número de clientes residenciales de EPM (y por estrato, si se puede).
3. ¿Qué horas toman como punta para los MW evitados?
4. ¿Hay un escenario de alza tarifaria de referencia para El Niño? ¿Está en operación para los clientes de EPM el programa transitorio de incentivos de la CREG (Res. 101 120 de 2026)?
5. ¿Los productos del portafolio tienen costos, ahorros o tasas de adopción de referencia (por ejemplo, cuánto baja el consumo con prepago)?

Si queda espacio:
- Como el video tiene que ser público: ¿podemos mostrar el resultado de un hogar de la muestra sin identificarlo, o solo agregados?
- ¿Vale un repo con el notebook ejecutado sobre datos sintéticos, y los resultados reales en "Documentos adicionales"?
- Si José lo decide: ¿podemos usar un asistente de IA que lea los datos, si lo declaramos?

No preguntar qué son los "usos" (lo define la página), cuánto dura el pitch, ni nada de "pérdidas de gas" (es un error de plantilla en los términos).

## Lista para entregar

- [ ] Video en YouTube de máximo 3 min, **público** (en la inauguración dijeron que si no está público, se descalifica)
- [ ] Repo sin datos: `git log --all --stat` sin CSV, ZIP ni salidas
- [ ] README con "Uso de IA" al día
- [x] Notebook de punta a punta (sobre los sintéticos; con los reales no se sube)
- [ ] Tabla del ICE, fichas y reporte de El Niño (documentos adicionales): `uv run python -m app.reporte --resultados` con la carpeta real, y guardar como PDF
- [ ] Nombre y descripción de la solución
- [ ] Entregado antes de las 9:15
