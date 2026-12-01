import pytest

from ice import calidad, sintetico
from ice.cargar import normalizar


@pytest.fixture(scope="session")
def tablas():
    """22 hogares × 14 meses sintéticos, sucios a propósito, ya normalizados."""
    return normalizar(sintetico.generar_tablas(n_hogares=22, meses=14, semilla=7, sucio=True))


@pytest.fixture(scope="session")
def ami_limpio(tablas):
    ami, _ = calidad.limpiar_ami(tablas["ami"])
    return ami
