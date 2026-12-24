# Editor de tiles para GameMaker

Editor de tiles para proyectos de **GameMaker Studio 2 / GameMaker** (probado con GameMaker LTS 2026) con interfaz en el navegador y una CLI pensada también para agentes de IA (Codex, Claude…).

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

Apache License 2.0. Consulta [LICENSE](LICENSE).
