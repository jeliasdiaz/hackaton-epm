# ICE · Índice de Comportamiento Energético del hogar

Solución para el reto **"Inteligencia energética del hogar"** de la Hackatón Innóvate Grupo EPM 2026.

Equipo: José Elías Díaz Marín y Yader Alejandro Vega Sabogal.

## Qué hace

1. **Perfiles de consumo:** lee cómo y cuándo consume cada hogar, agrupando la forma promedio de sus semanas de consumo (modelo no supervisado). Estima su consumo permanente y las señales de sus usos: permanente, iluminación, alta potencia y motores.
2. **Salud de pago:** estima la probabilidad de mora de la próxima factura (modelo supervisado, validado con meses posteriores y con hogares que el modelo no vio).
3. **ICE:** un puntaje de 0 a 100 por hogar, con subíndices interpretables y pesos justificados por el impacto de cada palanca.
4. **Portafolio sugerido:** hasta 3 productos por hogar, cada uno con la señal de consumo que lo origina y su ahorro en kWh y pesos. Los hogares de riesgo alto reciben primero prepago con crédito y eficiencia; los de riesgo bajo, paneles (con batería si consumen más de noche) o solar comunitaria si su consumo es bajo. El prepago se simula día a día con el consumo real de cada hogar (`ice/prepago.py`).
5. **Estrategia ante El Niño:** plan por hogar y aporte agregado (MW evitados en punta, GWh ahorrados y clientes en riesgo por alza tarifaria), con escenarios de adopción.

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
- **Para qué:** estructura del proyecto, generador de datos sintéticos, código del pipeline, tablero, pruebas y documentación.
- **Sin datos de EPM:** el asistente nunca recibió datos de EPM. Trabajó solo con datos sintéticos y con metadatos (nombres de columnas, conteos y errores sin valores). Un hook de Claude Code ([.claude/hooks/bloquear-datos-reales.py](.claude/hooks/bloquear-datos-reales.py)) bloquea cualquier acceso del asistente a los datos reales y a los resultados calculados con ellos.
- **Lo que hizo el equipo:** el análisis de los datos reales, las decisiones de modelado y la defensa técnica.

Librerías de terceros: pandas, NumPy, scikit-learn, SciPy, Plotly, Streamlit, Matplotlib, holidays (ver `pyproject.toml`).
