"""Esquema canónico: los nombres de tablas y columnas con los que trabaja todo el paquete.

Los datos reales llegan con otros nombres; `ice.cargar` los traduce a este esquema.
"""
from __future__ import annotations

import pandas as pd

# tabla -> (columnas obligatorias, columnas opcionales)
ESQUEMA: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "hogares": (("id_hogar",), ("estrato", "municipio", "prepago", "usa_app")),
    "ami": (("id_hogar", "ts", "kwh"), ("kvarh", "corriente_a", "voltaje_v", "kwh_exportada")),
    "facturas": (
        ("id_hogar", "periodo", "fecha_vencimiento", "kwh_facturado", "valor_cop"),
        ("fecha_emision", "tarifa_cop_kwh", "subsidio_cop", "contribucion_cop", "estado"),
    ),
    "pagos": (("id_hogar", "periodo", "dias_mora"), ("fecha_pago", "valor_pagado_cop")),
    "notificaciones": (("id_hogar", "ts", "tipo"), ()),
    "portafolio": (("id_producto", "nombre", "senal"), ("descripcion",)),
}

TABLAS = tuple(ESQUEMA)
TABLAS_OBLIGATORIAS = ("ami", "facturas", "pagos")


def validar(tablas: dict[str, pd.DataFrame]) -> None:
    """Falla con un mensaje claro si falta una tabla o una columna obligatoria.

    El mensaje solo nombra tablas y columnas (metadatos), nunca valores.
    """
    problemas = []
    for tabla in TABLAS_OBLIGATORIAS:
        if tabla not in tablas:
            problemas.append(f"falta la tabla '{tabla}'")
    for tabla, df in tablas.items():
        if tabla not in ESQUEMA:
            continue
        obligatorias, _ = ESQUEMA[tabla]
        faltan = [c for c in obligatorias if c not in df.columns]
        if faltan:
            problemas.append(f"'{tabla}' no tiene: {', '.join(faltan)}")
    if problemas:
        raise ValueError("El esquema no cuadra: " + "; ".join(problemas))
