# Embalse en casa · ICE, Índice de Comportamiento Energético del hogar

Cada kilovatio que ahorra un hogar es agua que se queda en el embalse.

Solución para el reto **"Inteligencia energética del hogar"** de la Hackatón Innóvate Grupo EPM 2026.

Equipo: José Elías Díaz Marín y Yader Alejandro Vega Sabogal.

## Qué hace

1. **Perfiles de consumo:** lee cómo y cuándo consume cada hogar, agrupando la forma promedio de sus semanas de consumo (modelo no supervisado). Estima su consumo permanente y las señales de sus usos: permanente, iluminación, alta potencia y motores.
2. **Salud de pago:** estima el riesgo de mora de la próxima factura (mora = más de 15 días de atraso). Es un modelo supervisado, validado con meses posteriores y con hogares que no vio, y comparado con una regla simple que marca el mismo número de facturas.
3. **ICE:** un puntaje de 0 a 100 por hogar, con subíndices interpretables y pesos justificados por el impacto de cada palanca.
4. **Portafolio sugerido:** hasta 3 productos por hogar, cada uno con la señal de consumo que lo origina y su ahorro en kWh y pesos.
   - **Riesgo alto:** reciben primero prepago con crédito y eficiencia. La ruta solar les queda como siguiente paso, cuando su riesgo baje.
   - **Riesgo bajo:** paneles (con batería si consumen más de noche) o solar comunitaria si su consumo es bajo.
   - **Prepago:** se simula día a día con el consumo real de cada hogar (`ice/prepago.py`). El caso base no supone que baje el consumo.
   - **Plan Renueve:** dice cuánto puede costar el cambio de equipos para que lo pague su propio ahorro.
5. **Capa digital** (`ice/coach.py`, propuestas fuera del catálogo): la misma mecánica del prepago (meta, alerta y premio) sin cambiar la forma de pago.
   - **Coach hídrico, para todos:** semáforo de embalses, comparación con hogares eficientes parecidos y alerta de mitad de mes.
   - **Billetera energética, para quien pide control:** presupuesto en pesos con alertas al 50, 80 y 100 %.
6. **Estrategia ante El Niño:** plan por hogar y aporte agregado (MW evitados en punta, GWh ahorrados, agua y clientes en riesgo por alza tarifaria), con escenarios de adopción.
   - Va por capas: plan medido, + coach para todos, + efecto del prepago.
   - Cada capa se aplica sobre lo que deja la anterior, así que el mismo kWh no se cuenta dos veces.

El planteamiento completo está en [docs/01-problema.md](docs/01-problema.md).

## Los datos

Los datos reales del reto **no están en este repositorio**: son datos anonimizados de EPM que no se pueden publicar. Para que todo sea reproducible, el repo trae un generador de **datos sintéticos con las mismas columnas**, calibrado con la curva promedio que publica el reto.

## Cómo correrlo

Requiere [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python -m ice.sintetico                          # genera data/sintetico/
uv run python -m ice.pipeline --datos data/sintetico    # resultados en salidas/sintetico/
uv run streamlit run app/tablero.py                     # tablero en http://localhost:8501
uv run pytest
uv run python -m ice.escala --hogares 22 110 220            # prueba de escala (hogares por minuto)
uv run jupyter execute --inplace notebooks/ice_de_punta_a_punta.ipynb   # vuelve a ejecutar el notebook
```

El notebook [`notebooks/ice_de_punta_a_punta.ipynb`](notebooks/ice_de_punta_a_punta.ipynb) recorre todo el proceso (ETL, variables, modelos, scoring, portafolio, prepago y El Niño) sobre los datos sintéticos, y al final comprueba que da lo mismo que el pipeline. Con datos reales se ejecuta en local cambiando `DATOS`; ese notebook ejecutado no se sube al repositorio.

Con los datos reales (solo en la máquina del equipo):

```bash
# 1. Descomprimir el .zip del reto en data/raw/ (ignorado por git)
uv run python -m ice.cargar data/raw --describir   # imprime solo metadatos: archivos, columnas, tipos, conteos
uv run python -m ice.pipeline --datos data/raw      # resultados en salidas/real/ (ignorado por git)
uv run streamlit run app/tablero.py                 # abre salidas/real/ primero; solo en local, nunca publicado
```

Si `portafolio.csv` no está junto a los datos, se toma de la carpeta de arriba (se publicó aparte del .zip).

### Con Docker (un solo comando)

```bash
docker build -t embalse-en-casa .
docker run --rm -p 8501:8501 embalse-en-casa              # genera los sintéticos, corre todo y abre http://localhost:8501
docker run --rm embalse-en-casa uv run pytest -q          # las pruebas
```

La imagen no lleva datos de EPM: `.dockerignore` deja por fuera las carpetas de datos, de resultados y `privado/`.

- El primer build tarda unos 4 minutos y deja una imagen de unos 1,5 GB.
- Si el puerto 8501 está ocupado, usa `-p 8502:8501` y abre <http://localhost:8502>. La terminal seguirá diciendo 8501, que es el puerto de adentro del contenedor.
- En el contenedor se saltan 2 pruebas: las del hook que protege los datos mientras se trabaja con Claude, que no va en la imagen.
- Las cifras del contenedor salen de los datos sintéticos, así que no son las del pitch. Por ejemplo, los hogares sintéticos varían menos que los reales y el piloto pide menos hogares. Las cifras con los datos reales van en el reporte de los documentos adicionales.

### Levantar el tablero, paso a paso

1. **Resultados primero.** El tablero no calcula nada: lee la carpeta que escribe el pipeline. Después de cualquier cambio de código o de datos, vuelve a correr `uv run python -m ice.pipeline --datos data/raw` (o `--datos data/sintetico`).
2. **Levántalo:** `uv run streamlit run app/tablero.py`. Abre <http://localhost:8501> en el navegador. Si no abre solo, copia la dirección que imprime la terminal.
3. **Elige la carpeta** en el selector "Resultados": `salidas/real` (aparece primero si existe) o `salidas/sintetico`. Para forzar una sola carpeta: `ICE_RESULTADOS=$PWD/salidas/sintetico uv run streamlit run app/tablero.py`.
4. **Para grabar el video,** abre directo una pestaña con `?pestana=` en la dirección. Por ejemplo, <http://localhost:8501/?pestana=El%20Niño>.
5. **Para apagarlo,** `Ctrl+C` en la terminal.

Para los **documentos adicionales** de la entrega: `uv run python -m app.reporte --resultados salidas/real` escribe `reporte.html` en esa carpeta (tabla del ICE, El Niño por capas, argumento de la mora, una ficha por hogar y supuestos). Se abre en el navegador y se guarda como PDF con Ctrl+P. No se sube al repositorio.

Corre solo en tu máquina y sin telemetría. Con datos reales no se publica. El video es público, así que de los datos reales se muestran solo agregados; la ficha de un hogar, mejor con uno sintético.

## El tablero

`app/tablero.py` lee solo los resultados del pipeline y está pensado para decidir:

- **Resumen y prioridades:** mapa ahorro × riesgo de mora con cuatro jugadas (ofrecer ahorro, ahorro que protege, acompañar el pago, mantener). La vista "Por eje" muestra cada variable por separado con los cortes que usa el código, y debajo está cómo se calcula cada una: la fórmula del modelo de mora, sus variables, el desglose por hogar, la calibración y qué tanto acierta cada corte de "riesgo alto".
- **Ficha del hogar:** ICE, subíndices, en qué y cuándo consume, plan de hasta 3 productos y riesgo si sube la tarifa.
- **El Niño:** calculadora de MW, GWh y agua por adopción, hogares y meses; qué producto aporta más; clientes en riesgo por alza.
- **Prepago:** el plan para los hogares de riesgo alto (recarga de su meta, alerta, crédito de energía, exceso a tarifa × factor de la CREG y premio por cumplir la meta), simulado con su consumo diario y con controles para cada supuesto.
- **Portafolio, ICE, Exploración y Rigor:** quién recibe qué, tabla del ICE, correlaciones, modelo contra la regla simple y supuestos por confirmar.

Corre en `localhost`, sin telemetría (`.streamlit/config.toml`). Con datos reales no se publica.

## Estructura

```
ice/            paquete: carga, calidad, variables, perfiles, usos, pago, índice, portafolio, El Niño
tests/          pruebas sobre datos sintéticos
docs/           planteamiento y plan de trabajo
app/            tablero para tomar decisiones (Streamlit, solo local)
notebooks/      notebook de punta a punta, ejecutado sobre los datos sintéticos
```

## Uso de IA

Los términos de la hackatón (§13) permiten herramientas de IA siempre que su uso se identifique. Lo declaramos así:

- **Herramienta:** Claude Code (Anthropic), como asistente de programación.
- **Para qué:** estructura del proyecto, generador de datos sintéticos, código del pipeline, tablero, pruebas, documentación y guion del video.
- **Sin datos de EPM:** el asistente nunca recibió datos de EPM. Trabajó solo con datos sintéticos, con metadatos (nombres de columnas, conteos y errores sin valores) y con agregados de toda la muestra que le pasó el equipo (métricas del modelo y totales de impacto, las mismas cifras que salen en el video). Un hook de Claude Code ([.claude/hooks/bloquear-datos-reales.py](.claude/hooks/bloquear-datos-reales.py)) bloquea cualquier acceso del asistente a los datos reales y a los resultados calculados con ellos.
- **Edición del video:** herramientas locales con IA: Whisper para los subtítulos y ACE-Step para la música instrumental.
- **Lo que hizo el equipo:** el análisis de los datos reales, las decisiones de modelado y la defensa técnica.

Librerías de terceros: pandas, NumPy, scikit-learn, SciPy, Plotly, Streamlit, Matplotlib, holidays (ver `pyproject.toml`).
