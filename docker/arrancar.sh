#!/bin/sh
# Arranque del contenedor.
# - Sin argumentos: genera los datos sintéticos, corre el pipeline y levanta el tablero en el puerto 8501.
# - Con argumentos: los corre tal cual (por ejemplo: uv run pytest -q).
# - DATOS cambia la carpeta de entrada; el equipo la monta desde su máquina y nunca queda en la imagen.
set -e

if [ "$#" -gt 0 ]; then
    exec "$@"
fi

DATOS="${DATOS:-data/sintetico}"
if [ "$DATOS" = "data/sintetico" ] && [ ! -f data/sintetico/ami.csv ]; then
    uv run python -m ice.sintetico
fi
uv run python -m ice.pipeline --datos "$DATOS"
# browser.serverAddress: sin él, Streamlit le pregunta a un servicio externo la IP pública de la máquina y la
# imprime en la terminal (no debe salir en un video ni en un log)
exec uv run streamlit run app/tablero.py --server.address 0.0.0.0 --server.port 8501 --server.headless true \
    --browser.serverAddress localhost
