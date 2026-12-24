"""Imágenes PNG de salas y Tile Sets con coordenadas en los márgenes (requiere Pillow)."""

from proyecto import ErrorProyecto, MASCARA_INDICE

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # El editor funciona sin Pillow; sólo estas vistas lo necesitan.
    Image = None

ESPEJO, VOLTEO, GIRO = 1 << 28, 1 << 29, 1 << 30
_HOJAS = {}


def requerir_pillow():
    if Image is None:
        raise ErrorProyecto("Para generar imágenes instala Pillow: python3 -m pip install --user pillow")


def _fuente(tamano):
    try:
        return ImageFont.load_default(size=tamano)
    except TypeError:
        return ImageFont.load_default()


def hoja(tileset):
    clave = (tileset["image"], tileset["version"])
    if clave not in _HOJAS:
        _HOJAS[clave] = Image.open(tileset["image"]).convert("RGBA")
    return _HOJAS[clave]


def recorte(tileset, valor):
    i = valor & MASCARA_INDICE
    if not i or i >= tileset["count"]:
        return None
    w, h = tileset["tileWidth"], tileset["tileHeight"]
    x = tileset["offsetX"] + i % tileset["columns"] * (w + tileset["gapX"])
    y = tileset["offsetY"] + i // tileset["columns"] * (h + tileset["gapY"])
    tile = hoja(tileset).crop((x, y, x + w, y + h))
    if valor & ESPEJO:
        tile = tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if valor & VOLTEO:
        tile = tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    if valor & GIRO:
        tile = tile.transpose(Image.Transpose.ROTATE_270)
    return tile


def _ajedrez(ancho, alto, lado=8):
    fondo = Image.new("RGBA", (ancho, alto), (42, 52, 48, 255))
    trazo = ImageDraw.Draw(fondo)
    for y in range(0, alto, lado):
        for x in range((y // lado) % 2 * lado, ancho, lado * 2):
            trazo.rectangle((x, y, x + lado - 1, y + lado - 1), fill=(52, 64, 58, 255))
    return fondo


def _con_coordenadas(imagen, celda_x, celda_y, origen_x, origen_y, escala, marcas=()):
    """Amplía la imagen, dibuja la cuadrícula y numera columnas y filas fuera del dibujo."""
    ampliada = imagen.resize((imagen.width * escala, imagen.height * escala), Image.Resampling.NEAREST)
    columnas, filas = imagen.width // celda_x, imagen.height // celda_y
    paso_x, paso_y = celda_x * escala, celda_y * escala
    fuente = _fuente(11 if min(paso_x, paso_y) >= 22 else 9)
    margen_izq, margen_sup = 30, 16
    lienzo = Image.new("RGBA", (ampliada.width + margen_izq + 4, ampliada.height + margen_sup + 4), (18, 24, 22, 255))
    lienzo.alpha_composite(ampliada, (margen_izq, margen_sup))
    trazo = ImageDraw.Draw(lienzo)
    cada = 1 if min(paso_x, paso_y) >= 20 else 5
    for c in range(columnas + 1):
        x = margen_izq + c * paso_x
        fuerte = (origen_x + c) % 5 == 0
        trazo.line((x, margen_sup, x, margen_sup + ampliada.height),
                   fill=(255, 230, 120, 150 if fuerte else 60), width=1)
        if c < columnas and (origen_x + c) % cada == 0:
            trazo.text((x + 2, 2), str(origen_x + c), fill=(235, 240, 230, 255), font=fuente)
    for f in range(filas + 1):
        y = margen_sup + f * paso_y
        fuerte = (origen_y + f) % 5 == 0
        trazo.line((margen_izq, y, margen_izq + ampliada.width, y),
                   fill=(255, 230, 120, 150 if fuerte else 60), width=1)
        if f < filas and (origen_y + f) % cada == 0:
            trazo.text((2, y + 2), str(origen_y + f), fill=(150, 220, 255, 255), font=fuente)
    for x0, y0, x1, y1 in marcas:
        caja = (margen_izq + (x0 - origen_x) * paso_x, margen_sup + (y0 - origen_y) * paso_y,
                margen_izq + (x1 - origen_x + 1) * paso_x - 1, margen_sup + (y1 - origen_y + 1) * paso_y - 1)
        trazo.rectangle(caja, outline=(255, 90, 70, 255), width=2)
    return lienzo


def imagen_tileset(tileset, zona=None, escala=3):
    requerir_pillow()
    cols, filas = tileset["columns"], tileset["rows"]
    c0, f0, c1, f1 = zona or (0, 0, cols - 1, filas - 1)
    c0, f0 = max(0, c0), max(0, f0)
    c1, f1 = min(cols - 1, c1), min(filas - 1, f1)
    w, h = tileset["tileWidth"], tileset["tileHeight"]
    imagen = _ajedrez((c1 - c0 + 1) * w, (f1 - f0 + 1) * h)
    for f in range(f0, f1 + 1):
        for c in range(c0, c1 + 1):
            tile = recorte(tileset, f * cols + c)
            if tile:
                imagen.alpha_composite(tile, ((c - c0) * w, (f - f0) * h))
    return _con_coordenadas(imagen, w, h, c0, f0, escala)


def imagen_sala(resumen, capas, tilesets, zona=None, nombres=None, escala=2, marcas=()):
    """Dibuja las capas visibles (o las pedidas) de fondo a frente."""
    requerir_pillow()
    con_tiles = [c for c in capas if c.get("tileset") in tilesets]
    if nombres:
        pedidas = {n.casefold() for n in nombres}
        con_tiles = [c for c in con_tiles if c["name"].casefold() in pedidas]
    elif nombres is None:
        con_tiles = [c for c in con_tiles if c["visible"]]
    referencia = tilesets[con_tiles[0]["tileset"]] if con_tiles else {"tileWidth": 16, "tileHeight": 16}
    tw, th = referencia["tileWidth"], referencia["tileHeight"]
    cols, filas = -(-resumen["width"] // tw), -(-resumen["height"] // th)
    x0, y0, x1, y1 = zona or (0, 0, cols - 1, filas - 1)
    imagen = Image.new("RGBA", ((x1 - x0 + 1) * tw, (y1 - y0 + 1) * th), (33, 49, 44, 255))
    for capa in reversed(con_tiles):
        tileset = tilesets[capa["tileset"]]
        w, h = tileset["tileWidth"], tileset["tileHeight"]
        for fila in range(capa["rows"]):
            py = capa["y"] + fila * h - y0 * th
            if py + h <= 0 or py >= imagen.height:
                continue
            for col in range(capa["columns"]):
                px = capa["x"] + col * w - x0 * tw
                if px + w <= 0 or px >= imagen.width:
                    continue
                tile = recorte(tileset, capa["cells"][fila * capa["columns"] + col])
                if tile:
                    imagen.alpha_composite(tile, (px, py))
    return _con_coordenadas(imagen, tw, th, x0, y0, escala, marcas)
