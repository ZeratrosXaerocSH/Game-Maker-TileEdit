"""Puente entre el editor abierto y la CLI a través de archivos en .editor_tiles/.

No usa la red, así que funciona aunque el agente de IA trabaje en un entorno aislado:
- El editor deja en sesion.json la sala, la capa, la selección y el cursor de la pestaña abierta.
- La CLI deja órdenes («enfocar», «abrir», «aviso») en ordenes/; el servidor las recoge y el editor las ejecuta.
"""

import json
import time
from uuid import uuid4

from proyecto import escribir_atomico

VIGENCIA_SESION = 12   # segundos sin noticias del editor para darlo por cerrado
VIGENCIA_ORDEN = 30    # una orden más antigua ya no tiene sentido


def escribir_sesion(proyecto, sesion):
    proyecto.datos.mkdir(exist_ok=True)
    datos = json.dumps({"hora": time.time(), "sesion": sesion}, ensure_ascii=False)
    escribir_atomico(proyecto.datos / "sesion.json", datos.encode("utf-8"))


def leer_sesion(proyecto):
    try:
        datos = json.loads((proyecto.datos / "sesion.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"sesion": {}, "segundos": None, "activa": False}
    edad = time.time() - float(datos.get("hora", 0))
    sesion = datos.get("sesion") if isinstance(datos.get("sesion"), dict) else {}
    return {"sesion": sesion, "segundos": round(edad, 1),
            "activa": edad < VIGENCIA_SESION and bool(sesion.get("sala"))}


def enviar_orden(proyecto, orden):
    carpeta = proyecto.datos / "ordenes"
    carpeta.mkdir(parents=True, exist_ok=True)
    datos = json.dumps({**orden, "hora": time.time()}, ensure_ascii=False)
    escribir_atomico(carpeta / f"{time.time_ns()}-{uuid4().hex[:6]}.json", datos.encode("utf-8"))


def recoger_ordenes(proyecto):
    carpeta = proyecto.datos / "ordenes"
    if not carpeta.is_dir():
        return []
    ordenes = []
    for archivo in sorted(carpeta.glob("*.json")):
        try:
            orden = json.loads(archivo.read_text(encoding="utf-8"))
            if time.time() - float(orden.get("hora", 0)) < VIGENCIA_ORDEN:
                ordenes.append(orden)
        except (OSError, ValueError, AttributeError):
            pass
        archivo.unlink(missing_ok=True)
    return ordenes
