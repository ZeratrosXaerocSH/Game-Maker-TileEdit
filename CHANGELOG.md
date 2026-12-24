# Changelog

Todos los cambios destacados de TileEdit se anotan en este archivo.
El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/)
y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).

## [Unreleased]

## [0.1.0] - 2026-12-23

Primera versión pública.

### Añadido

- Editor web local para pintar capas de tiles de salas de GameMaker Studio 2 / GameMaker (probado con GameMaker LTS 2026).
- Gestión de capas: ocultar, bloquear, renombrar, reordenar, crear, quitar y atenuar el resto.
- Herramientas: lápiz, borrar, relleno, rectángulo, línea, sello, selección, autotile, cuentagotas y mover vista, con pincel de 1×1 a 8×8.
- Transformaciones de tile (espejo, volteo y giro de 90°), mezcla de tiles con pesos, sellos de una o varias capas y reglas de autotile.
- Deshacer/rehacer en el navegador y guardado con historial (las últimas 40 copias de cada sala).
- Recarga en vivo de los cambios hechos en GameMaker o con la CLI, con aviso si hay cambios sin guardar.
- CLI (`cli.py`) para personas y agentes de IA: consulta, edición por lotes, simulación con vista PNG, sellos, salida `--json` y puente con el editor abierto.
- Importación de hojas PNG como Tile Set nuevo (`tileset-importar`, requiere Pillow).
- Detección automática del `.yyp` del proyecto; los datos propios del editor se guardan en `.editor_tiles/` dentro del proyecto.
- Proyecto de ejemplo `examples/demo` con arte original para probar el editor sin necesitar otro proyecto.
- Documentación en `README.md` (inglés y español), `AGENTS.md` para agentes de IA y guía de uso en la propia interfaz.
- Licencia Apache 2.0 y archivo `NOTICE`.

[Unreleased]: https://github.com/ZeratrosXaerocSH/Game-Maker-TileEdit/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/ZeratrosXaerocSH/Game-Maker-TileEdit/releases/tag/v0.1.0
