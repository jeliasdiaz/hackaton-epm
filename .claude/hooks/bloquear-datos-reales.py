#!/usr/bin/env python3
"""Hook PreToolUse: impide que Claude lea, mueva o publique los datos reales de EPM.

Los términos de la hackatón (§13) no autorizan ingresar datos reservados de EPM en
servicios externos sin aprobación expresa, y Claude es un servicio externo.

Funciona como lista blanca: dentro de data/ solo se tocan data/sintetico y
data/externos, y dentro de salidas/ solo salidas/sintetico. Cualquier otra carpeta
(data/raw, salidas/real o la que sea) se bloquea, para que la protección no dependa
de dónde se descompriman los datos reales.

- Edit/Write/NotebookEdit: solo se revisa la ruta del archivo, porque el código y la
  documentación pueden *mencionar* data/raw sin leer nada.
- Cualquier otra herramienta (Bash, Read, Grep, Glob, Artifact...): se revisa todo
  el input.

Sale con código 2 (bloquea la llamada) y explica el motivo por stderr.
"""
import json
import re
import sys

# data/<carpeta> o salidas/<carpeta> fuera de la lista blanca. El (?<!...) evita falsos
# positivos como "metadata/"; excluir "/" al final impide colarse con "data//...".
PROHIBIDO = re.compile(
    r"(?<![\w.-])data[/\\]+(?!(?:sintetico|externos)\b)[^\s\"'/\\]"
    r"|(?<![\w.-])salidas[/\\]+(?!sintetico\b)[^\s\"'/\\]",
    re.IGNORECASE,
)
SOLO_RUTA = {"Edit", "Write", "NotebookEdit", "MultiEdit"}
CAMPOS_RUTA = ("file_path", "notebook_path", "path")

try:
    evento = json.load(sys.stdin)
except Exception:
    sys.exit(0)  # sin JSON no hay nada que revisar

herramienta = evento.get("tool_name", "")
entrada = evento.get("tool_input") or {}

if herramienta in SOLO_RUTA:
    revisar = " ".join(str(entrada.get(campo, "")) for campo in CAMPOS_RUTA)
else:
    revisar = json.dumps(entrada, ensure_ascii=False)

if PROHIBIDO.search(revisar):
    print(
        "Bloqueado: dentro de data/ y salidas/ Claude solo toca data/sintetico, "
        "data/externos y salidas/sintetico. Lo demás puede tener datos reales de EPM, y "
        "los términos de la hackatón (§13) no permiten ingresarlos en servicios externos. "
        "Si hace falta algo de los datos reales, pídele al equipo que corra el comando en "
        "su máquina y pegue solo metadatos (columnas, tipos, conteos, errores sin valores, "
        "métricas).",
        file=sys.stderr,
    )
    sys.exit(2)

sys.exit(0)
