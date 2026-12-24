#!/usr/bin/env python3
"""Sirve el editor de tiles en el navegador local."""

from argparse import ArgumentParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Lock, Thread
import time
from urllib.parse import parse_qs, urlencode, urlsplit
import webbrowser

from biblioteca import Biblioteca
from proyecto import ErrorProyecto, Proyecto
from puente import escribir_sesion, leer_sesion, recoger_ordenes


CARPETA = Path(__file__).resolve().parent
ESTATICOS = {
    "/": ("index.html", "text/html"),
    "/editor.css": ("editor.css", "text/css"),
    "/editor.js": ("editor.js", "text/javascript"),
    "/tiles.js": ("tiles.js", "text/javascript"),
}
TIPOS_ORDEN = {"enfocar", "abrir", "aviso"}


class Servidor(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, puerto, proyecto):
        super().__init__(("127.0.0.1", puerto), Peticion)
        self.proyecto = proyecto
        self.biblioteca = Biblioteca(proyecto)
        self.guardado = Lock()
        self.memoria = Lock()
        self.ordenes = []
        self.ultima_orden = 0
        self.host = f"127.0.0.1:{self.server_port}"
        self.origen = f"http://{self.host}"

    def ordenes_desde(self, ultima):
        for orden in recoger_ordenes(self.proyecto):
            self.encolar(orden)
        with self.memoria:
            return [orden for orden in self.ordenes if orden["id"] > ultima], self.ultima_orden

    def encolar(self, orden):
        with self.memoria:
            self.ultima_orden += 1
            orden = {"hora": time.time(), **orden, "id": self.ultima_orden}
            self.ordenes = (self.ordenes + [orden])[-50:]
        return orden


class Peticion(BaseHTTPRequestHandler):
    def log_message(self, formato, *argumentos):
        pass  # El sondeo de cambios generaría una línea por segundo.

    def enviar(self, datos, tipo, estado=200):
        self.send_response(estado)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' blob: data:; object-src 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(datos)

    def json(self, contenido, estado=200):
        self.enviar(json.dumps(contenido, ensure_ascii=False).encode("utf-8"),
                    "application/json; charset=utf-8", estado)

    def comprobar_host(self):
        if self.headers.get("Host") != self.server.host:
            raise ErrorProyecto(f"Abre el editor desde {self.server.origen}.", 403)

    def cuerpo(self):
        if self.headers.get("Origin") != self.server.origen:
            raise ErrorProyecto("Sólo el editor local o la CLI pueden modificar el proyecto.", 403)
        if self.headers.get_content_type() != "application/json":
            raise ErrorProyecto("Se esperaba una solicitud JSON.", 415)
        longitud = int(self.headers.get("Content-Length") or 0)
        if not 0 < longitud <= 32 * 1024 * 1024:
            raise ErrorProyecto("La solicitud está vacía o es demasiado grande.")
        return json.loads(self.rfile.read(longitud))

    def do_GET(self):
        try:
            self.comprobar_host()
            url = urlsplit(self.path)
            if url.path in ESTATICOS:
                archivo, tipo = ESTATICOS[url.path]
                self.enviar((CARPETA / archivo).read_bytes(), f"{tipo}; charset=utf-8")
                return

            servidor = self.server
            proyecto = servidor.proyecto
            consulta = parse_qs(url.query)
            nombre = consulta.get("nombre", [""])[0]
            if url.path == "/api/estado":
                sala = consulta.get("sala", [""])[0]
                ultima = int(consulta.get("orden", ["0"])[0] or 0)
                ordenes, maxima = servidor.ordenes_desde(ultima)
                self.json({
                    "proyecto": proyecto.firma_proyecto(),
                    "sala": proyecto.revision_sala(sala) if sala else None,
                    "biblioteca": servidor.biblioteca.firma(),
                    "ordenes": ordenes, "ultimaOrden": maxima,
                })
            elif url.path == "/api/proyecto":
                salas, tilesets, advertencias = proyecto.inventario()
                paletas = []
                for info in tilesets.values():
                    datos = {clave: valor for clave, valor in info.items() if clave not in ("image", "ref")}
                    datos["url"] = "/api/atlas?" + urlencode({"nombre": info["id"], "v": info["version"]})
                    paletas.append(datos)
                paletas.sort(key=lambda t: (t["group"].casefold(), t["label"].casefold()))
                self.json({"id": proyecto.id, "name": proyecto.nombre, "rooms": sorted(salas),
                           "tilesets": paletas, "warnings": advertencias, "firma": proyecto.firma_proyecto()})
            elif url.path == "/api/sala":
                salas, tilesets, _ = proyecto.inventario()
                self.json(proyecto.cargar_sala(nombre, salas, tilesets)[4])
            elif url.path == "/api/atlas":
                _, tilesets, _ = proyecto.inventario()
                if nombre not in tilesets:
                    raise ErrorProyecto("Ese Tile Set no existe.", 404)
                self.enviar(tilesets[nombre]["image"].read_bytes(), "image/png")
            elif url.path == "/api/biblioteca":
                self.json(servidor.biblioteca.documento())
            elif url.path == "/api/sesion":
                self.json(leer_sesion(proyecto))
            elif url.path == "/api/historial":
                self.json({"historial": proyecto.historial(nombre)})
            else:
                raise ErrorProyecto("Ruta no disponible.", 404)
        except ErrorProyecto as exc:
            self.json({"error": str(exc)}, exc.estado)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            self.json({"error": f"No se pudo leer el proyecto: {exc}"}, 400)

    def do_POST(self):
        try:
            self.comprobar_host()
            servidor = self.server
            solicitud = self.cuerpo()
            if self.path == "/api/sala":
                with servidor.guardado:
                    self.json(servidor.proyecto.guardar_sala(solicitud, "editor"))
            elif self.path == "/api/biblioteca":
                _, tilesets, _ = servidor.proyecto.inventario()
                self.json(servidor.biblioteca.aplicar(solicitud, tilesets))
            elif self.path == "/api/sesion":
                if not isinstance(solicitud, dict):
                    raise ErrorProyecto("La sesión debe ser un objeto.")
                escribir_sesion(servidor.proyecto, solicitud)
                self.json({"ok": True})
            elif self.path == "/api/orden":
                if not isinstance(solicitud, dict) or solicitud.get("tipo") not in TIPOS_ORDEN:
                    raise ErrorProyecto(f"Orden desconocida. Tipos: {', '.join(sorted(TIPOS_ORDEN))}.")
                self.json(servidor.encolar(solicitud))
            elif self.path == "/api/deshacer":
                with servidor.guardado:
                    restaurado = servidor.proyecto.deshacer(solicitud.get("sala", ""))
                self.json({"restaurado": restaurado})
            else:
                raise ErrorProyecto("Ruta no disponible.", 404)
        except ErrorProyecto as exc:
            self.json({"error": str(exc)}, exc.estado)
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            self.json({"error": f"No se pudo completar la operación: {exc}"}, 400)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--proyecto", type=Path, default=Path.cwd(),
                        help="carpeta del proyecto de GameMaker (con el .yyp) o el archivo .yyp; "
                             "por defecto, la carpeta actual")
    parser.add_argument("--puerto", type=int, default=8765)
    parser.add_argument("--sin-abrir", action="store_true", help="no abre el navegador automáticamente")
    argumentos = parser.parse_args()
    try:
        servidor = Servidor(argumentos.puerto, Proyecto(argumentos.proyecto))
    except (ErrorProyecto, OSError, OverflowError) as exc:
        parser.exit(1, f"{exc}\n")

    with servidor:
        print(f"Editor de tiles · {servidor.proyecto.nombre}: {servidor.origen}  ·  Ctrl+C para cerrar",
              flush=True)
        if not argumentos.sin_abrir:
            Thread(target=webbrowser.open_new_tab, args=(servidor.origen,), daemon=True).start()
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
