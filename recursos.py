"""Crea recursos de GameMaker (sprite + Tile Set) a partir de un PNG. Requiere Pillow."""

import math
import re
from pathlib import Path
from uuid import uuid4

from proyecto import ErrorProyecto, escribir_atomico
from render import Image, requerir_pillow

NOMBRE_VALIDO = re.compile(r"^ts_[a-z0-9_]+$")


def _sprite_yy(nombre, carpeta_nombre, carpeta_ruta, ancho, alto, frame, capa, clave):
    return f'''{{
  "$GMSprite": "v2",
  "%Name": "{nombre}",
  "bboxMode": 1,
  "bbox_bottom": {alto - 1},
  "bbox_left": 0,
  "bbox_right": {ancho - 1},
  "bbox_top": 0,
  "collisionKind": 1,
  "collisionTolerance": 0,
  "DynamicTexturePage": false,
  "edgeFiltering": false,
  "For3D": false,
  "frames": [
    {{
      "$GMSpriteFrame": "v1",
      "%Name": "{frame}",
      "name": "{frame}",
      "resourceType": "GMSpriteFrame",
      "resourceVersion": "2.0"
    }}
  ],
  "gridX": 16,
  "gridY": 16,
  "height": {alto},
  "HTile": false,
  "layers": [
    {{
      "$GMImageLayer": "",
      "%Name": "{capa}",
      "blendMode": 0,
      "displayName": "default",
      "isLocked": false,
      "name": "{capa}",
      "opacity": 100.0,
      "resourceType": "GMImageLayer",
      "resourceVersion": "2.0",
      "visible": true
    }}
  ],
  "name": "{nombre}",
  "nineSlice": null,
  "origin": 0,
  "parent": {{
    "name": "{carpeta_nombre}",
    "path": "{carpeta_ruta}"
  }},
  "preMultiplyAlpha": false,
  "resourceType": "GMSprite",
  "resourceVersion": "2.0",
  "sequence": {{
    "$GMSequence": "v1",
    "%Name": "{nombre}",
    "autoRecord": true,
    "backdropHeight": 768,
    "backdropImageOpacity": 0.5,
    "backdropImagePath": "",
    "backdropWidth": 1366,
    "backdropXOffset": 0.0,
    "backdropYOffset": 0.0,
    "events": {{
      "$KeyframeStore<MessageEventKeyframe>": "",
      "Keyframes": [],
      "resourceType": "KeyframeStore<MessageEventKeyframe>",
      "resourceVersion": "2.0"
    }},
    "eventStubScript": null,
    "eventToFunction": {{}},
    "length": 1.0,
    "lockOrigin": false,
    "moments": {{
      "$KeyframeStore<MomentsEventKeyframe>": "",
      "Keyframes": [],
      "resourceType": "KeyframeStore<MomentsEventKeyframe>",
      "resourceVersion": "2.0"
    }},
    "name": "{nombre}",
    "playback": 1,
    "playbackSpeed": 30.0,
    "playbackSpeedType": 0,
    "resourceType": "GMSequence",
    "resourceVersion": "2.0",
    "showBackdrop": true,
    "showBackdropImage": false,
    "timeUnits": 1,
    "tracks": [
      {{
        "$GMSpriteFramesTrack": "",
        "builtinName": 0,
        "events": [],
        "inheritsTrackColour": true,
        "interpolation": 1,
        "isCreationTrack": false,
        "keyframes": {{
          "$KeyframeStore<SpriteFrameKeyframe>": "",
          "Keyframes": [
            {{
              "$Keyframe<SpriteFrameKeyframe>": "",
              "Channels": {{
                "0": {{
                  "$SpriteFrameKeyframe": "",
                  "Id": {{
                    "name": "{frame}",
                    "path": "sprites/{nombre}/{nombre}.yy"
                  }},
                  "resourceType": "SpriteFrameKeyframe",
                  "resourceVersion": "2.0"
                }}
              }},
              "Disabled": false,
              "id": "{clave}",
              "IsCreationKey": false,
              "Key": 0.0,
              "Length": 1.0,
              "resourceType": "Keyframe<SpriteFrameKeyframe>",
              "resourceVersion": "2.0",
              "Stretch": false
            }}
          ],
          "resourceType": "KeyframeStore<SpriteFrameKeyframe>",
          "resourceVersion": "2.0"
        }},
        "modifiers": [],
        "name": "frames",
        "resourceType": "GMSpriteFramesTrack",
        "resourceVersion": "2.0",
        "spriteId": null,
        "trackColour": 0,
        "tracks": [],
        "traits": 0
      }}
    ],
    "visibleRange": null,
    "volume": 1.0,
    "xorigin": 0,
    "yorigin": 0
  }},
  "swatchColours": null,
  "swfPrecision": 2.525,
  "textureGroupId": {{
    "name": "Default",
    "path": "texturegroups/Default"
  }},
  "type": 0,
  "VTile": false,
  "width": {ancho}
}}'''


def _tileset_yy(nombre, sprite, carpeta_nombre, carpeta_ruta, columnas_salida, cantidad, ancho, alto):
    return f'''{{
  "$GMTileSet":"v1",
  "%Name":"{nombre}",
  "autoTileSets":[],
  "macroPageTiles":{{
    "SerialiseHeight":0,
    "SerialiseWidth":0,
    "TileSerialiseData":[],
  }},
  "name":"{nombre}",
  "out_columns":{columnas_salida},
  "out_tilehborder":2,
  "out_tilevborder":2,
  "parent":{{
    "name":"{carpeta_nombre}",
    "path":"{carpeta_ruta}",
  }},
  "resourceType":"GMTileSet",
  "resourceVersion":"2.0",
  "spriteId":{{
    "name":"{sprite}",
    "path":"sprites/{sprite}/{sprite}.yy",
  }},
  "spriteNoExport":true,
  "textureGroupId":{{
    "name":"Default",
    "path":"texturegroups/Default",
  }},
  "tileAnimationFrames":[],
  "tileAnimationSpeed":15.0,
  "tileHeight":{alto},
  "tilehsep":0,
  "tilevsep":0,
  "tileWidth":{ancho},
  "tilexoff":0,
  "tileyoff":0,
  "tile_count":{cantidad},
}}'''


def imagen_salida(hoja, ancho, alto):
    """Reproduce el output_tileset.png que genera el IDE: cada tile con un borde de 2 px."""
    columnas = hoja.width // ancho
    cantidad = columnas * (hoja.height // alto)
    columnas_salida = max(1, round(math.sqrt(cantidad)))
    paso_x, paso_y = ancho + 4, alto + 4
    salida = Image.new("RGBA", (columnas_salida * paso_x, -(-cantidad // columnas_salida) * paso_y))
    for i in range(1, cantidad):
        tile = hoja.crop((i % columnas * ancho, i // columnas * alto, i % columnas * ancho + ancho, i // columnas * alto + alto))
        salida.paste(tile, (i % columnas_salida * paso_x + 2, i // columnas_salida * paso_y + 2))
    return salida, columnas_salida, cantidad


def _registrar(texto, carpetas, recursos):
    """Añade carpetas y recursos al .yyp respetando su formato de una línea por entrada."""
    lineas = texto.split("\n")
    inicio = next(i for i, l in enumerate(lineas) if l.startswith('  "Folders":['))
    fin = next(i for i in range(inicio + 1, len(lineas)) if lineas[i].startswith("  ]"))
    existentes = "\n".join(lineas[inicio:fin])
    nuevas = []
    for ruta in carpetas:
        if f'"folderPath":"{ruta}"' not in existentes:
            nombre = ruta.removesuffix(".yy").rsplit("/", 1)[-1]
            nuevas.append(f'    {{"$GMFolder":"","%Name":"{nombre}","folderPath":"{ruta}","name":"{nombre}",'
                          f'"resourceType":"GMFolder","resourceVersion":"2.0",}},')
    lineas[fin:fin] = nuevas

    inicio = next(i for i, l in enumerate(lineas) if l.startswith('  "resources":['))
    for nombre, ruta in recursos:
        linea = f'    {{"id":{{"name":"{nombre}","path":"{ruta}",}},}},'
        i = inicio + 1
        while lineas[i].startswith("    {"):
            actual = re.search(r'"name":"([^"]+)"', lineas[i])
            if actual and actual[1].casefold() > nombre.casefold():
                break
            i += 1
        lineas.insert(i, linea)
    return "\n".join(lineas)


def importar_tileset(proyecto, png, nombre, carpeta="Importados", ancho=16, alto=16):
    requerir_pillow()
    png = Path(png).expanduser().resolve()
    if not png.is_file():
        raise ErrorProyecto(f"No existe el archivo {png}.")
    if not NOMBRE_VALIDO.match(nombre):
        raise ErrorProyecto("El nombre del Tile Set debe empezar por «ts_» y usar minúsculas, números y «_».")
    if not 2 <= ancho <= 512 or not 2 <= alto <= 512:
        raise ErrorProyecto("El tamaño de tile debe estar entre 2 y 512 píxeles.")
    sprite = "spr_tiles_" + nombre[3:]
    partes = [p.strip() for p in carpeta.replace("\\", "/").split("/") if p.strip()]
    if not partes:
        raise ErrorProyecto("Indica una carpeta para el Tile Set, por ejemplo «Pixel Crawler/Exterior».")

    with proyecto.bloqueo():
        texto = proyecto.archivo.read_text(encoding="utf-8")
        for recurso in (nombre, sprite):
            if f'"name":"{recurso}"' in texto:
                raise ErrorProyecto(f"El proyecto ya tiene un recurso llamado {recurso}.")
        for ruta in (proyecto.ruta / "sprites" / sprite, proyecto.ruta / "tilesets" / nombre):
            if ruta.exists():
                raise ErrorProyecto(f"Ya existe la carpeta {ruta.relative_to(proyecto.ruta)}.")

        hoja = Image.open(png).convert("RGBA")
        ancho_hoja = -(-hoja.width // ancho) * ancho
        alto_hoja = -(-hoja.height // alto) * alto
        fila_extra = hoja.crop((0, 0, ancho, alto)).getchannel("A").getbbox() is not None
        lienzo = Image.new("RGBA", (ancho_hoja, alto_hoja + (alto if fila_extra else 0)))
        lienzo.paste(hoja, (0, alto if fila_extra else 0))

        rutas = ["folders/Sprites.yy", "folders/Sprites/Tiles.yy"]
        rutas += ["folders/Sprites/Tiles/" + "/".join(partes[:i + 1]) + ".yy" for i in range(len(partes))]
        carpeta_ruta, carpeta_nombre = rutas[-1], partes[-1]

        frame, capa, clave = (str(uuid4()) for _ in range(3))
        dir_sprite = proyecto.ruta / "sprites" / sprite
        (dir_sprite / "layers" / frame).mkdir(parents=True)
        lienzo.save(dir_sprite / f"{frame}.png")
        lienzo.save(dir_sprite / "layers" / frame / f"{capa}.png")
        (dir_sprite / f"{sprite}.yy").write_text(
            _sprite_yy(sprite, carpeta_nombre, carpeta_ruta, lienzo.width, lienzo.height, frame, capa, clave),
            encoding="utf-8")

        salida, columnas_salida, cantidad = imagen_salida(lienzo, ancho, alto)
        dir_tileset = proyecto.ruta / "tilesets" / nombre
        dir_tileset.mkdir(parents=True)
        salida.save(dir_tileset / "output_tileset.png")
        (dir_tileset / f"{nombre}.yy").write_text(
            _tileset_yy(nombre, sprite, carpeta_nombre, carpeta_ruta, columnas_salida, cantidad, ancho, alto),
            encoding="utf-8")

        texto = _registrar(texto, rutas, [(sprite, f"sprites/{sprite}/{sprite}.yy"),
                                          (nombre, f"tilesets/{nombre}/{nombre}.yy")])
        escribir_atomico(proyecto.archivo, texto.encode("utf-8"))

    return {
        "tileset": nombre, "sprite": sprite, "carpeta": "/".join(partes),
        "columnas": lienzo.width // ancho, "filas": lienzo.height // alto, "tiles": cantidad,
        "fila_vacia_añadida": fila_extra,
    }
