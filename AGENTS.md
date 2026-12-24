# Editor de tiles: guía para agentes de IA

Esta carpeta contiene el editor de tiles. Un agente (Codex, Claude…) lo maneja con la CLI:

```bash
python3 -B cli.py ORDEN ...                    # si la carpeta actual es el proyecto de GameMaker
python3 -B cli.py --proyecto RUTA ORDEN ...    # RUTA: carpeta con el .yyp o el propio .yyp
python3 -B cli.py ayuda                        # coordenadas, flujo y formato de lotes
python3 -B cli.py ORDEN -h                     # argumentos de cada orden
```

Si ejecutas la CLI desde otra carpeta, escribe la ruta completa de `cli.py` (por ejemplo `python3 -B /ruta/a/Game-Maker-TileEdit/cli.py ...`). Sin `--proyecto`, se usa la carpeta actual.

## Reglas

- Pinta las salas siempre con la CLI. No edites a mano las capas de tiles de `rooms/*.yy`: la CLI valida los índices, comprime los datos como GameMaker y guarda una copia de cada versión en el historial.
- No ejecutes GameMaker ni el juego. Las pruebas las hace el usuario.
- Antes de editar, mira lo que hay con `sala`, `ver --png` y `leer`. Abre las imágenes que generes: los números de los márgenes son las coordenadas.
- Elige los tiles mirando su hoja con `tileset NOMBRE --png`. Si ya hay algo parecido pintado, usa `leer` para reutilizar los mismos tiles.
- Para cambios grandes, haz un lote con `aplicar` y pruébalo con `--simular --png RUTA`. Mira la vista y después repítelo sin `--simular`.
- Si la CLI dice que el editor tiene cambios sin guardar, para y pide al usuario que guarde. Usa `--forzar` sólo si él lo pide.
- Si algo sale mal, `deshacer SALA` devuelve la sala al estado anterior al último guardado. Puedes repetirlo.
- Al terminar, resume qué cambiaste y en qué zona. El editor del navegador ya lo resalta solo.

## Coordenadas

| Qué | Formato | Ejemplo |
|---|---|---|
| Celda de la sala | `x,y` (columna, fila; 0,0 arriba a la izquierda) | `34,20` |
| Varias celdas | `x,y;x,y` | `5,5;6,6` |
| Zona | `x0,y0,x1,y1` (esquinas incluidas), `todo` o `seleccion` | `28,10,42,20` |
| Tile de un Tile Set | `col,fila` de su hoja, `#índice` o `vacio` | `4,21` |
| Tile transformado | sufijo `:m` (espejo), `:f` (volteo), `:r` (giro 90°) | `4,21:m` |
| Mezcla aleatoria | `tile*peso\|tile*peso` | `"1,10*4\|2,10*1"` |

En una sala de 16 px, la celda `x,y` empieza en el píxel `(x·16, y·16)`. La celda 0 de cada Tile Set está vacía porque GameMaker la reserva para borrar.

`SALA` puede ser `actual` y `CAPA` puede ser `actual`: así se usa lo que el usuario tiene abierto en el editor. La zona `seleccion` y la posición `cursor` también vienen del editor abierto. Con `cli.py editor estado` ves qué tiene abierto el usuario.

## Órdenes

Consulta:

| Orden | Para qué |
|---|---|
| `proyecto` | Salas y Tile Sets |
| `tilesets [texto]` | Busca Tile Sets |
| `tileset TS [--png RUTA] [--zona c0,f0,c1,f1]` | Tamaño de la hoja y una imagen con `col,fila` |
| `sala SALA` | Capas de frente a fondo, con su Tile Set y lo que ocupa cada una |
| `ver SALA --png RUTA [--zona] [--capas a,b]` | Imagen de la sala con coordenadas |
| `leer SALA CAPA [--zona]` | Tabla de celdas como `col,fila` del Tile Set |
| `sellos` · `reglas` · `historial SALA` | Biblioteca e historial |

Edición. Todas aceptan `--simular`, `--png RUTA`, `--forzar`, `--enfocar` y `--semilla N`:

| Orden | Para qué |
|---|---|
| `pintar SALA CAPA POS TILE` | Una o varias celdas |
| `linea SALA CAPA DESDE HASTA TILE` | Línea recta |
| `rect SALA CAPA ZONA TILE [--borde]` | Rectángulo relleno o sólo el contorno |
| `rellenar SALA CAPA POS TILE [--limite ZONA]` | Relleno de la región contigua |
| `borrar SALA CAPA ZONA` | Vacía una zona |
| `reemplazar SALA CAPA DE A [--zona]` | Cambia un tile por otro o por una mezcla |
| `bloque SALA CAPA POS c0,f0,c1,f1` | Copia un rectángulo de la hoja del Tile Set (sellos de la hoja) |
| `copiar SALA ZONA POS [--capas] [--mover]` | Copia o mueve una zona en todas las capas |
| `sello SALA NOMBRE POS` | Coloca un sello guardado (puede crear capas) |
| `autotile SALA CAPA ZONA --regla R` | Aplica una regla de autotile |
| `capa-crear SALA NOMBRE TS [--encima-de X \| --debajo-de X]` | Capa nueva |
| `capa-renombrar` · `capa-quitar` · `capa-mover` · `capa-visible` | Gestión de capas |
| `aplicar SALA LOTE.json` | Varias operaciones en un solo guardado (`-` lee de la entrada) |
| `deshacer SALA` | Vuelve al guardado anterior |

Otras: `sello-guardar NOMBRE SALA ZONA [--capas]`, `sello-quitar NOMBRE`, `tileset-importar PNG --nombre ts_x --carpeta "Grupo/Sub" [--tile 16x16]` y `editor estado|enfocar|abrir|aviso`.

Añade `--json` a cualquier orden para recibir datos estructurados.

## Lotes

```json
{"operaciones": [
  {"op": "capa_crear", "nombre": "Camino", "tileset": "ts_suelo", "debajo_de": "Muros_Casa"},
  {"op": "rect", "capa": "Camino", "zona": "34,26,36,40", "tile": "13,1"},
  {"op": "bloque", "capa": "Techo_Casa", "en": "28,10", "origen": "1,26,13,30"},
  {"op": "reemplazar", "capa": "Suelo", "de": "1,10", "a": "1,10*4|2,10*1", "zona": "todo"},
  {"op": "sello", "nombre": "Casa pizarra", "en": "55,20"}
]}
```

Las operaciones son: `pintar`, `linea`, `rect`, `rellenar`, `borrar`, `reemplazar`, `bloque`, `copiar`, `sello`, `autotile`, `capa_crear`, `capa_renombrar`, `capa_quitar`, `capa_mover` y `capa_visible`. Sus campos se llaman igual que los argumentos de la orden (`capa`, `zona`, `en`, `tile`, `de`, `a`, `origen`, `nombre`, `desde`, `hasta`, `encima_de`, `debajo_de`, `visible`, `borde`, `mover`, `capas`, `regla`, `omitir_vacias`). Si una operación falla, no se guarda nada.

## Cómo se ven los cambios

Si el usuario tiene el editor abierto, la sala se recarga sola y la zona cambiada parpadea. Con `--enfocar`, la vista del editor también se mueve hasta ella. `editor aviso "texto"` muestra un mensaje en el editor. Todo esto funciona con archivos en `.editor_tiles/`, sin red, así que también va dentro del sandbox de Codex.
