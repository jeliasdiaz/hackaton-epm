# Embalse en casa · ICE. Un solo comando para ver todo con datos sintéticos:
#   docker build -t embalse-en-casa .
#   docker run --rm -p 8501:8501 embalse-en-casa          → abre http://localhost:8501
#   docker run --rm embalse-en-casa uv run pytest -q       → las pruebas
# La imagen no lleva datos de EPM: .dockerignore deja fuera data/, salidas/ y privado/.
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/

WORKDIR /app
# UV_NO_CACHE: la caché de uv no sirve dentro de la imagen y pesaba unos 700 MB
ENV UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1

# Primero las dependencias (se cachean mientras no cambie uv.lock), luego el código
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project
COPY . .
RUN uv sync --frozen

EXPOSE 8501
ENTRYPOINT ["sh", "docker/arrancar.sh"]
