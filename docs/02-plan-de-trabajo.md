# 02 · Plan de trabajo

Cronograma, reparto y preguntas para la organización. Se actualiza a medida que avanzamos.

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
| 8:00–10:00 | Inauguración. Anotar todo lo que cambie los supuestos de `01-problema.md` | los dos |
| 10:00–11:30 | Descargar el .zip a `data/raw/` y correr `uv run python -m ice.cargar data/raw --describir`. Pegarle a Claude solo esa salida (metadatos) para confirmar que cuadra con el diccionario de datos; el adaptador `ice/epm.py` ya lee ese formato. Después, `uv run python -m ice.pipeline --datos data/raw`, que imprime las notas del adaptador (conteos), el reporte de calidad y los resultados agregados | Yader |
| 11:30–14:00 | Exploración: Claude prepara los gráficos con una guía de qué buscar; Yader los lee y cuenta lo que ve. Actualizar la lista de verificación de `01-problema.md` | Yader |
| 11:30–14:00 | Matriz señal → producto con el portafolio real | José |
| 14:00–19:00 | Perfiles, carga base y señales de uso | Yader + Claude |
| 19:00–22:30 | Salud de pago: definición de mora, comparación con la regla simple y validación | Yader + Claude |
| 22:30 | Preguntas del foro listas | José |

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

### Martes, bloque de reglas (8:25) y Q&A (9:45)

Cabe una sola pregunta. Orden de prioridad:

1. Si en las reglas no hablan de IA con los datos: *"¿Podemos usar un asistente de programación con IA que lea los datos, si lo declaramos?"*
2. Si ya quedó claro, la primera de estas que siga abierta:
   - ¿Contra qué base escalamos el aporte de todos los clientes? Número de clientes residenciales de EPM y su distribución por estrato.
   - ¿Cómo definen la mora: cualquier día de atraso o un umbral?
   - ¿Qué horas toman como punta para los MW evitados?

No preguntar qué son los "usos" (lo define la página), cuánto dura el pitch, ni nada de "pérdidas de gas" (es un error de plantilla en los términos).

### Miércoles, foro

Las respuestas son públicas: se pregunta por definiciones y criterios, no por nuestras ideas. Máximo 5 preguntas en el día.

- ¿Hay un escenario de alza tarifaria de referencia para El Niño?
- ¿Se pueden usar datos públicos externos, como la temperatura?
- ¿El ICE debe incluir la salud de pago?
- ¿Vale un repo con el notebook ejecutado sobre datos sintéticos, y los resultados reales en "Documentos adicionales"?
- ¿El portafolio trae costos o ahorros de referencia por producto?

## Lista para entregar

- [ ] Video en YouTube de máximo 3 min (no listado, si se permite)
- [ ] Repo sin datos: `git log --all --stat` sin CSV, ZIP ni salidas
- [ ] README con "Uso de IA" al día
- [ ] Notebook de punta a punta
- [ ] Tabla del ICE, fichas y reporte de El Niño (documentos adicionales)
- [ ] Nombre y descripción de la solución
- [ ] Entregado antes de las 9:15
