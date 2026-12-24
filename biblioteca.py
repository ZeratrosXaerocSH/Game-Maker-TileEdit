"""Reglas de autotile y sellos guardados, compartidos por el editor y la CLI.

Se guardan en .editor_tiles/biblioteca.json, dentro del proyecto, para que viajen con él.
"""

import json
from uuid import uuid4

from proyecto import ErrorProyecto, MASCARA_INDICE, escribir_atomico

VACIA = {"version": 1, "reglas": [], "sellos": []}


def _texto(valor, campo):
    if not isinstance(valor, str) or not valor.strip() or len(valor) > 80:
        raise ErrorProyecto(f"El campo {campo} debe ser un texto de 1 a 80 caracteres.")
    return valor.strip()


def _entero(valor, campo, minimo=0, maximo=(1 << 32) - 1):
    if type(valor) is not int or not minimo <= valor <= maximo:
        raise ErrorProyecto(f"El campo {campo} no es válido.")
    return valor


def validar_regla(regla, tilesets=None):
    limpia = {
        "id": _texto(regla.get("id") or str(uuid4()), "id"),
        "name": _texto(regla.get("name"), "name"),
        "tileset": _texto(regla.get("tileset"), "tileset"),
        "base": _entero(regla.get("base"), "base", 1, MASCARA_INDICE),
        "variants": regla.get("variants"),
    }
    variantes = limpia["variants"]
    if not isinstance(variantes, list) or len(variantes) != 16:
        raise ErrorProyecto("Una regla de autotile necesita 16 variantes.")
    limpia["variants"] = [_entero(v, "variants", 0, MASCARA_INDICE) for v in variantes]
    if tilesets and limpia["tileset"] in tilesets:
        cuenta = tilesets[limpia["tileset"]]["count"]
        if any(v >= cuenta for v in [limpia["base"], *limpia["variants"]]):
            raise ErrorProyecto("La regla usa tiles que no están en su Tile Set.")
    return limpia


def validar_sello(sello):
    ancho = _entero(sello.get("width"), "width", 1, 512)
    alto = _entero(sello.get("height"), "height", 1, 512)
    capas = sello.get("layers")
    if not isinstance(capas, list) or not 1 <= len(capas) <= 32:
        raise ErrorProyecto("Un sello necesita entre 1 y 32 capas.")
    limpias = []
    for capa in capas:
        celdas = capa.get("cells")
        if not isinstance(celdas, list) or len(celdas) != ancho * alto:
            raise ErrorProyecto("Las celdas del sello no coinciden con su tamaño.")
        limpias.append({
            "tileset": _texto(capa.get("tileset"), "tileset"),
            "layer": _texto(capa.get("layer") or capa.get("tileset"), "layer"),
            "cells": [_entero(v, "cells") for v in celdas],
        })
    return {
        "id": _texto(sello.get("id") or str(uuid4()), "id"),
        "name": _texto(sello.get("name"), "name"),
        "width": ancho, "height": alto, "layers": limpias,
    }


class Biblioteca:
    def __init__(self, proyecto):
        self.proyecto = proyecto
        self.ruta = proyecto.biblioteca_ruta

    def firma(self):
        try:
            info = self.ruta.stat()
        except OSError:
            return "vacia"
        return f"{info.st_mtime_ns}:{info.st_size}"

    def leer(self):
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return json.loads(json.dumps(VACIA))
        except (OSError, ValueError) as exc:
            raise ErrorProyecto(f"No se pudo leer biblioteca.json: {exc}") from exc
        datos.setdefault("reglas", [])
        datos.setdefault("sellos", [])
        return datos

    def documento(self):
        datos = self.leer()
        return {"firma": self.firma(), "reglas": datos["reglas"], "sellos": datos["sellos"]}

    def _escribir(self, datos):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        texto = json.dumps(datos, ensure_ascii=False, indent=1)
        escribir_atomico(self.ruta, (texto + "\n").encode("utf-8"))

    def aplicar(self, accion, tilesets=None):
        tipo = accion.get("accion")
        with self.proyecto.bloqueo():
            datos = self.leer()
            if tipo == "guardar_regla":
                regla = validar_regla(accion.get("regla") or {}, tilesets)
                datos["reglas"] = [r for r in datos["reglas"] if r["id"] != regla["id"]] + [regla]
            elif tipo == "quitar_regla":
                datos["reglas"] = [r for r in datos["reglas"] if r["id"] != accion.get("id")]
            elif tipo == "importar_reglas":
                conocidas = {r["id"] for r in datos["reglas"]}
                for regla in accion.get("reglas") or []:
                    try:
                        regla = validar_regla(regla, tilesets)
                    except ErrorProyecto:
                        continue
                    if regla["id"] not in conocidas:
                        datos["reglas"].append(regla)
                        conocidas.add(regla["id"])
            elif tipo == "guardar_sello":
                sello = validar_sello(accion.get("sello") or {})
                repetido = next((s for s in datos["sellos"] if s["id"] != sello["id"]
                                 and s["name"].casefold() == sello["name"].casefold()), None)
                if repetido:
                    raise ErrorProyecto(f"Ya hay un sello llamado «{sello['name']}».")
                datos["sellos"] = [s for s in datos["sellos"] if s["id"] != sello["id"]] + [sello]
            elif tipo == "quitar_sello":
                datos["sellos"] = [s for s in datos["sellos"] if s["id"] != accion.get("id")]
            else:
                raise ErrorProyecto("Acción de biblioteca desconocida.")
            self._escribir(datos)
        return self.documento()

    def buscar(self, tipo, nombre):
        """Busca una regla o un sello por nombre (sin distinguir mayúsculas) o por id."""
        for entrada in self.leer()[tipo]:
            if entrada["id"] == nombre or entrada["name"].casefold() == nombre.casefold():
                return entrada
        disponibles = ", ".join(e["name"] for e in self.leer()[tipo]) or "ninguno"
        raise ErrorProyecto(f"No existe «{nombre}». Disponibles: {disponibles}.", 404)
