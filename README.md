# ICE · Índice de Comportamiento Energético del hogar

Solución para el reto **"Inteligencia energética del hogar"** de la Hackatón Innóvate Grupo EPM 2026.

Equipo: José Elías Díaz Marín y Yader Alejandro Vega Sabogal.

## Qué hace

1. **Perfiles de consumo:** lee cómo y cuándo consume cada hogar, agrupando la forma promedio de sus semanas de consumo (modelo no supervisado). Estima su consumo permanente y las señales de sus usos: permanente, iluminación, alta potencia y motores.
2. **Salud de pago:** estima la probabilidad de mora de la próxima factura (modelo supervisado, validado con meses posteriores y con hogares que el modelo no vio).
3. **ICE:** un puntaje de 0 a 100 por hogar, con subíndices interpretables y pesos justificados por el impacto de cada palanca.
4. **Portafolio sugerido:** hasta 3 productos por hogar, cada uno con la señal de consumo que lo origina y su ahorro en kWh y pesos.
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
uv run pytest
```

Con los datos reales (solo en la máquina del equipo):

```bash
# 1. Descomprimir el .zip del reto en data/raw/ (ignorado por git)
uv run python -m ice.cargar data/raw --describir   # imprime solo metadatos: archivos, columnas, tipos, conteos
uv run python -m ice.pipeline --datos data/raw      # resultados en salidas/real/ (ignorado por git)
```

## Estructura

```
ice/            paquete: carga, calidad, variables, perfiles, usos, pago, índice, portafolio, El Niño
tests/          pruebas sobre datos sintéticos
docs/           planteamiento y plan de trabajo
app/            dashboard (Streamlit, local) · por construir
notebooks/      notebook de punta a punta · por construir
```

## Uso de IA

Los términos de la hackatón (§13) permiten herramientas de IA siempre que su uso se identifique. Lo declaramos así:

- **Herramienta:** Claude Code (Anthropic), como asistente de programación.
- **Para qué:** estructura del proyecto, generador de datos sintéticos, código del pipeline, pruebas y documentación.
- **Sin datos de EPM:** el asistente nunca recibió datos de EPM. Trabajó solo con datos sintéticos y con metadatos (nombres de columnas, conteos y errores sin valores). Un hook de Claude Code ([.claude/hooks/bloquear-datos-reales.py](.claude/hooks/bloquear-datos-reales.py)) bloquea cualquier acceso del asistente a los datos reales y a los resultados calculados con ellos.
- **Lo que hizo el equipo:** el análisis de los datos reales, las decisiones de modelado y la defensa técnica.

Librerías de terceros: pandas, NumPy, scikit-learn, Plotly, Streamlit, holidays (ver `pyproject.toml`).
