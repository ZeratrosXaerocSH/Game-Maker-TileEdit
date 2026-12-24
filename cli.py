#!/usr/bin/env python3
"""CLI del editor de tiles, pensada para personas y para agentes de IA (Codex, Claude…).

Lee y edita las capas de tiles de las salas con el mismo guardado que el editor del navegador.
Si el editor está abierto, recarga solo la sala y resalta lo que cambió.
Ejecuta «cli.py ayuda» para ver una guía rápida con ejemplos.
"""

from argparse import SUPPRESS, ArgumentParser, RawDescriptionHelpFormatter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from biblioteca import Biblioteca  # noqa: E402
from edicion import OPERACIONES, Sesion, indice, numeros  # noqa: E402
from proyecto import ErrorProyecto, Proyecto  # noqa: E402
from puente import enviar_orden, leer_sesion  # noqa: E402

CARPETA = Path(__file__).resolve().parent
GUIA = """\
Coordenadas
  Celda de sala ......... x,y            (columna, fila de la capa; 0,0 arriba a la izquierda)
  Zona .................. x0,y0,x1,y1    (esquinas incluidas) · todo · seleccion (la del editor)
  Tile del Tile Set ..... col,fila       (de su hoja; mira «tileset NOMBRE --png hoja.png»)
                          #n · vacio · sufijo :m (espejo) :f (volteo) :r (giro 90°), p. ej. 4,21:m
  Mezcla aleatoria ...... "4,21*3|5,21*1"
  SALA «actual» y CAPA «actual» usan lo que tengas abierto en el editor del navegador.

Flujo recomendado para una IA
  1. cli.py proyecto                         salas y Tile Sets
  2. cli.py sala rm_sala                     capas, tamaños y zonas ocupadas
  3. cli.py ver rm_sala --png /tmp/sala.png --zona 20,5,50,30
  4. cli.py tileset ts_tejado --png /tmp/tejado.png        (elige tiles por col,fila)
  5. Edita con órdenes sueltas o con un lote: cli.py aplicar rm_sala lote.json --png /tmp/despues.png
     Usa --simular para ver el resultado sin guardar. «deshacer» vuelve al guardado anterior.

Ejemplo de lote (aplicar)
  {"operaciones": [
    {"op": "capa_crear", "nombre": "Camino", "tileset": "ts_suelo", "debajo_de": "Muros_Casa"},
    {"op": "rect", "capa": "Camino", "zona": "34,26,36,40", "tile": "13,1"},
    {"op": "bloque", "capa": "Techo_Casa", "en": "28,10", "origen": "1,26,13,30"},
    {"op": "reemplazar", "capa": "Suelo", "de": "1,10", "a": "1,10*4|2,10*1", "zona": "todo"}
  ]}
  Operaciones: """ + ", ".join(OPERACIONES)


# ----- conexión con el editor abierto (por archivos, sin red) ----------------------------
def sesion_editor(args):
    estado = leer_sesion(args.proyecto_abierto)
    return estado["sesion"] if estado["activa"] else {}


def avisar_editor(args, orden):
    """Deja una orden al editor; si no hay ninguno abierto, caduca sola."""
    try:
        enviar_orden(args.proyecto_abierto, orden)
    except OSError:
        pass


def resolver_sala(args, sala, editor):
    if sala in ("actual", "."):
        if not editor.get("sala"):
            raise ErrorProyecto("No hay ningún editor abierto con una sala; indica el nombre de la sala.")
        return editor["sala"]
    return sala


# ----- salida -----------------------------------------------------------------------------
def emitir(args, datos, texto):
    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=1))
    else:
        print(texto)


def coordenada(tileset, valor):
    if not indice(valor):
        return "."
    i = indice(valor)
    texto = f"{i % tileset['columns']},{i // tileset['columns']}" if tileset else f"#{i}"
    banderas = "".join(l for l, b in (("m", 1 << 28), ("f", 1 << 29), ("r", 1 << 30)) if valor & b)
    return texto + (f":{banderas}" if banderas else "")


def caja_ocupada(capa):
    xs, ys = [], []
    for i, valor in enumerate(capa["cells"]):
        if indice(valor):
            xs.append(i % capa["columns"])
            ys.append(i // capa["columns"])
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def guardar_png(imagen, ruta):
    ruta = Path(ruta).expanduser()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    imagen.save(ruta)
    return str(ruta.resolve())


# ----- órdenes de consulta ------------------------------------------------------------------
def cmd_ayuda(args, proyecto):
    print(GUIA)


def cmd_proyecto(args, proyecto):
    salas, tilesets, avisos = proyecto.inventario()
    datos = {"salas": sorted(salas), "tilesets": [resumen_tileset(t) for t in tilesets.values()],
             "avisos": avisos}
    lineas = [f"Salas ({len(salas)}): " + ", ".join(sorted(salas)), f"Tile Sets ({len(tilesets)}):"]
    lineas += [f"  {t['id']:<26} {t['group']:<28} {t['columns']}×{t['rows']} celdas de "
               f"{t['tileWidth']}×{t['tileHeight']}" for t in sorted(tilesets.values(), key=lambda t: t["group"])]
    lineas += [f"Aviso: {a}" for a in avisos]
    emitir(args, datos, "\n".join(lineas))


def resumen_tileset(t):
    return {"id": t["id"], "nombre": t["label"], "carpeta": t["group"], "columnas": t["columns"],
            "filas": t["rows"], "tile": [t["tileWidth"], t["tileHeight"]], "tiles": t["count"]}


def cmd_tilesets(args, proyecto):
    _, tilesets, _ = proyecto.inventario()
    filtro = (args.filtro or "").casefold()
    elegidos = [t for t in tilesets.values() if filtro in (t["id"] + " " + t["group"] + " " + t["label"]).casefold()]
    emitir(args, [resumen_tileset(t) for t in elegidos],
           "\n".join(f"{t['id']:<26} {t['group']:<28} {t['label']}" for t in elegidos) or "Sin resultados.")


def cmd_tileset(args, proyecto):
    _, tilesets, _ = proyecto.inventario()
    if args.nombre not in tilesets:
        raise ErrorProyecto(f"No existe el Tile Set {args.nombre}. Mira «cli.py tilesets».", 404)
    tileset = tilesets[args.nombre]
    datos = resumen_tileset(tileset)
    texto = (f"{tileset['id']} · {tileset['group']} · {tileset['columns']}×{tileset['rows']} celdas de "
             f"{tileset['tileWidth']}×{tileset['tileHeight']} px · {tileset['count']} tiles\n"
             f"Un tile se nombra col,fila; el índice es fila×{tileset['columns']}+col.")
    if args.png:
        from render import imagen_tileset
        zona = tuple(numeros(args.zona, 4, "La zona")) if args.zona else None
        datos["png"] = guardar_png(imagen_tileset(tileset, zona, args.escala), args.png)
        texto += f"\nImagen: {datos['png']} (columnas arriba, filas a la izquierda)"
    emitir(args, datos, texto)


def cmd_sala(args, proyecto):
    editor = sesion_editor(args)
    resumen, tilesets = proyecto.abrir_sala(resolver_sala(args, args.sala, editor))
    capas = []
    for orden, capa in enumerate(resumen["layers"]):
        caja = caja_ocupada(capa) if capa["columns"] else None
        capas.append({
            "nombre": capa["name"], "tileset": capa["tileset"], "visible": capa["visible"],
            "depth": capa["depth"], "orden": orden, "columnas": capa["columns"], "filas": capa["rows"],
            "tiles": sum(1 for v in capa["cells"] if indice(v)), "ocupado": caja,
        })
    datos = {"sala": resumen["name"], "ancho": resumen["width"], "alto": resumen["height"],
             "capas": capas, "avisos": resumen["warnings"], "revision": resumen["revision"][:12]}
    lineas = [f"{resumen['name']} · {resumen['width']}×{resumen['height']} px · capas de frente a fondo:"]
    for c in capas:
        ocupado = "vacía" if not c["ocupado"] else "ocupa " + ",".join(map(str, c["ocupado"]))
        lineas.append(f"  {c['orden']}. {c['nombre']:<20} {c['tileset'] or 'sin Tile Set':<24} "
                      f"{c['columnas']}×{c['filas']} · {c['tiles']} tiles · {ocupado}"
                      + ("" if c["visible"] else " · oculta"))
    lineas += [f"Aviso: {a}" for a in resumen["warnings"]]
    if editor.get("sala") == resumen["name"]:
        lineas.append(f"En el editor: capa «{editor.get('capa')}», herramienta {editor.get('herramienta')}"
                      + (f", selección {zona_texto(editor['seleccion'])}" if editor.get("seleccion") else "")
                      + (" · CAMBIOS SIN GUARDAR" if editor.get("sinGuardar") else ""))
    emitir(args, datos, "\n".join(lineas))


def zona_texto(sel):
    return f"{sel['x']},{sel['y']},{sel['x'] + sel['ancho'] - 1},{sel['y'] + sel['alto'] - 1}"


def cmd_ver(args, proyecto):
    from render import imagen_sala
    editor = sesion_editor(args)
    sesion = Sesion(proyecto, resolver_sala(args, args.sala, editor), editor)
    nombres = [n.strip() for n in args.capas.split(",")] if args.capas else None
    referencia = next((c for c in sesion.capas if c["columns"]), None)
    zona = sesion.zona(args.zona, referencia) if args.zona and referencia else None
    ruta = guardar_png(imagen_sala(sesion.resumen, sesion.capas, sesion.tilesets, zona, nombres, args.escala), args.png)
    emitir(args, {"png": ruta}, f"Imagen: {ruta} (columnas arriba, filas a la izquierda)")


def cmd_leer(args, proyecto):
    editor = sesion_editor(args)
    sesion = Sesion(proyecto, resolver_sala(args, args.sala, editor), editor)
    capa = sesion.capa(None if args.capa == "actual" else args.capa)
    tileset = sesion.tilesets.get(capa["tileset"])
    caja = sesion.zona(args.zona, capa) if args.zona else caja_ocupada(capa)
    if caja is None:
        emitir(args, {"capa": capa["name"], "celdas": []}, f"La capa {capa['name']} está vacía.")
        return
    x0, y0, x1, y1 = caja
    filas = [[coordenada(tileset, sesion.leer(capa, x, y)) for x in range(x0, x1 + 1)] for y in range(y0, y1 + 1)]
    ancho = max(4, max(len(t) for fila in filas for t in fila))
    lineas = [f"Capa {capa['name']} ({capa['tileset']}) · zona {x0},{y0},{x1},{y1} · tiles como col,fila de la hoja",
              " " * 5 + "".join(f"{x:>{ancho + 1}}" for x in range(x0, x1 + 1))]
    lineas += [f"{y0 + i:>4} " + "".join(f"{t:>{ancho + 1}}" for t in fila) for i, fila in enumerate(filas)]
    emitir(args, {"capa": capa["name"], "zona": [x0, y0, x1, y1], "filas": filas}, "\n".join(lineas))


def cmd_sellos(args, proyecto):
    sellos = Biblioteca(proyecto).leer()["sellos"]
    emitir(args, sellos if args.json else None, "\n".join(
        f"{s['name']:<24} {s['width']}×{s['height']} · capas: "
        + ", ".join(f"{c['layer']} ({c['tileset']})" for c in s["layers"]) for s in sellos) or "No hay sellos.")


def cmd_reglas(args, proyecto):
    reglas = Biblioteca(proyecto).leer()["reglas"]
    emitir(args, reglas, "\n".join(
        f"{r['name']:<24} {r['tileset']:<24} base #{r['base']} · {sum(1 for v in r['variants'] if v)} variantes"
        for r in reglas) or "No hay reglas de autotile.")


def cmd_historial(args, proyecto):
    editor = sesion_editor(args)
    entradas = proyecto.historial(resolver_sala(args, args.sala, editor))
    emitir(args, entradas, "\n".join(f"{e['fecha']}  {e['origen']:<7} {e['archivo']}" for e in entradas)
           or "No hay guardados anteriores.")


def cmd_deshacer(args, proyecto):
    editor = sesion_editor(args)
    sala = resolver_sala(args, args.sala, editor)
    comprobar_editor(args, sala, editor)
    restaurado = proyecto.deshacer(sala)
    avisar_editor(args, {"tipo": "aviso", "sala": sala, "texto": "Se deshizo el último guardado."})
    fecha = restaurado.split("-")
    cuando = f"{fecha[1][:2]}:{fecha[1][2:4]}:{fecha[1][4:6]}" if len(fecha) > 2 else restaurado
    emitir(args, {"restaurado": restaurado},
           f"Sala {sala} devuelta a como estaba antes del guardado de las {cuando}. "
           "Repite «deshacer» para retroceder más.")


# ----- órdenes de edición -------------------------------------------------------------------
def comprobar_editor(args, sala, editor):
    if editor.get("sala") == sala and editor.get("sinGuardar") and not args.forzar:
        raise ErrorProyecto(f"El editor del navegador tiene cambios sin guardar en {sala}. "
                            "Guárdalos (Ctrl+S) o repite con --forzar para descartarlos al recargar.", 409)


def operaciones_de(args):
    """Convierte cada orden suelta en una operación del mismo formato que los lotes."""
    capa = None if getattr(args, "capa", None) == "actual" else getattr(args, "capa", None)
    orden = args.orden
    if orden == "aplicar":
        texto = sys.stdin.read() if args.archivo == "-" else Path(args.archivo).read_text(encoding="utf-8")
        lote = json.loads(texto)
        return lote["operaciones"] if isinstance(lote, dict) else lote
    tablas = {
        "pintar": lambda: {"op": "pintar", "capa": capa, "en": args.pos, "tile": args.tile},
        "linea": lambda: {"op": "linea", "capa": capa, "desde": args.desde, "hasta": args.hasta, "tile": args.tile},
        "rect": lambda: {"op": "rect", "capa": capa, "zona": args.zona, "tile": args.tile, "borde": args.borde},
        "rellenar": lambda: {"op": "rellenar", "capa": capa, "en": args.pos, "tile": args.tile, "zona": args.limite},
        "borrar": lambda: {"op": "borrar", "capa": capa, "zona": args.zona},
        "reemplazar": lambda: {"op": "reemplazar", "capa": capa, "de": args.de, "a": args.a, "zona": args.zona},
        "bloque": lambda: {"op": "bloque", "capa": capa, "en": args.pos, "origen": args.origen},
        "copiar": lambda: {"op": "copiar", "zona": args.zona, "en": args.pos, "mover": args.mover,
                           "capas": [c.strip() for c in args.capas.split(",")] if args.capas else None},
        "sello": lambda: {"op": "sello", "nombre": args.nombre, "en": args.pos, "capa": capa},
        "autotile": lambda: {"op": "autotile", "capa": capa, "zona": args.zona, "regla": args.regla},
        "capa-crear": lambda: {"op": "capa_crear", "nombre": args.nombre, "tileset": args.tileset,
                               "encima_de": args.encima_de, "debajo_de": args.debajo_de},
        "capa-renombrar": lambda: {"op": "capa_renombrar", "capa": capa, "nombre": args.nombre},
        "capa-quitar": lambda: {"op": "capa_quitar", "capa": capa},
        "capa-mover": lambda: {"op": "capa_mover", "capa": capa, "encima_de": args.encima_de,
                               "debajo_de": args.debajo_de},
        "capa-visible": lambda: {"op": "capa_visible", "capa": capa, "visible": args.visible == "si"},
    }
    return [tablas[orden]()]


def cmd_editar(args, proyecto):
    editor = sesion_editor(args)
    sala = resolver_sala(args, args.sala, editor)
    sesion = Sesion(proyecto, sala, editor, args.semilla)
    resultados = []
    for numero, op in enumerate(operaciones_de(args), 1):
        try:
            resultados.append(sesion.ejecutar(op))
        except ErrorProyecto as exc:
            raise ErrorProyecto(f"Operación {numero} ({op.get('op')}): {exc}", exc.estado) from None
        except (KeyError, TypeError) as exc:
            raise ErrorProyecto(f"Operación {numero} ({op.get('op')}): falta o sobra el campo {exc}.") from None

    caja = zona_cambios(sesion)
    datos = {"sala": sala, "operaciones": resultados, "celdas": sesion.total_cambios(),
             "zona_cambiada": caja, "guardado": False}
    if sesion.hay_cambios() and not args.simular:
        comprobar_editor(args, sala, editor)
        nuevo = sesion.guardar("cli")
        datos["guardado"] = True
        datos["revision"] = nuevo["revision"][:12]
        if caja or sesion.estructura:
            avisar_editor(args, {
                "tipo": "enfocar", "sala": sala, "zona": caja, "mover": args.enfocar,
                "texto": "; ".join(resultados)[:240],
            })
    if args.png:
        from render import imagen_sala
        referencia = next((c for c in sesion.capas if c["columns"]), None)
        zona = None
        if caja and referencia:
            margen = 4
            zona = (max(0, caja[0] - margen), max(0, caja[1] - margen),
                    min(referencia["columns"] - 1, caja[2] + margen), min(referencia["rows"] - 1, caja[3] + margen))
        imagen = imagen_sala(sesion.resumen, sesion.capas, sesion.tilesets, zona, None, args.escala,
                             [caja] if caja else ())
        datos["png"] = guardar_png(imagen, args.png)

    estado = ("Guardado." if datos["guardado"] else "Simulación: no se guardó nada." if args.simular
              else "Sin cambios.")
    celdas = (f"{sesion.total_cambios()} celdas cambiadas" + (f" en la zona {','.join(map(str, caja))}." if caja else ".")
              if caja or not sesion.estructura else "Cambios en las capas.")
    lineas = [f"· {r}" for r in resultados] + [f"{estado} {celdas}"]
    if datos.get("png"):
        lineas.append(f"Vista: {datos['png']} (el recuadro rojo marca lo que cambió)")
    emitir(args, datos, "\n".join(lineas))


def zona_cambios(sesion):
    xs, ys = [], []
    for nombre, indices in sesion.cambiadas.items():
        capa = next((c for c in sesion.capas if c["name"] == nombre), None)
        if capa is None:
            continue
        for i in indices:
            xs.append(i % capa["columns"])
            ys.append(i // capa["columns"])
    return [min(xs), min(ys), max(xs), max(ys)] if xs else None


def cmd_sello_guardar(args, proyecto):
    editor = sesion_editor(args)
    sesion = Sesion(proyecto, resolver_sala(args, args.sala, editor), editor)
    nombres = [c.strip() for c in args.capas.split(",")] if args.capas else None
    capas = [sesion.capa(n) for n in nombres] if nombres else [c for c in sesion.capas if c["columns"]]
    x0, y0, x1, y1 = sesion.zona(args.zona, capas[0])
    entradas = []
    for capa in capas:
        celdas = [sesion.leer(capa, x, y) or 0 for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
        if any(indice(v) for v in celdas):
            entradas.append({"tileset": capa["tileset"], "layer": capa["name"], "cells": celdas})
    if not entradas:
        raise ErrorProyecto("La zona no tiene tiles en esas capas.")
    biblioteca = Biblioteca(proyecto)
    previo = next((s for s in biblioteca.leer()["sellos"] if s["name"].casefold() == args.nombre.casefold()), None)
    sello = {"id": previo["id"] if previo else None, "name": args.nombre,
             "width": x1 - x0 + 1, "height": y1 - y0 + 1, "layers": entradas}
    biblioteca.aplicar({"accion": "guardar_sello", "sello": sello})
    emitir(args, sello, f"Sello «{args.nombre}» guardado: {sello['width']}×{sello['height']} en "
           f"{len(entradas)} capas ({', '.join(e['layer'] for e in entradas)}).")


def cmd_sello_quitar(args, proyecto):
    biblioteca = Biblioteca(proyecto)
    sello = biblioteca.buscar("sellos", args.nombre)
    biblioteca.aplicar({"accion": "quitar_sello", "id": sello["id"]})
    emitir(args, {"quitado": sello["name"]}, f"Sello «{sello['name']}» quitado.")


def cmd_tileset_importar(args, proyecto):
    from recursos import importar_tileset
    ancho, _, alto = args.tile.lower().partition("x")
    info = importar_tileset(proyecto, args.png, args.nombre, args.carpeta, int(ancho), int(alto or ancho))
    texto = (f"Tile Set {info['tileset']} creado en Sprites/Tiles/{info['carpeta']}: "
             f"{info['columnas']}×{info['filas']} celdas, {info['tiles']} tiles.")
    if info["fila_vacia_añadida"]:
        texto += "\nLa celda 0 estaba ocupada: se añadió una fila vacía arriba (GameMaker la reserva para borrar)."
    texto += "\nRecarga el proyecto en GameMaker para verlo en el IDE; el editor lo detecta solo."
    emitir(args, info, texto)


def cmd_editor(args, proyecto):
    if args.accion == "estado":
        estado = leer_sesion(proyecto)
        s = estado["sesion"]
        if not estado["activa"]:
            emitir(args, estado, "No hay ningún editor abierto (se arranca con "
                   "python3 -B editor_tiles.py).")
            return
        lineas = [f"Sala: {s.get('sala')} · capa: {s.get('capa')} · herramienta: {s.get('herramienta')}"
                  + (" · CAMBIOS SIN GUARDAR" if s.get("sinGuardar") else "")]
        if s.get("seleccion"):
            lineas.append(f"Selección: {zona_texto(s['seleccion'])} (úsala con la zona «seleccion»)")
        if s.get("cursor"):
            lineas.append(f"Cursor: {s['cursor']['x']},{s['cursor']['y']}")
        if s.get("pincel"):
            p = s["pincel"]
            lineas.append(f"Pincel: {p.get('tileset')} · {p.get('descripcion')}")
        emitir(args, estado, "\n".join(lineas))
        return
    if args.accion == "enfocar":
        orden = {"tipo": "enfocar", "sala": args.sala, "mover": True,
                 "zona": numeros(args.zona, 4, "La zona") if args.zona else None}
    elif args.accion == "abrir":
        orden = {"tipo": "abrir", "sala": args.sala}
    else:
        orden = {"tipo": "aviso", "texto": args.texto}
    if not leer_sesion(proyecto)["activa"]:
        raise ErrorProyecto("No hay ningún editor abierto que pueda recibir la orden.")
    enviar_orden(proyecto, orden)
    emitir(args, orden, "Orden enviada al editor.")


# ----- argumentos -----------------------------------------------------------------------------
def construir():
    comun = ArgumentParser(add_help=False)
    comun.add_argument("--proyecto", type=Path, default=SUPPRESS,
                       help="carpeta del proyecto de GameMaker (con el .yyp) o el archivo .yyp; "
                            "por defecto, la carpeta actual")
    comun.add_argument("--json", action="store_true", default=SUPPRESS, help="salida en JSON")

    edicion = ArgumentParser(add_help=False, parents=[comun])
    edicion.add_argument("--simular", action="store_true", help="aplica en memoria sin guardar")
    edicion.add_argument("--png", help="guarda una vista del resultado con la zona cambiada marcada")
    edicion.add_argument("--escala", type=int, default=3)
    edicion.add_argument("--forzar", action="store_true", help="guarda aunque el editor tenga cambios sin guardar")
    edicion.add_argument("--enfocar", action="store_true", help="mueve la vista del editor a lo que cambió")
    edicion.add_argument("--semilla", type=int, help="semilla para que las mezclas sean reproducibles")

    raiz = ArgumentParser(prog="cli.py", description=__doc__, formatter_class=RawDescriptionHelpFormatter,
                          parents=[comun])
    sub = raiz.add_subparsers(dest="orden", required=True, metavar="ORDEN")

    def orden(nombre, ayuda, funcion, base=comun):
        p = sub.add_parser(nombre, help=ayuda, description=ayuda, parents=[base])
        p.set_defaults(funcion=funcion)
        return p

    orden("ayuda", "guía de coordenadas, flujo para IA y formato de los lotes", cmd_ayuda)
    orden("proyecto", "salas y Tile Sets del proyecto", cmd_proyecto)
    p = orden("tilesets", "lista los Tile Sets (filtra por texto)", cmd_tilesets)
    p.add_argument("filtro", nargs="?")
    p = orden("tileset", "datos de un Tile Set y su hoja con coordenadas", cmd_tileset)
    p.add_argument("nombre")
    p.add_argument("--png", help="ruta donde guardar la hoja ampliada con col,fila")
    p.add_argument("--zona", help="parte de la hoja: c0,f0,c1,f1")
    p.add_argument("--escala", type=int, default=3)
    p = orden("tileset-importar", "crea un Tile Set nuevo a partir de un PNG", cmd_tileset_importar)
    p.add_argument("png")
    p.add_argument("--nombre", required=True, help="ts_algo")
    p.add_argument("--carpeta", default="Importados", help="dentro de Sprites/Tiles, p. ej. «Pixel Crawler/Exterior»")
    p.add_argument("--tile", default="16x16", help="tamaño de tile, p. ej. 16x16")

    p = orden("sala", "capas de una sala, con lo que ocupa cada una", cmd_sala)
    p.add_argument("sala")
    p = orden("ver", "guarda un PNG de la sala con coordenadas", cmd_ver)
    p.add_argument("sala")
    p.add_argument("--png", required=True)
    p.add_argument("--zona")
    p.add_argument("--capas", help="sólo estas capas, separadas por comas")
    p.add_argument("--escala", type=int, default=2)
    p = orden("leer", "muestra las celdas de una capa como col,fila de su Tile Set", cmd_leer)
    p.add_argument("sala")
    p.add_argument("capa")
    p.add_argument("--zona", help="por defecto, la parte ocupada")

    def edita(nombre, ayuda, *posicionales):
        p = orden(nombre, ayuda, cmd_editar, edicion)
        p.add_argument("sala")
        for arg in posicionales:
            p.add_argument(arg)
        return p

    edita("pintar", "pinta un tile en una o varias celdas («x,y;x,y»)", "capa", "pos", "tile")
    edita("linea", "pinta una línea recta", "capa", "desde", "hasta", "tile")
    edita("rect", "rellena un rectángulo", "capa", "zona", "tile").add_argument(
        "--borde", action="store_true", help="sólo el contorno")
    edita("rellenar", "rellena la región contigua del mismo tile", "capa", "pos", "tile").add_argument(
        "--limite", help="no salir de esta zona")
    edita("borrar", "vacía una zona («todo» para la capa entera)", "capa", "zona")
    edita("reemplazar", "cambia un tile por otro (o por una mezcla)", "capa", "de", "a").add_argument(
        "--zona", default="todo")
    edita("bloque", "copia un rectángulo de la hoja del Tile Set (c0,f0,c1,f1) en pos", "capa", "pos", "origen")
    p = edita("copiar", "copia una zona a otra posición en todas las capas (o --capas)", "zona", "pos")
    p.add_argument("--capas")
    p.add_argument("--mover", action="store_true", help="vacía la zona de origen")
    edita("sello", "coloca un sello guardado (puede ocupar varias capas)", "nombre", "pos").add_argument(
        "--capa", help="capa destino si el sello es de una sola capa")
    edita("autotile", "aplica una regla de autotile a una zona", "capa", "zona").add_argument(
        "--regla", required=True)
    p = edita("capa-crear", "añade una capa de tiles", "nombre", "tileset")
    p.add_argument("--encima-de")
    p.add_argument("--debajo-de")
    edita("capa-renombrar", "cambia el nombre de una capa", "capa", "nombre")
    edita("capa-quitar", "elimina una capa de tiles", "capa")
    p = edita("capa-mover", "cambia la superposición de una capa", "capa")
    p.add_argument("--encima-de")
    p.add_argument("--debajo-de")
    edita("capa-visible", "muestra u oculta una capa", "capa", "visible").set_defaults()
    edita("aplicar", "aplica un lote JSON de operaciones de una vez («-» lee la entrada)", "archivo")

    orden("sellos", "lista los sellos guardados", cmd_sellos)
    p = orden("sello-guardar", "guarda una zona de la sala como sello (todas las capas o --capas)", cmd_sello_guardar)
    p.add_argument("nombre")
    p.add_argument("sala")
    p.add_argument("zona")
    p.add_argument("--capas")
    p = orden("sello-quitar", "elimina un sello", cmd_sello_quitar)
    p.add_argument("nombre")
    orden("reglas", "lista las reglas de autotile", cmd_reglas)
    p = orden("historial", "guardados anteriores de una sala", cmd_historial)
    p.add_argument("sala")
    p = orden("deshacer", "vuelve al estado anterior al último guardado de la sala", cmd_deshacer)
    p.add_argument("sala")
    p.add_argument("--forzar", action="store_true")

    p = orden("editor", "habla con el editor abierto en el navegador", cmd_editor)
    acciones = p.add_subparsers(dest="accion", required=True, metavar="ACCIÓN")
    acciones.add_parser("estado", help="sala, capa, selección y cursor del editor", parents=[comun])
    q = acciones.add_parser("enfocar", help="lleva la vista del editor a una zona", parents=[comun])
    q.add_argument("sala")
    q.add_argument("zona", nargs="?")
    q = acciones.add_parser("abrir", help="abre una sala en el editor", parents=[comun])
    q.add_argument("sala")
    q = acciones.add_parser("aviso", help="muestra un mensaje en el editor", parents=[comun])
    q.add_argument("texto")
    return raiz


def main(argv=None):
    raiz = construir()
    args = raiz.parse_args(argv)
    args.proyecto = getattr(args, "proyecto", Path.cwd())
    args.json = getattr(args, "json", False)
    if args.orden == "capa-visible" and args.visible not in ("si", "no"):
        raiz.error("capa-visible espera «si» o «no».")
    try:
        args.proyecto_abierto = Proyecto(args.proyecto)
        args.funcion(args, args.proyecto_abierto)
    except ErrorProyecto as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
