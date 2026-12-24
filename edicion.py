"""Edición de salas sin navegador: la usa la CLI y comparte el guardado con el editor.

Coordenadas:
- En la sala, las celdas son «x,y» (columna, fila) de la cuadrícula de la capa.
- En un Tile Set, un tile es «col,fila» de su hoja, «#índice», o «vacio».
  Un sufijo «:m», «:f» o «:r» (combinables) lo refleja, voltea o gira 90°.
- Una zona son dos esquinas incluidas «x0,y0,x1,y1», «todo» o «seleccion»
  (la selección que tengas marcada en el editor abierto).
"""

from collections import defaultdict, deque
from itertools import accumulate
from math import isfinite
import random
import re

from biblioteca import Biblioteca
from proyecto import ErrorProyecto, MASCARA_INDICE

ESPEJO, VOLTEO, GIRO = 1 << 28, 1 << 29, 1 << 30
BANDERAS = {"m": ESPEJO, "f": VOLTEO, "r": GIRO}
VECINOS = ((0, -1, 1), (1, 0, 2), (0, 1, 4), (-1, 0, 8))


def indice(valor):
    return valor & MASCARA_INDICE


def numeros(texto, cantidad, que):
    if isinstance(texto, (list, tuple)):
        valores = list(texto)
    else:
        valores = [p for p in re.split(r"[,\s]+", str(texto).strip()) if p]
    if len(valores) != cantidad:
        raise ErrorProyecto(f"{que} necesita {cantidad} números separados por comas: «{texto}».")
    try:
        return [int(v) for v in valores]
    except (TypeError, ValueError):
        raise ErrorProyecto(f"{que} sólo admite números enteros: «{texto}».") from None


class Sesion:
    def __init__(self, proyecto, sala, editor=None, semilla=None):
        self.proyecto = proyecto
        self.resumen, self.tilesets = proyecto.abrir_sala(sala)
        if self.resumen["readOnly"]:
            raise ErrorProyecto("Las capas de esta sala se heredan de otra sala y no se pueden editar.")
        self.capas = [dict(c, cells=list(c["cells"])) for c in self.resumen["layers"]]
        self.editor = editor or {}
        self.biblioteca = Biblioteca(proyecto)
        self.azar = random.Random(semilla)
        self.cambiadas = defaultdict(set)
        self.estructura = False

    # ----- búsquedas ----------------------------------------------------------
    @property
    def nombre(self):
        return self.resumen["name"]

    def capa(self, nombre):
        if nombre is None and self.editor.get("sala") == self.nombre and self.editor.get("capa"):
            nombre = self.editor["capa"]
        for capa in self.capas:
            if nombre is not None and capa["name"].casefold() == str(nombre).casefold():
                return capa
        disponibles = ", ".join(c["name"] for c in self.capas) or "ninguna"
        raise ErrorProyecto(f"La sala {self.nombre} no tiene la capa «{nombre}». Capas: {disponibles}.", 404)

    def tileset(self, capa_o_id):
        ident = capa_o_id["tileset"] if isinstance(capa_o_id, dict) else capa_o_id
        if ident not in self.tilesets:
            raise ErrorProyecto(f"No existe el Tile Set «{ident}».", 404)
        return self.tilesets[ident]

    # ----- lectura de argumentos ----------------------------------------------
    def tile(self, spec, tileset):
        """Convierte «col,fila», «#n», «vacio» o un entero en un valor de celda."""
        if isinstance(spec, int):
            return spec
        texto = str(spec).strip().lower()
        banderas = 0
        if ":" in texto:
            texto, sufijo = texto.rsplit(":", 1)
            for letra in sufijo:
                if letra not in BANDERAS:
                    raise ErrorProyecto(f"Transformación desconocida «{letra}». Usa m, f o r.")
                banderas |= BANDERAS[letra]
        if texto in ("vacio", "vacío", ".", "0", "#0"):
            return 0
        if texto.startswith("#"):
            numero = int(texto[1:])
        else:
            col, fila = numeros(texto, 2, "Un tile")
            if not (0 <= col < tileset["columns"] and 0 <= fila < tileset["rows"]):
                raise ErrorProyecto(f"El tile {col},{fila} está fuera de {tileset['id']} "
                                    f"({tileset['columns']}×{tileset['rows']} celdas).")
            numero = fila * tileset["columns"] + col
        if not 0 < numero < tileset["count"]:
            raise ErrorProyecto(f"El tile #{numero} no existe en {tileset['id']} (la celda 0 es la vacía).")
        return numero | banderas

    def eleccion(self, spec, tileset):
        """Un tile o una mezcla «a*3|b*1»: devuelve una función que elige el valor de cada celda."""
        if isinstance(spec, list):
            opciones = [(self.tile(o["tile"] if isinstance(o, dict) else o, tileset),
                         float(o.get("peso", 1)) if isinstance(o, dict) else 1.0) for o in spec]
        elif isinstance(spec, str) and "|" in spec:
            opciones = []
            for parte in spec.split("|"):
                nombre, _, peso = parte.partition("*")
                opciones.append((self.tile(nombre, tileset), float(peso or 1)))
        else:
            valor = self.tile(spec, tileset)
            return lambda: valor
        if not opciones or any(not isfinite(peso) or peso <= 0 for _, peso in opciones):
            raise ErrorProyecto("Una mezcla necesita al menos un tile y pesos positivos y finitos.")
        valores = [v for v, _ in opciones]
        acumulados = list(accumulate(p for _, p in opciones))
        if not isfinite(acumulados[-1]):
            raise ErrorProyecto("La suma de los pesos de la mezcla es demasiado grande.")
        return lambda: self.azar.choices(valores, cum_weights=acumulados)[0]

    def zona(self, spec, capa):
        if spec in (None, "todo"):
            return 0, 0, capa["columns"] - 1, capa["rows"] - 1
        if spec in ("seleccion", "selección"):
            sel = self.editor.get("seleccion") if self.editor.get("sala") == self.nombre else None
            if not sel:
                raise ErrorProyecto("El editor no tiene ninguna zona seleccionada en esta sala.")
            spec = (sel["x"], sel["y"], sel["x"] + sel["ancho"] - 1, sel["y"] + sel["alto"] - 1)
        x0, y0, x1, y1 = numeros(spec, 4, "Una zona")
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        if x1 < 0 or y1 < 0 or x0 >= capa["columns"] or y0 >= capa["rows"]:
            raise ErrorProyecto(f"La zona {spec} queda fuera de la capa ({capa['columns']}×{capa['rows']}).")
        return max(0, x0), max(0, y0), min(capa["columns"] - 1, x1), min(capa["rows"] - 1, y1)

    def punto(self, spec):
        if spec == "cursor":
            cursor = self.editor.get("cursor") if self.editor.get("sala") == self.nombre else None
            if not cursor:
                raise ErrorProyecto("El editor no tiene el cursor sobre esta sala.")
            return cursor["x"], cursor["y"]
        return tuple(numeros(spec, 2, "Una posición"))

    def puntos(self, spec):
        if isinstance(spec, list) and spec and isinstance(spec[0], (list, tuple, str)):
            return [self.punto(p) for p in spec]
        if isinstance(spec, str) and ";" in spec:
            return [self.punto(p) for p in spec.split(";") if p.strip()]
        return [self.punto(spec)]

    # ----- celdas ---------------------------------------------------------------
    def leer(self, capa, x, y):
        if 0 <= x < capa["columns"] and 0 <= y < capa["rows"]:
            return capa["cells"][y * capa["columns"] + x]
        return None

    def poner(self, capa, x, y, valor):
        if not (0 <= x < capa["columns"] and 0 <= y < capa["rows"]):
            return False
        i = y * capa["columns"] + x
        valor = valor if indice(valor) else 0
        if capa["cells"][i] == valor:
            return False
        capa["cells"][i] = valor
        self.cambiadas[capa["name"]].add(i)
        return True

    def preparar(self, capa):
        if not capa["columns"] or not capa["rows"]:
            raise ErrorProyecto(f"La capa {capa['name']} no tiene Tile Set; asígnale uno desde el editor.")

    # ----- operaciones ----------------------------------------------------------
    def ejecutar(self, op):
        if not isinstance(op, dict) or "op" not in op:
            raise ErrorProyecto("Cada operación es un objeto con el campo «op».")
        nombre = str(op["op"]).replace("-", "_")
        metodo = getattr(self, f"op_{nombre}", None)
        if metodo is None:
            raise ErrorProyecto(f"Operación desconocida «{op['op']}». Usa: {', '.join(OPERACIONES)}.")
        return metodo(op)

    def op_pintar(self, op):
        capa = self.capa(op.get("capa"))
        self.preparar(capa)
        elegir = self.eleccion(op["tile"], self.tileset(capa))
        n = sum(self.poner(capa, x, y, elegir()) for x, y in self.puntos(op["en"]))
        return f"pintar en {capa['name']}: {n} celdas"

    def op_linea(self, op):
        capa = self.capa(op.get("capa"))
        self.preparar(capa)
        elegir = self.eleccion(op["tile"], self.tileset(capa))
        (x0, y0), (x1, y1) = self.punto(op["desde"]), self.punto(op["hasta"])
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        error, n = dx + dy, 0
        while True:
            n += self.poner(capa, x0, y0, elegir())
            if (x0, y0) == (x1, y1):
                break
            doble = 2 * error
            if doble >= dy:
                error += dy
                x0 += sx
            if doble <= dx:
                error += dx
                y0 += sy
        return f"línea en {capa['name']}: {n} celdas"

    def op_rect(self, op):
        capa = self.capa(op.get("capa"))
        self.preparar(capa)
        elegir = self.eleccion(op["tile"], self.tileset(capa))
        x0, y0, x1, y1 = self.zona(op.get("zona"), capa)
        borde = op.get("borde", False)
        n = 0
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if not borde or x in (x0, x1) or y in (y0, y1):
                    n += self.poner(capa, x, y, elegir())
        return f"rectángulo en {capa['name']}: {n} celdas"

    def op_borrar(self, op):
        capa = self.capa(op.get("capa"))
        if "zona" not in op:
            raise ErrorProyecto("Indica la zona que quieres borrar (o «todo»).")
        x0, y0, x1, y1 = self.zona(op["zona"], capa)
        n = sum(self.poner(capa, x, y, 0) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1))
        return f"borrar en {capa['name']}: {n} celdas"

    def op_rellenar(self, op):
        capa = self.capa(op.get("capa"))
        self.preparar(capa)
        elegir = self.eleccion(op["tile"], self.tileset(capa))
        x, y = self.punto(op["en"])
        limite = self.zona(op.get("zona"), capa)
        original = self.leer(capa, x, y)
        if original is None:
            raise ErrorProyecto(f"La posición {x},{y} está fuera de la capa.")
        if not (limite[0] <= x <= limite[2] and limite[1] <= y <= limite[3]):
            raise ErrorProyecto(f"La posición inicial {x},{y} está fuera del límite de relleno.")
        cola, vistos, n = deque([(x, y)]), {(x, y)}, 0
        while cola:
            cx, cy = cola.popleft()
            n += self.poner(capa, cx, cy, elegir())
            for dx, dy, _ in VECINOS:
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in vistos or not (limite[0] <= nx <= limite[2] and limite[1] <= ny <= limite[3]):
                    continue
                if self.leer(capa, nx, ny) == original:
                    vistos.add((nx, ny))
                    cola.append((nx, ny))
        return f"rellenar en {capa['name']}: {n} celdas"

    def op_reemplazar(self, op):
        capa = self.capa(op.get("capa"))
        tileset = self.tileset(capa)
        de = self.tile(op["de"], tileset)
        elegir = self.eleccion(op["a"], tileset)
        x0, y0, x1, y1 = self.zona(op.get("zona"), capa)
        exacto = ":" in str(op["de"])
        n = 0
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                valor = self.leer(capa, x, y)
                if (valor == de) if exacto else (indice(valor) == indice(de)):
                    n += self.poner(capa, x, y, elegir())
        return f"reemplazar en {capa['name']}: {n} celdas"

    def op_bloque(self, op):
        """Copia un rectángulo de la hoja del Tile Set (como un sello de la paleta)."""
        capa = self.capa(op.get("capa"))
        self.preparar(capa)
        tileset = self.tileset(capa)
        c0, f0, c1, f1 = numeros(op["origen"], 4, "El origen del bloque")
        c0, c1 = sorted((c0, c1))
        f0, f1 = sorted((f0, f1))
        if c0 < 0 or f0 < 0 or c1 >= tileset["columns"] or f1 >= tileset["rows"]:
            raise ErrorProyecto(f"El bloque {op['origen']} sale de la hoja de {tileset['id']}.")
        x, y = self.punto(op["en"])
        omitir = op.get("omitir_vacias", True)
        n = 0
        for f in range(f0, f1 + 1):
            for c in range(c0, c1 + 1):
                valor = f * tileset["columns"] + c
                if valor >= tileset["count"] or valor == 0:
                    valor = 0
                if valor or not omitir:
                    n += self.poner(capa, x + c - c0, y + f - f0, valor)
        return f"bloque en {capa['name']}: {n} celdas"

    def op_copiar(self, op):
        nombres = op.get("capas")
        capas = [self.capa(n) for n in nombres] if nombres else [c for c in self.capas if c["columns"]]
        if not capas:
            raise ErrorProyecto("No hay capas con tiles que copiar.")
        x0, y0, x1, y1 = self.zona(op["zona"], capas[0])
        dx, dy = self.punto(op["en"])
        mover = op.get("mover", False)
        accion = "mover" if mover else "copiar"
        if (dx, dy) == (x0, y0):
            return f"{accion} en {len(capas)} capas: 0 celdas"
        if mover:
            for capa in capas:
                if (0 <= dx and dx + x1 - x0 < capa["columns"]
                        and 0 <= dy and dy + y1 - y0 < capa["rows"]):
                    continue
                # Comprueba todas las capas antes de borrar el primer tile.
                for y in range(y0, min(y1 + 1, capa["rows"])):
                    for x in range(x0, min(x1 + 1, capa["columns"])):
                        if self.leer(capa, x, y) and self.leer(capa, dx + x - x0, dy + y - y0) is None:
                            raise ErrorProyecto(f"El movimiento dejaría tiles fuera de la capa {capa['name']}.")
        n = 0
        for capa in capas:
            copia = [[self.leer(capa, x, y) for x in range(x0, x1 + 1)] for y in range(y0, y1 + 1)]
            if mover:
                for y in range(y0, y1 + 1):
                    for x in range(x0, x1 + 1):
                        n += self.poner(capa, x, y, 0)
            for fy, fila in enumerate(copia):
                for fx, valor in enumerate(fila):
                    if valor:
                        n += self.poner(capa, dx + fx, dy + fy, valor)
        return f"{accion} en {len(capas)} capas: {n} celdas"

    def op_sello(self, op):
        sello = self.biblioteca.buscar("sellos", op["nombre"])
        x, y = self.punto(op["en"])
        n = 0
        for entrada in sello["layers"]:
            capa = self.destino_sello(entrada, op.get("capa"))
            for i, valor in enumerate(entrada["cells"]):
                if indice(valor):
                    n += self.poner(capa, x + i % sello["width"], y + i // sello["width"], valor)
        return f"sello «{sello['name']}»: {n} celdas"

    def destino_sello(self, entrada, preferida=None):
        if preferida and self.capa(preferida)["tileset"] == entrada["tileset"]:
            return self.capa(preferida)
        mismas = [c for c in self.capas if c["tileset"] == entrada["tileset"]]
        for capa in mismas:
            if capa["name"].casefold() == entrada["layer"].casefold():
                return capa
        if mismas:
            return mismas[0]
        nombre = entrada["layer"]
        usados = {c["name"].casefold() for c in self.capas}
        base, k = nombre, 2
        while nombre.casefold() in usados:
            nombre, k = f"{base} {k}", k + 1
        self.op_capa_crear({"nombre": nombre, "tileset": entrada["tileset"]})
        return self.capa(nombre)

    def op_autotile(self, op):
        capa = self.capa(op.get("capa"))
        self.preparar(capa)
        regla = self.biblioteca.buscar("reglas", op["regla"])
        if regla["tileset"] != capa["tileset"]:
            raise ErrorProyecto(f"La regla «{regla['name']}» es de {regla['tileset']}, no de {capa['tileset']}.")
        reglas = [r for r in self.biblioteca.leer()["reglas"] if r["tileset"] == capa["tileset"]]
        x0, y0, x1, y1 = self.zona(op["zona"], capa)
        editadas = set()
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if not contiene_regla(regla, self.leer(capa, x, y)):
                    self.poner(capa, x, y, regla["base"])
                editadas.add((x, y))
        afectadas = set(editadas)
        for x, y in editadas:
            afectadas.update((x + dx, y + dy) for dx, dy, _ in VECINOS)
        n = 0
        for x, y in afectadas:
            valor = self.leer(capa, x, y)
            propia = next((r for r in reglas if contiene_regla(r, valor)), None) if valor else None
            if propia is None:
                continue
            mascara = sum(bit for dx, dy, bit in VECINOS if contiene_regla(propia, self.leer(capa, x + dx, y + dy)))
            n += self.poner(capa, x, y, propia["variants"][mascara] or propia["base"])
        return f"autotile «{regla['name']}» en {capa['name']}: {len(editadas)} celdas"

    # ----- capas ------------------------------------------------------------------
    def posicion(self, op):
        if op.get("encima_de"):
            return self.capas.index(self.capa(op["encima_de"]))
        if op.get("debajo_de"):
            return self.capas.index(self.capa(op["debajo_de"])) + 1
        return 0

    def op_capa_crear(self, op):
        nombre = str(op["nombre"]).strip()
        if not nombre or any(c["name"].casefold() == nombre.casefold() for c in self.capas):
            raise ErrorProyecto(f"Ya hay una capa llamada «{nombre}» (o el nombre está vacío).")
        tileset = self.tileset(op["tileset"])
        columnas = -(-self.resumen["width"] // tileset["tileWidth"])
        filas = -(-self.resumen["height"] // tileset["tileHeight"])
        capa = {"source": None, "name": nombre, "tileset": tileset["id"], "columns": columnas,
                "rows": filas, "cells": [0] * (columnas * filas), "x": 0, "y": 0, "visible": True}
        self.capas.insert(self.posicion(op), capa)
        self.estructura = True
        return f"capa creada: {nombre} ({tileset['id']})"

    def op_capa_renombrar(self, op):
        capa = self.capa(op["capa"])
        nombre = str(op["nombre"]).strip()
        if not nombre or any(c is not capa and c["name"].casefold() == nombre.casefold() for c in self.capas):
            raise ErrorProyecto(f"Ya hay una capa llamada «{nombre}» (o el nombre está vacío).")
        anterior, capa["name"] = capa["name"], nombre
        if anterior in self.cambiadas:
            self.cambiadas[nombre] = self.cambiadas.pop(anterior)
        self.estructura = True
        return f"capa renombrada: {anterior} → {nombre}"

    def op_capa_quitar(self, op):
        capa = self.capa(op["capa"])
        self.capas.remove(capa)
        self.estructura = True
        return f"capa quitada: {capa['name']}"

    def op_capa_mover(self, op):
        capa = self.capa(op["capa"])
        referencia = self.capa(op.get("encima_de") or op.get("debajo_de")) if (
            op.get("encima_de") or op.get("debajo_de")) else None
        if referencia is capa:
            raise ErrorProyecto("Una capa no puede ir encima o debajo de sí misma.")
        self.capas.remove(capa)
        destino = 0 if referencia is None else self.capas.index(referencia) + (0 if op.get("encima_de") else 1)
        self.capas.insert(destino, capa)
        self.estructura = True
        return f"capa movida: {capa['name']}"

    def op_capa_visible(self, op):
        capa = self.capa(op["capa"])
        capa["visible"] = bool(op.get("visible", True))
        self.estructura = True
        return f"capa {capa['name']}: {'visible' if capa['visible'] else 'oculta'}"

    # ----- guardado -----------------------------------------------------------------
    def total_cambios(self):
        return sum(len(v) for v in self.cambiadas.values())

    def hay_cambios(self):
        return self.estructura or self.total_cambios() > 0

    def solicitud(self):
        return {
            "room": self.nombre, "revision": self.resumen["revision"],
            "layers": [{k: c[k] for k in ("source", "name", "tileset", "columns", "rows", "cells", "visible", "x", "y")}
                       for c in self.capas],
        }

    def guardar(self, origen="cli"):
        return self.proyecto.guardar_sala(self.solicitud(), origen)


def contiene_regla(regla, valor):
    i = indice(valor or 0)
    return i != 0 and (regla["base"] == i or i in regla["variants"])


OPERACIONES = [n[3:] for n in dir(Sesion) if n.startswith("op_")]
