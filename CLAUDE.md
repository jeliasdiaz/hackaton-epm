# CLAUDE.md — hackaton-epm

Hackatón Innóvate Grupo EPM 2026 (1 al 4 de diciembre). Reto: Índice de Comportamiento Energético (ICE) por hogar. El problema está en [docs/01-problema.md](docs/01-problema.md); el cronograma y el reparto, en [docs/02-plan-de-trabajo.md](docs/02-plan-de-trabajo.md).

**Entrega: jueves 3 de diciembre antes de las 10:00 a. m.** (pitch de 3 min en YouTube + link del repo).

## Regla 1: Claude no ve los datos reales (modo ciego)

Los términos de la hackatón (§13) dicen: *"No se autoriza ingresar datos reservados suministrados por EPM en servicios externos sin aprobación expresa."* Claude es un servicio externo.

- **Nunca** leer, listar contenido, buscar ni publicar nada en `data/` ni en `salidas/`, salvo `data/sintetico/`, `data/externos/` y `salidas/sintetico/`. Los CSV reales van en `data/raw/` y sus resultados en `salidas/real/`, pero la regla cubre cualquier otra carpeta. Un hook (lista blanca) y reglas deny en `.claude/settings.json` lo bloquean, pero la regla vale aunque fallen.
- Claude trabaja y prueba todo sobre `data/sintetico/`, generado con `ice.sintetico`.
- Lo real lo corre el equipo en su máquina y le pega a Claude solo metadatos. **Regla corta:** si lo mostrarían en el video de YouTube, se puede pegar; si es una fila del CSV, no.
  - Sí: nombres de columnas, tipos, conteos, % de vacíos, checks pass/fail, trazas de error sin valores, métricas del modelo y agregados de toda la muestra.
  - No: filas, valores de un hogar ni archivos.
- No guardar en la memoria de Claude nada derivado de los datos.
- Si la organización da aprobación expresa, se levanta esta regla y se anota en el README.

## Convenciones

- **Idioma:** todo en español (docs, notebook, commits, nombres del dominio como `hogar`, `factura`, `mora`).
- **Git:** commits pequeños directo a `main`, sin atribución a Claude. Push solo cuando el equipo lo pida.
- **Uso de IA:** la sección "Uso de IA" del README se mantiene al día (la exigen los términos).
- **Estrategia frente al jurado:** va en `privado/` (ignorado por git), nunca en archivos versionados. El repo se les entrega.

## Comandos

```bash
uv sync                                                 # dependencias
uv run python -m ice.sintetico                          # genera data/sintetico (22 hogares × 18 meses)
uv run python -m ice.pipeline --datos data/sintetico    # todo el proceso → salidas/sintetico
uv run streamlit run app/tablero.py                     # tablero local (lee salidas/)
uv run pytest                                           # pruebas
```
