# TileEdit

**TileEdit** is a tile editor for **GameMaker Studio 2 / GameMaker** projects (tested with GameMaker LTS 2026). It combines a local browser interface for painting tile layers with a command-line interface (CLI) designed to be used by people and AI agents alike.

It reads the Tile Sets and rooms of a GameMaker project (`.yyp`, `tilesets/`, `rooms/`), lets you paint tile layers, and writes rooms back in GameMaker's own format, with change history and backups. The interface and the full documentation are in Spanish; this is the English overview.

![TileEdit — demo room rendered by the editor](docs/preview.png)

*Room from the bundled demo project (`examples/demo`), rendered by the editor itself.*

## Features

- **Browser UI** on `http://127.0.0.1:8765`: layers, tile palette, stamps, autotile rules, tile blending, selection, undo/redo and history.
- **Layers**: show/hide, lock, rename, reorder, create and remove.
- **Tools**: pencil, eraser, fill, rectangle, line, stamp, selection, autotile, eyedropper and pan; brush sizes from 1×1 to 8×8.
- **Tile transforms** (mirror, flip, rotate 90°) and **random blend** with weights.
- **Multi-layer stamps** and **autotile** rules, saved inside the project (`.editor_tiles/biblioteca.json`).
- **History**: every save keeps a backup of the room (last 40 per room) and can be undone.
- **Live reload**: changes saved from GameMaker or the CLI show up instantly; warns when you have unsaved edits.
- **CLI** (`cli.py`) for querying, batch editing, PNG previews (`--png`), JSON output (`--json`) and bridging with the open editor.
- **Import PNG tile sheets** as new Tile Sets (`tileset-importar`, requires Pillow).
- **Zero setup**: the editor itself needs no third-party Python packages, only Python 3.10+.

## Requirements

- Python 3.10 or newer.
- [Pillow](https://pypi.org/project/pillow/) only for PNG output (`--png`) and importing tile sheets: `python3 -m pip install --user pillow`.

## Quick start

```bash
git clone https://github.com/ZeratrosXaerocSH/Game-Maker-TileEdit.git
cd Game-Maker-TileEdit
python3 -B editor_tiles.py --proyecto /path/to/your_project
```

The editor opens in your browser at `http://127.0.0.1:8765`.

- `--proyecto` accepts the folder that contains the `.yyp` (when it is the only one) or the `.yyp` file itself. If omitted, the current directory is used, so you can run `python3 -B /path/to/Game-Maker-TileEdit/editor_tiles.py` from inside your game folder.
- `--puerto` changes the port (default `8765`) and `--sin-abrir` prevents the browser from opening automatically. Press `Ctrl+C` in the terminal to stop the server.
- Save the room in GameMaker before editing it here, and reload it in GameMaker after saving in TileEdit. Back up your project before using it for the first time.

## Try the demo

`examples/demo` is a small GameMaker project with original pixel art (one room, two 16×16 tile sets, three layers) generated for this repository:

```bash
python3 -B editor_tiles.py --proyecto examples/demo
```

## Data stored in your project

TileEdit keeps its own data inside the GameMaker project, in `.editor_tiles/`: the stamp and rule library (`biblioteca.json`), the save history (`historial/`), undo backups (`deshechos/`) and the session shared with the CLI. Add these lines to your game's `.gitignore` if you don't want to version them:

```gitignore
.editor_tiles/historial/
.editor_tiles/deshechos/
.editor_tiles/sesion.json
.editor_tiles/ordenes/
.editor_tiles/bloqueo
```

## CLI and AI agents

The CLI (`cli.py`) exposes everything needed to inspect and edit rooms without opening the browser. Agent instructions live in [AGENTS.md](AGENTS.md):

```bash
python3 -B cli.py --proyecto /path/to/your_project sala rm_sala
python3 -B cli.py --proyecto /path/to/your_project ver rm_sala --png /tmp/room.png
python3 -B cli.py --proyecto /path/to/your_project rect rm_sala Suelo 10,10,20,12 3,1 --simular --png /tmp/preview.png
python3 -B cli.py --proyecto /path/to/your_project deshacer rm_sala
python3 -B cli.py --proyecto /path/to/your_project ayuda
```

If the editor is open, changes saved from the CLI appear on screen immediately, and the CLI can target the current room, layer, selection and cursor.

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

---

# TileEdit — Documentación en español

Editor de tiles para proyectos de **GameMaker Studio 2 / GameMaker** (probado con GameMaker LTS 2026) con interfaz en el navegador y una CLI pensada también para agentes de IA (Codex, Claude…). La interfaz y esta documentación están en español; arriba tienes un resumen en inglés.

Lee los Tile Sets y las salas del proyecto (`.yyp`, `tilesets/`, `rooms/`), permite pintar las capas de tiles y guarda las salas con el mismo formato que GameMaker, con historial de cambios y copias de seguridad.

## Requisitos

- Python 3.10 o posterior. Para usar el editor no hay que instalar nada.
- Pillow sólo hace falta para que la CLI genere imágenes (`--png`) o importe hojas PNG: `python3 -m pip install --user pillow`.

## Cómo empezar

```bash
git clone https://github.com/ZeratrosXaerocSH/Game-Maker-TileEdit.git
cd Game-Maker-TileEdit
python3 -B editor_tiles.py --proyecto /ruta/a/tu_proyecto
```

El editor se abre en el navegador en `http://127.0.0.1:8765`.

- `--proyecto` puede ser la carpeta que contiene el `.yyp` (si sólo hay uno) o el archivo `.yyp`. Si no se indica, se usa la carpeta actual: puedes entrar en la carpeta de tu proyecto y ejecutar `python3 -B /ruta/a/Game-Maker-TileEdit/editor_tiles.py`.
- `--puerto` cambia el puerto (8765 por defecto) y `--sin-abrir` evita que se abra el navegador. Para cerrarlo, pulsa Ctrl+C en la terminal.

Los datos propios del editor se guardan dentro del proyecto, en `.editor_tiles/`: la biblioteca de sellos y reglas (`biblioteca.json`), el historial de guardados (`historial/`), las copias de `deshacer` (`deshechos/`) y la sesión que comparte con la CLI. Si no quieres versionar el historial ni la sesión, añade esto al `.gitignore` de tu juego:

```gitignore
.editor_tiles/historial/
.editor_tiles/deshechos/
.editor_tiles/sesion.json
.editor_tiles/ordenes/
.editor_tiles/bloqueo
```

> Guarda en GameMaker los cambios de una sala antes de editarla aquí. Después de guardar en el editor, recárgala en GameMaker. Haz una copia de seguridad del proyecto antes de usarlo por primera vez.

## Probar sin tu proyecto (demo)

El repositorio incluye un proyecto GameMaker de ejemplo en `examples/demo`, con arte original y sin dependencias externas: una sala (`rm_demo`), dos Tile Sets de 16×16 y tres capas. Para abrirlo:

```bash
python3 -B editor_tiles.py --proyecto examples/demo
```

Los datos que cree el editor al abrirlo (`.editor_tiles/`) están excluidos del repositorio.

## La pantalla

- **Capas** (izquierda). Las capas de arriba se dibujan delante. Cada una tiene un ojo para mostrarla u ocultarla y un candado para no pintarla sin querer. Debajo del nombre se ve su Tile Set y cuántos tiles tiene. Haz doble clic en el nombre para renombrarla y arrastra los puntos para reordenarla. **Atenuar el resto** (D) aclara las capas que no estás editando.
- **Mapa** (centro). Arriba están las herramientas, las transformaciones y el pincel. Abajo, la celda bajo el ratón (en celdas y en píxeles), el tile que hay en ella y el zoom.
- **Panel lateral** (derecha). Ensánchalo arrastrando su borde izquierdo. Tiene tres pestañas:
  - **Tiles**: busca el Tile Set (están agrupados por carpeta) y elige tiles en la hoja. Haz zoom con *Ajustar*, 1×, 2× o 3×, o con Ctrl+rueda. Al pasar el ratón ves el `col,fila` de cada tile. **Recientes** guarda los últimos pinceles que usaste, de cualquier Tile Set.
  - **Sellos**: trozos guardados para reutilizarlos. Un sello puede ocupar varias capas: por ejemplo, una casa entera con su tejado, sus muros y sus ventanas.
  - **Autotile**: reglas que eligen la variante de cada tile según sus vecinos.

## Herramientas

| Tecla | Herramienta |
|---|---|
| B | Lápiz. Con Mayús+clic traza una recta desde el último punto |
| E | Borrar |
| F | Rellenar la región contigua |
| R | Rectángulo |
| S | Sello |
| V | Selección. Arrastra dentro de ella para moverla |
| A | Autotile. Mayús+arrastrar hace un rectángulo |
| I o clic derecho | Tomar un tile del mapa. Si la capa activa está vacía en esa celda, lo busca en las demás y la activa. Arrastrando con el clic derecho copias un trozo como sello |
| H, Espacio o rueda pulsada | Mover la vista |

Otros atajos:

- **X**, **Y**, **Z**: espejo, volteo y giro de 90° del pincel. Funciona con un tile, con un sello y con sellos de varias capas.
- **[** y **]**: tamaño del pincel (de 1×1 a 8×8).
- **M**: mezcla de tiles.
- **G**: cuadrícula.
- **0**: encuadrar la sala. **1**: tamaño real.
- Con una selección:
  - **Ctrl+C**, **Ctrl+X** y **Ctrl+V**: copiar, cortar y pegar.
  - **Supr**: vaciar la zona.
  - **Ctrl+A**: seleccionar la capa entera.
  - **Esc**: quitar la selección o cancelar el trazo en curso.
- **Ctrl+Z** y **Ctrl+Mayús+Z**: deshacer y rehacer. **Ctrl+S**: guardar. **?**: ayuda.

Si arrastras sobre la hoja de la paleta, eliges varios tiles a la vez y el editor pasa a la herramienta Sello.

## Mezcla de tiles

Con **Mezcla** (M) activada, cada pulsación en la paleta añade o quita un tile. Los pesos fijan cuánto sale cada uno: con 3 y 1 salen al 75 % y al 25 %. El lápiz, el rectángulo y el relleno sortean un tile por casilla.

## Sellos

- **Guardar sello** (o **Guardar el pincel** en la pestaña Sellos) guarda lo que tengas elegido en la paleta o tomado del mapa.
- **Guardar la selección (todas las capas)** guarda la zona marcada con Selección de todas las capas visibles a la vez.

Al colocar un sello de varias capas, cada parte va a la capa con el mismo nombre y Tile Set (o a otra con su Tile Set). Si no existe, el editor la crea.

Los sellos y las reglas de autotile se guardan en `.editor_tiles/biblioteca.json`, dentro del proyecto. Las reglas que tuvieras en el navegador se pasan ahí la primera vez que abras el editor.

## Autotile

1. En la pestaña Tiles, elige el tile base.
2. En Autotile, pulsa **+** para crear una regla.
3. Elige una combinación de vecinos y pulsa en la hoja la variante que le toca. Los tiles de la regla salen marcados en azul.

Con la herramienta Autotile (A), las celdas contiguas se ajustan solas. Borrar también recoloca las variantes de los vecinos.

## Cambios desde fuera y GameMaker

El indicador **En vivo** confirma que el editor sigue lo que pasa en el proyecto:

- **Tile Sets nuevos o modificados** (desde el IDE o con `tileset-importar`): aparecen sin recargar la página.
- **La sala cambia en disco** (la ha guardado la IDE o la CLI): si no tienes cambios pendientes, se recarga sola, conservando la vista y la capa activa. Si los tienes, una banda te avisa. Para guardar hay que recargar primero; lo que copies con Ctrl+C sobrevive a la recarga.

## Historial

Cada guardado, del editor o de la CLI, deja una copia de cómo estaba la sala en `.editor_tiles/historial/` (las últimas 40 de cada sala). Desde **Historial** puedes ver la lista y **deshacer el último guardado**.

## Conectar una IA (Codex, Claude…)

La IA maneja el editor desde la terminal con `cli.py`. Sus instrucciones están en [AGENTS.md](AGENTS.md). Con el editor abierto:

- Lo que guarda la IA aparece al momento en tu pantalla, con la zona resaltada.
- La IA puede trabajar con tu selección y tu cursor: «rellena la selección con agua», «pon el sello de la casa donde tengo el ratón».
- Si tienes cambios sin guardar, la CLI se niega a guardar encima.
- La comunicación va por archivos en `.editor_tiles/`, así que funciona aunque la IA trabaje en un entorno aislado sin red.

Ejemplos de la CLI (sustituye `/ruta/a/Game-Maker-TileEdit` por donde tengas clonado este repositorio):

```bash
python3 -B /ruta/a/Game-Maker-TileEdit/cli.py --proyecto /ruta/a/tu_proyecto sala rm_sala
python3 -B /ruta/a/Game-Maker-TileEdit/cli.py --proyecto /ruta/a/tu_proyecto tileset ts_tejado --png /tmp/tejado.png
python3 -B /ruta/a/Game-Maker-TileEdit/cli.py --proyecto /ruta/a/tu_proyecto rect actual Suelo seleccion 1,10 --simular --png /tmp/vista.png
python3 -B /ruta/a/Game-Maker-TileEdit/cli.py --proyecto /ruta/a/tu_proyecto aplicar rm_sala lote.json
python3 -B /ruta/a/Game-Maker-TileEdit/cli.py --proyecto /ruta/a/tu_proyecto deshacer rm_sala
```

Si ejecutas la CLI desde la carpeta de tu proyecto, `--proyecto` no hace falta.

`tileset-importar` crea un Tile Set nuevo (recurso y sprite) dentro de `Sprites/Tiles/` del proyecto a partir de un PNG; necesita Pillow y que el proyecto tenga esa estructura de carpetas.

## Licencia

Apache License 2.0. Consulta [LICENSE](LICENSE) y [NOTICE](NOTICE). Los cambios de cada versión están en [CHANGELOG.md](CHANGELOG.md).
