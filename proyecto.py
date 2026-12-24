"""Lee recursos .yy y actualiza las capas de tiles de una sala de GameMaker."""

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile

try:
    import fcntl
except ImportError:  # Windows: el guardado sigue siendo atómico, sin bloqueo entre procesos.
    fcntl = None


SEPARADORES_YY = re.compile(r'"(?:[^"\\]|\\.)*"|,(?=\s*[}\]])')
TIPO_CAPA = "GMRTileLayer"
MASCARA_INDICE = (1 << 19) - 1
ENTERO_32 = (1 << 32) - 1
MAXIMO_RESPALDOS = 40


class ErrorProyecto(Exception):
    def __init__(self, mensaje, estado=400):
        super().__init__(mensaje)
        self.estado = estado


def sin_comas_finales(texto):
    # Una sustitución de un carácter mantiene los offsets del archivo original.
    return SEPARADORES_YY.sub(lambda m: " " if m[0] == "," else m[0], texto)


def leer_yy(ruta):
    return json.loads(sin_comas_finales(ruta.read_text(encoding="utf-8-sig")))


def intervalo_campo(texto, campo):
    """Obtiene los límites del valor en la raíz, sin buscar en grupos de capas."""
    limpio = sin_comas_finales(texto)
    decodificador = json.JSONDecoder()
    pos = limpio.index("{") + 1

    def avanzar(indice):
        while indice < len(limpio) and limpio[indice].isspace():
            indice += 1
        return indice

    while limpio[avanzar(pos)] != "}":
        clave, fin_clave = decodificador.raw_decode(limpio, avanzar(pos))
        inicio = avanzar(avanzar(fin_clave) + 1)
        _, fin = decodificador.raw_decode(limpio, inicio)
        if clave == campo:
            return inicio, fin
        pos = avanzar(fin)
        if limpio[pos] == ",":
            pos += 1
    raise ErrorProyecto(f"La sala no contiene el campo {campo}.")


def actualizar_capas(texto, capas):
    inicio, fin = intervalo_campo(texto, "layers")
    filas = [json.dumps(capa, ensure_ascii=False, separators=(",", ":")) for capa in capas]
    serializado = "[\n" + "".join(f"    {fila},\n" for fila in filas) + "  ]" if filas else "[]"
    return texto[:inicio] + serializado + texto[fin:]


def numero_tile(valor):
    if type(valor) is not int or not -(1 << 31) <= valor <= ENTERO_32:
        raise ErrorProyecto("El mapa contiene un valor de tile fuera de rango.")
    return valor & ENTERO_32


def normalizar(valor):
    """GameMaker marca a veces las celdas vacías con el bit 31: todas valen 0 aquí."""
    return valor if valor & MASCARA_INDICE else 0


def leer_celdas(capa):
    bloque = capa["tiles"]
    ancho, alto = bloque["SerialiseWidth"], bloque["SerialiseHeight"]
    if type(ancho) is not int or type(alto) is not int or min(ancho, alto) < 0:
        raise ErrorProyecto("La capa tiene dimensiones inválidas.")
    formato = bloque.get("TileDataFormat", 0)
    cantidad = ancho * alto
    if formato == 0:
        valores = bloque.get("TileSerialiseData")
        if isinstance(valores, list) and len(valores) == cantidad:
            return ancho, alto, [numero_tile(valor) for valor in valores]
    elif formato == 1:
        valores = bloque.get("TileCompressedData")
        if isinstance(valores, list):
            return ancho, alto, descodificar_rle(valores, cantidad)
    raise ErrorProyecto("La capa usa una codificación de tiles incompatible.")


def descodificar_rle(datos, cantidad):
    # GameMaker guarda un contador positivo seguido de ese número de celdas.
    # Un contador negativo repite la única celda que lo sigue.
    valores = []
    i = 0
    while i < len(datos):
        tramo = datos[i]
        i += 1
        if type(tramo) is not int or tramo == 0 or len(valores) + abs(tramo) > cantidad:
            raise ErrorProyecto("La capa contiene un tramo comprimido inválido.")
        if tramo < 0 and i < len(datos):
            valores.extend([numero_tile(datos[i])] * -tramo)
            i += 1
        elif tramo > 0 and i + tramo <= len(datos):
            valores.extend(numero_tile(valor) for valor in datos[i:i + tramo])
            i += tramo
        else:
            raise ErrorProyecto("La capa tiene datos comprimidos incompletos.")
    if len(valores) != cantidad:
        raise ErrorProyecto("El tamaño de la capa comprimida no coincide con su cuadrícula.")
    return valores


def codificar_celdas(ancho, alto, valores):
    comprimidos = []
    literales = []

    def volcar_literales():
        if literales:
            comprimidos.append(len(literales))
            comprimidos.extend(literales)
            literales.clear()

    for valor, grupo in groupby(valores):
        cantidad = sum(1 for _ in grupo)
        valor = valor if valor < (1 << 31) else valor - (1 << 32)
        if cantidad > 2:
            volcar_literales()
            comprimidos.extend((-cantidad, valor))
        else:
            literales.extend([valor] * cantidad)
    volcar_literales()

    bloque = {"SerialiseHeight": alto, "SerialiseWidth": ancho}
    if len(comprimidos) < len(valores):
        bloque.update({"TileCompressedData": comprimidos, "TileDataFormat": 1})
    else:
        bloque["TileSerialiseData"] = valores
    return bloque


def escribir_atomico(ruta, datos):
    ruta_tmp = None
    try:
        with NamedTemporaryFile(dir=ruta.parent, prefix=f".{ruta.stem}-", delete=False) as tmp:
            ruta_tmp = Path(tmp.name)
            tmp.write(datos)
        if ruta.exists():
            ruta_tmp.chmod(stat.S_IMODE(ruta.stat().st_mode))
        ruta_tmp.replace(ruta)
    finally:
        if ruta_tmp is not None:
            ruta_tmp.unlink(missing_ok=True)


def crear_capa(nombre, depth, tileset):
    return {
        "$GMRTileLayer": "", "%Name": nombre, "depth": depth, "effectEnabled": True,
        "effectType": None, "gridX": tileset["tileWidth"], "gridY": tileset["tileHeight"],
        "hierarchyFrozen": False, "inheritLayerDepth": False, "inheritLayerSettings": False,
        "inheritSubLayers": True, "inheritVisibility": True, "layers": [], "name": nombre,
        "properties": [], "resourceType": TIPO_CAPA, "resourceVersion": "2.0",
        "tilesetId": tileset["ref"], "userdefinedDepth": False, "visible": True, "x": 0, "y": 0,
    }


def intercalar_capas(originales, indices_editables, editadas):
    """Aplica el orden de las capas editadas en sus posiciones de la pila original."""
    origenes = [origen for origen, _ in editadas if origen is not None]
    posiciones = sorted(origenes)
    orden_original = sorted(posiciones, key=lambda posicion: originales[posicion]["depth"])
    cambia_orden = len(origenes) != len(editadas) or origenes != orden_original
    restantes = iter(posiciones)
    profundidades = iter(originales[posicion]["depth"] for posicion in orden_original)
    inserciones = {}
    sustituciones = {}
    nuevas = []
    for origen, capa in editadas:
        if origen is None:
            nuevas.append(capa)
            continue
        posicion = next(restantes) if cambia_orden else origen
        if nuevas:
            inserciones[posicion] = nuevas
            nuevas = []
        if cambia_orden:
            capa["depth"] = next(profundidades)
        sustituciones[posicion] = capa

    # Una capa nueva al final del listado de tiles va antes de las capas
    # de fondo que estaban bajo los tiles. Sin tiles, parte del frente.
    ultima = posiciones[-1] + 1 if posiciones else 0
    if nuevas:
        inserciones[ultima] = nuevas

    resultado = []
    for indice in range(len(originales) + 1):
        resultado.extend((capa, True) for capa in inserciones.get(indice, ()))
        if indice in sustituciones:
            resultado.append((sustituciones[indice], False))
        elif indice < len(originales) and indice not in indices_editables:
            resultado.append((originales[indice], False))

    indice = 0
    while indice < len(resultado):
        if not resultado[indice][1]:
            indice += 1
            continue
        fin = indice + 1
        while fin < len(resultado) and resultado[fin][1]:
            fin += 1
        anterior = resultado[indice - 1][0]["depth"] if indice else None
        siguiente = resultado[fin][0]["depth"] if fin < len(resultado) else None
        cantidad = fin - indice
        if anterior is None:
            anterior = (siguiente if siguiente is not None else 100) - (cantidad + 1) * 100
        if siguiente is None:
            siguiente = anterior + (cantidad + 1) * 100
        for orden in range(cantidad):
            depth = anterior + (siguiente - anterior) * (orden + 1) // (cantidad + 1)
            resultado[indice + orden][0]["depth"] = depth
        indice = fin

    if cambia_orden:
        # Un empate de depth queda indeterminado en el dibujo de GameMaker.
        # Resuelve empates de capas editadas en el sentido frente → fondo.
        anterior = None
        for _, capa in editadas:
            if anterior is not None and capa["depth"] <= anterior:
                capa["depth"] = anterior + 1
            anterior = capa["depth"]
    return [capa for capa, _ in resultado]


def grupo_de_carpeta(ruta_carpeta):
    """«folders/Sprites/Tiles/Pixel Crawler/Exterior.yy» → «Pixel Crawler/Exterior»."""
    partes = ruta_carpeta.removeprefix("folders/").removesuffix(".yy").split("/")
    if "Tiles" in partes:
        partes = partes[partes.index("Tiles") + 1:]
    elif partes and partes[0] in ("Sprites", "Tile Sets", "Tilesets"):
        partes = partes[1:]
    return "/".join(partes) or "Sin carpeta"


def poner_etiquetas(tilesets):
    """Da a cada Tile Set un nombre corto: sin «ts_» ni el prefijo que comparte su paquete."""
    paquetes = {}
    for info in tilesets.values():
        paquetes.setdefault(info["group"].split("/")[0], []).append(info)
    for miembros in paquetes.values():
        trozos = [info["id"].removeprefix("ts_").split("_") for info in miembros]
        comun = 0
        if len(trozos) > 1:
            while all(len(t) > comun + 1 and t[comun] == trozos[0][comun] for t in trozos):
                comun += 1
        for info, partes in zip(miembros, trozos):
            info["label"] = " ".join(partes[comun:]) or info["id"]


def encontrar_yyp(ruta):
    """Devuelve el archivo .yyp de la carpeta indicada o el que se pase directamente."""
    ruta = Path(ruta).expanduser().resolve()
    if ruta.is_file():
        if ruta.suffix.lower() != ".yyp":
            raise ErrorProyecto(f"{ruta} no es un archivo .yyp.")
        return ruta
    if not ruta.is_dir():
        raise ErrorProyecto(f"No existe la carpeta {ruta}.")
    candidatos = sorted(ruta.glob("*.yyp"))
    if not candidatos:
        raise ErrorProyecto(f"No se encontró ningún archivo .yyp en {ruta}.")
    if len(candidatos) > 1:
        nombres = ", ".join(c.name for c in candidatos)
        raise ErrorProyecto(f"Hay varios .yyp en {ruta} ({nombres}); indica cuál quieres con --proyecto.")
    return candidatos[0]


class Proyecto:
    def __init__(self, ruta):
        self.archivo = encontrar_yyp(ruta)
        self.ruta = self.archivo.parent
        self.nombre = self.archivo.stem
        self.id = sha256(str(self.ruta).encode()).hexdigest()[:16]
        self.datos = self.ruta / ".editor_tiles"
        self.biblioteca_ruta = self.datos / "biblioteca.json"
        self._yyp = None
        self._yy = {}
        self._revisiones = {}

    # ----- lectura en caché -------------------------------------------------
    def _proyecto(self):
        info = self.archivo.stat()
        clave = (info.st_mtime_ns, info.st_size)
        if self._yyp is None or self._yyp[0] != clave:
            self._yyp = (clave, leer_yy(self.archivo))
        return self._yyp[1]

    def _yy_en_cache(self, ruta):
        info = ruta.stat()
        clave = (info.st_mtime_ns, info.st_size)
        guardado = self._yy.get(ruta)
        if guardado is None or guardado[0] != clave:
            guardado = (clave, leer_yy(ruta))
            self._yy[ruta] = guardado
        return guardado[1]

    def recurso(self, referencia):
        ruta = (self.ruta / referencia["path"]).resolve()
        if not ruta.is_relative_to(self.ruta) or not ruta.is_file():
            raise ErrorProyecto(f"No se pudo abrir el recurso {referencia['name']}.")
        return ruta

    def referencias(self, prefijo):
        return {r["id"]["name"]: r["id"] for r in self._proyecto()["resources"]
                if r["id"]["path"].startswith(prefijo) and r["id"]["path"].endswith(".yy")}

    def inventario(self):
        salas = self.referencias("rooms/")
        tilesets = {}
        advertencias = []
        for nombre, ref in self.referencias("tilesets/").items():
            try:
                tilesets[nombre] = self.leer_tileset(ref)
            except (ErrorProyecto, OSError, ValueError, TypeError, KeyError, IndexError) as exc:
                advertencias.append(f"{nombre}: {exc}")
        poner_etiquetas(tilesets)
        return salas, tilesets, advertencias

    def leer_tileset(self, ref):
        tileset = self._yy_en_cache(self.recurso(ref))
        sprite_ref = tileset.get("spriteId")
        if sprite_ref is None:
            raise ErrorProyecto(f"El Tile Set {ref['name']} no tiene hoja asignada.")
        sprite_ruta = self.recurso(sprite_ref)
        sprite = self._yy_en_cache(sprite_ruta)
        ancho = tileset.get("tileWidth", tileset.get("tilewidth"))
        alto = tileset.get("tileHeight", tileset.get("tileheight"))
        x, y = tileset.get("tilexoff", 0), tileset.get("tileyoff", 0)
        sep_x, sep_y = tileset.get("tilehsep", 0), tileset.get("tilevsep", 0)
        if not all(type(n) is int for n in (ancho, alto, x, y, sep_x, sep_y)):
            raise ErrorProyecto(f"El Tile Set {ref['name']} tiene una cuadrícula inválida.")
        if min(ancho, alto) <= 0 or min(x, y, sep_x, sep_y) < 0:
            raise ErrorProyecto(f"El Tile Set {ref['name']} tiene una cuadrícula inválida.")

        columnas = (sprite["width"] - x + sep_x) // (ancho + sep_x)
        filas = (sprite["height"] - y + sep_y) // (alto + sep_y)
        cantidad = tileset.get("tile_count", columnas * filas)
        frame = sprite["frames"][0]["name"]
        imagen = (sprite_ruta.parent / f"{frame}.png").resolve()
        if not imagen.is_relative_to(self.ruta) or not imagen.is_file():
            raise ErrorProyecto(f"No está el PNG de {sprite_ref['name']}.")
        if min(columnas, filas) < 1 or type(cantidad) is not int or not 1 <= cantidad <= min(columnas * filas, MASCARA_INDICE + 1):
            raise ErrorProyecto(f"El Tile Set {ref['name']} tiene un conteo de tiles inválido.")
        carpeta = (tileset.get("parent") or {}).get("path", "")
        return {
            "id": ref["name"], "ref": ref, "label": ref["name"], "group": grupo_de_carpeta(carpeta),
            "tileWidth": ancho, "tileHeight": alto, "offsetX": x, "offsetY": y,
            "gapX": sep_x, "gapY": sep_y, "columns": columnas, "rows": filas, "count": cantidad,
            "image": imagen, "version": imagen.stat().st_mtime_ns,
        }

    # ----- firmas para detectar cambios ------------------------------------
    def firma_proyecto(self):
        """Cambia al añadir, quitar o modificar salas y Tile Sets (incluidas sus hojas PNG)."""
        self._proyecto()
        resumen = sha256(repr(self._yyp[0]).encode())
        for _, ref in sorted(self.referencias("tilesets/").items()):
            for carpeta in self._carpetas_tileset(ref):
                if not carpeta.is_dir():
                    continue
                for archivo in sorted(carpeta.iterdir()):
                    if archivo.is_file():
                        info = archivo.stat()
                        resumen.update(f"{archivo}:{info.st_mtime_ns}:{info.st_size};".encode())
        return resumen.hexdigest()[:20]

    def _carpetas_tileset(self, ref):
        ruta = self.ruta / ref["path"]
        carpetas = [ruta.parent]
        try:
            sprite = self._yy_en_cache(ruta).get("spriteId")
            if sprite:
                carpetas.append((self.ruta / sprite["path"]).parent)
        except (OSError, ValueError, KeyError):
            pass
        return carpetas

    def revision_sala(self, nombre):
        ref = self.referencias("rooms/").get(nombre)
        if ref is None:
            return None
        ruta = self.ruta / ref["path"]
        try:
            info = ruta.stat()
        except OSError:
            return None
        clave = (info.st_mtime_ns, info.st_size)
        guardado = self._revisiones.get(ruta)
        if guardado is None or guardado[0] != clave:
            guardado = (clave, sha256(ruta.read_bytes()).hexdigest())
            self._revisiones[ruta] = guardado
        return guardado[1]

    # ----- bloqueo e historial ---------------------------------------------
    @contextmanager
    def bloqueo(self):
        self.datos.mkdir(exist_ok=True)
        with open(self.datos / "bloqueo", "a+") as archivo:
            if fcntl:
                fcntl.flock(archivo, fcntl.LOCK_EX)
            try:
                yield
            finally:
                if fcntl:
                    fcntl.flock(archivo, fcntl.LOCK_UN)

    def carpeta_historial(self, nombre):
        return self.datos / "historial" / nombre

    def respaldar(self, nombre, datos, origen):
        carpeta = self.carpeta_historial(nombre)
        carpeta.mkdir(parents=True, exist_ok=True)
        marca = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        (carpeta / f"{marca}-{origen}.yy").write_bytes(datos)
        for viejo in sorted(carpeta.glob("*.yy"))[:-MAXIMO_RESPALDOS]:
            viejo.unlink(missing_ok=True)

    def historial(self, nombre):
        carpeta = self.carpeta_historial(nombre)
        if not carpeta.is_dir():
            return []
        resultado = []
        for archivo in sorted(carpeta.glob("*.yy"), reverse=True):
            fecha, hora, _, origen = (archivo.stem.split("-", 3) + [""] * 4)[:4]
            resultado.append({
                "archivo": archivo.name, "origen": origen,
                "fecha": f"{fecha[:4]}-{fecha[4:6]}-{fecha[6:]} {hora[:2]}:{hora[2:4]}:{hora[4:]}",
            })
        return resultado

    def deshacer(self, nombre):
        """Vuelve al estado anterior al último guardado de la sala (editor o CLI)."""
        salas = self.referencias("rooms/")
        if nombre not in salas:
            raise ErrorProyecto(f"La sala no está registrada en {self.archivo.name}.", 404)
        ruta = self.recurso(salas[nombre])
        with self.bloqueo():
            respaldos = sorted(self.carpeta_historial(nombre).glob("*.yy"))
            if not respaldos:
                raise ErrorProyecto("No hay guardados anteriores de esta sala en el historial.")
            ultimo = respaldos[-1]
            deshechos = self.datos / "deshechos" / nombre
            deshechos.mkdir(parents=True, exist_ok=True)
            marca = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            (deshechos / f"{marca}.yy").write_bytes(ruta.read_bytes())
            escribir_atomico(ruta, ultimo.read_bytes())
            ultimo.unlink()
        return ultimo.name

    # ----- salas --------------------------------------------------------------
    def cargar_sala(self, nombre, salas, tilesets):
        if nombre not in salas:
            raise ErrorProyecto(f"La sala no está registrada en {self.archivo.name}.", 404)
        ruta = self.recurso(salas[nombre])
        datos = ruta.read_bytes()
        texto = datos.decode("utf-8-sig")
        sala = json.loads(sin_comas_finales(texto))
        opciones = sala["roomSettings"]
        editables, advertencias = [], []
        for indice, capa in enumerate(sala["layers"]):
            if capa["resourceType"] != TIPO_CAPA:
                continue
            referencia = capa.get("tilesetId")
            tileset = referencia["name"] if referencia else None
            try:
                if sala.get("inheritLayers") or capa.get("inheritLayerSettings") or capa.get("inheritedItemId"):
                    raise ErrorProyecto("capa heredada")
                if tileset is not None and tileset not in tilesets:
                    raise ErrorProyecto("tileset no disponible")
                columnas, filas, celdas = leer_celdas(capa)
                editables.append({
                    "source": indice, "name": capa["name"], "tileset": tileset,
                    "columns": columnas, "rows": filas, "cells": [normalizar(v) for v in celdas],
                    "x": capa["x"], "y": capa["y"], "visible": capa["visible"], "depth": capa["depth"],
                })
            except ErrorProyecto as exc:
                advertencias.append(f"{capa['name']}: {exc}")

        editables.sort(key=lambda capa: sala["layers"][capa["source"]]["depth"])
        resumen = {
            "name": nombre, "width": opciones["Width"], "height": opciones["Height"],
            "revision": sha256(datos).hexdigest(), "layers": editables, "warnings": advertencias,
            "readOnly": bool(sala.get("inheritLayers")),
        }
        return ruta, datos, texto, sala, resumen

    def abrir_sala(self, nombre):
        salas, tilesets, _ = self.inventario()
        return self.cargar_sala(nombre, salas, tilesets)[4], tilesets

    def guardar_sala(self, solicitud, origen="editor"):
        with self.bloqueo():
            return self._guardar_sala(solicitud, origen)

    def _guardar_sala(self, solicitud, origen):
        salas, tilesets, _ = self.inventario()
        nombre = solicitud["room"]
        ruta, datos, texto, sala, resumen = self.cargar_sala(nombre, salas, tilesets)
        if solicitud.get("revision") != resumen["revision"]:
            raise ErrorProyecto("La sala cambió en disco desde que la abriste. Vuelve a cargarla antes de guardar.", 409)
        if resumen["readOnly"]:
            raise ErrorProyecto("Las capas de esta sala se heredan de otra sala.")

        originales = sala["layers"]
        editables = {capa["source"]: capa for capa in resumen["layers"]}

        def nombres_existentes(capas):
            for capa in capas:
                yield capa["name"]
                yield from nombres_existentes(capa.get("layers", []))

        reservados = {nombre.casefold() for indice, capa in enumerate(originales)
                      if indice not in editables for nombre in nombres_existentes([capa])}
        nuevas = []
        fuentes = set()
        for capa in solicitud["layers"]:
            nombre_capa = capa["name"].strip()
            if not nombre_capa or nombre_capa.casefold() in reservados:
                raise ErrorProyecto(f"Nombre de capa vacío o repetido: {nombre_capa}.")
            reservados.add(nombre_capa.casefold())
            origen_capa = capa["source"]
            if origen_capa is not None and (type(origen_capa) is not int or origen_capa not in editables or origen_capa in fuentes):
                raise ErrorProyecto("Una capa de origen falta o está repetida.")
            fuentes.add(origen_capa)
            anterior = editables.get(origen_capa)
            tileset_id = capa["tileset"]
            tileset = tilesets.get(tileset_id)
            if tileset is None and (tileset_id is not None or anterior is None):
                raise ErrorProyecto("El Tile Set de una capa no existe.")
            if anterior and anterior["tileset"] not in (None, tileset_id):
                raise ErrorProyecto(f"Crea una capa nueva para usar otro Tile Set en {nombre_capa}.")

            if anterior and (
                (anterior["columns"] and anterior["rows"])
                or (
                    tileset_id == anterior["tileset"] and
                    (capa["columns"], capa["rows"]) == (anterior["columns"], anterior["rows"])
                )
            ):
                columnas, filas = anterior["columns"], anterior["rows"]
            elif tileset:
                columnas = (resumen["width"] + tileset["tileWidth"] - 1) // tileset["tileWidth"]
                filas = (resumen["height"] + tileset["tileHeight"] - 1) // tileset["tileHeight"]
            else:
                columnas, filas = 0, 0
            valores = capa["cells"]
            if (capa["columns"], capa["rows"]) != (columnas, filas) or len(valores) != columnas * filas:
                raise ErrorProyecto(f"La cuadrícula de {nombre_capa} no coincide con su Tile Set.")
            valores = [normalizar(numero_tile(valor)) for valor in valores]
            if tileset and any((valor & MASCARA_INDICE) >= tileset["count"] for valor in valores):
                # Permite conservar valores antiguos si la hoja se redujo después de pintar.
                previos = anterior["cells"] if anterior else ()
                for indice, valor in enumerate(valores):
                    if valor & MASCARA_INDICE >= tileset["count"] and (
                        indice >= len(previos) or previos[indice] != valor
                    ):
                        raise ErrorProyecto(f"Hay un índice fuera de la hoja en {nombre_capa}.")
            if type(capa["visible"]) is not bool:
                raise ErrorProyecto(f"Visibilidad inválida en {nombre_capa}.")

            destino = deepcopy(originales[origen_capa]) if anterior else crear_capa(nombre_capa, 0, tileset)
            destino.update({"name": nombre_capa, "%Name": nombre_capa, "visible": capa["visible"]})
            if tileset is not None:
                destino["tilesetId"] = tileset["ref"]
                if anterior and not anterior["tileset"]:
                    destino["gridX"], destino["gridY"] = tileset["tileWidth"], tileset["tileHeight"]
            if not anterior or (columnas, filas, valores) != (anterior["columns"], anterior["rows"], anterior["cells"]):
                destino["tiles"] = codificar_celdas(columnas, filas, valores)
            nuevas.append((origen_capa, destino))

        resultado = intercalar_capas(originales, editables, nuevas)
        if resultado != originales:
            modificado = actualizar_capas(texto, resultado)
            codificacion = "utf-8-sig" if datos.startswith(b"\xef\xbb\xbf") else "utf-8"
            if ruta.read_bytes() != datos:
                raise ErrorProyecto("La sala cambió durante el guardado. Vuelve a cargarla antes de editar.", 409)
            self.respaldar(nombre, datos, origen)
            escribir_atomico(ruta, modificado.encode(codificacion))
        return self.cargar_sala(nombre, salas, tilesets)[4]
