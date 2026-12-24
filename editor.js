import {
  INDEX_MASK, MIRROR, FLIP, ROTATE, contains, setCell, bounds, line, fill, rectangle, stamp, capture, moveArea,
  ruleContains, autotile, autotileRectangle, drawTile, brushOffsets, tileWeights, weightedTile,
  normalize, transformBrush, flagsOf,
} from "/tiles.js";

// ---------------------------------------------------------------------------
// Estado
// ---------------------------------------------------------------------------
const $ = (id) => document.getElementById(id);
const map = $("map");
const atlas = $("atlas");
const context = map.getContext("2d");
const paletteContext = atlas.getContext("2d");
const tools = [...$("tools").querySelectorAll("button")];
const keys = {
  b: "paint", e: "erase", f: "fill", r: "rectangle", s: "stamp",
  a: "auto", h: "pan", c: "capture", v: "select", i: "pick",
};
const toolNames = {
  paint: "lápiz", erase: "borrar", fill: "rellenar", rectangle: "rectángulo", stamp: "sello",
  select: "selección", auto: "autotile", pick: "cuentagotas", pan: "mano", capture: "tomar del mapa",
};
const sizedTools = new Set(["paint", "erase", "auto"]);
const mixTools = new Set(["paint", "fill", "rectangle"]);
const brushShapes = new Set(["square", "round", "cross"]);
const MAX_BRUSH = 8;
const MAX_RECENT = 14;
const percentage = new Intl.NumberFormat("es", { style: "percent", maximumFractionDigits: 1 });
const state = {
  project: null, room: null, layers: [], active: null, tilesets: new Map(),
  palette: null, brush: null, tool: "paint", view: { x: 0, y: 0, zoom: 1 },
  brushShape: "square", brushSize: 1, mix: false, mixtures: new Map(),
  library: { reglas: [], sellos: [], firma: null }, ruleId: null, mask: null, space: false,
  history: [], redo: [], version: 0, nextVersion: 0, savedVersion: 0, saves: 0,
  busy: false, gesture: null, paletteDrag: null, layerDrag: null, selection: null, hover: null, frame: 0,
  paletteZoom: 0, dim: false, locked: new Set(), recent: [], clipboard: null, lastPaint: null,
  tab: "tiles", search: "", stampId: null, sideWidth: 340, external: null, flash: null,
  live: { proyecto: null, biblioteca: null, orden: null, tick: 0, timer: 0 },
  sessionTimer: 0, sessionKey: "",
};
const layerCache = new WeakMap();

const activeLayer = () => state.layers.find((layer) => layer.id === state.active);
const selectedArea = (layer) => layer ? state.selection : null;
const inArea = (area, x, y) => x >= area.x && y >= area.y && x < area.x + area.width && y < area.y + area.height;
const currentSet = () => state.tilesets.get(state.palette);
const rulesFor = (tileset) => state.library.reglas.filter((rule) => rule.tileset === tileset);
const activeRule = () => state.library.reglas.find((rule) => rule.id === state.ruleId && rule.tileset === state.palette);
const isDirty = () => state.version !== state.savedVersion;
const mosaicValue = () => state.brush?.cells?.find((cell) => (cell & INDEX_MASK) !== 0) ?? 0;
const mixture = () => state.mixtures.get(state.palette) ?? [];
const usesMix = (tool = state.tool) => state.mix && mixTools.has(tool);
const brushValue = (tool) => usesMix(tool) ? weightedTile(mixture()) : mosaicValue();
const validWeight = (weight) => typeof weight === "number" && Number.isFinite(weight) && weight > 0;
const lockKey = (layer) => `${state.room?.name}::${layer.name}`;
const isLocked = (layer) => Boolean(layer) && state.locked.has(lockKey(layer));
const touch = (layer) => { layer.rev = (layer.rev ?? 0) + 1; };

function option(label, value, title = "") {
  const element = document.createElement("option");
  element.textContent = label;
  element.value = value;
  if (title) element.title = title;
  return element;
}

function svgIcon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  svg.setAttribute("aria-hidden", "true");
  return svg;
}

async function request(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "No se pudo completar la operación.");
  return data;
}

const post = (url, body) => request(url, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

function tileName(set, value) {
  const index = value & INDEX_MASK;
  if (!index || !set) return "vacío";
  const flags = [[MIRROR, "m"], [FLIP, "f"], [ROTATE, "r"]].filter(([bit]) => value & bit).map(([, l]) => l).join("");
  return `${index % set.columns},${Math.floor(index / set.columns)}${flags ? `:${flags}` : ""}`;
}

// ---------------------------------------------------------------------------
// Avisos
// ---------------------------------------------------------------------------
function toast(text, kind = "") {
  const box = $("toasts");
  const element = document.createElement("div");
  element.className = `toast ${kind}`;
  element.textContent = text;
  if (kind === "error") element.addEventListener("click", () => element.remove());
  box.append(element);
  while (box.children.length > 4) box.firstChild.remove();
  setTimeout(() => element.remove(), kind === "error" ? 9000 : 4500);
}

function showHint(text) {
  const element = $("map-hint");
  element.textContent = text;
  element.hidden = !text;
}

function showBanner(text) {
  $("banner-text").textContent = text;
  $("banner").hidden = false;
}

function hideBanner() {
  $("banner").hidden = true;
}

function setLive(ok) {
  const element = $("live");
  element.dataset.state = ok ? "on" : "off";
  element.lastElementChild.textContent = ok ? "En vivo" : "Sin conexión";
  element.title = ok
    ? "El editor detecta al momento salas, Tile Sets y sellos nuevos o cambiados, y las órdenes de la CLI."
    : "No se puede hablar con el servidor del editor. ¿Sigue abierto en la terminal?";
}

function saveStatus() {
  const text = $("save-state");
  text.dataset.dirty = String(isDirty());
  text.textContent = state.busy ? "Procesando…" : state.room
    ? (isDirty() ? "Cambios sin guardar" : "Guardado") : "Sin sala abierta";
  $("save").disabled = !state.room || !isDirty() || state.busy;
  $("undo").disabled = state.busy || !state.history.length;
  $("redo").disabled = state.busy || !state.redo.length;
  $("history-button").disabled = !state.room;
}

const editable = () => state.room && !state.room.readOnly && !state.busy;

// ---------------------------------------------------------------------------
// Preferencias (navegador)
// ---------------------------------------------------------------------------
const prefsKey = () => `editorTiles.prefs.${state.project.id}`;

function savePrefs() {
  try {
    localStorage.setItem(prefsKey(), JSON.stringify({
      shape: state.brushShape, size: state.brushSize, mix: state.mix, mixtures: [...state.mixtures],
      grid: $("grid").checked, paletteZoom: state.paletteZoom, dim: state.dim, locked: [...state.locked],
      recent: state.recent, sideWidth: state.sideWidth, room: state.room?.name, palette: state.palette,
      layer: activeLayer()?.name,
    }));
  } catch {
    // Las preferencias siguen disponibles durante esta sesión.
  }
}

function loadPrefs() {
  let config = {};
  try {
    config = JSON.parse(localStorage.getItem(prefsKey()) ?? "{}");
  } catch {
    return config;
  }
  if (brushShapes.has(config.shape)) state.brushShape = config.shape;
  if (Number.isInteger(config.size) && config.size >= 1 && config.size <= MAX_BRUSH) state.brushSize = config.size;
  state.mix = config.mix === true;
  state.dim = config.dim === true;
  $("grid").checked = config.grid !== false;
  if ([0, 1, 2, 3].includes(config.paletteZoom)) state.paletteZoom = config.paletteZoom;
  if (Array.isArray(config.locked)) state.locked = new Set(config.locked.filter((key) => typeof key === "string"));
  if (Array.isArray(config.recent)) state.recent = config.recent.filter((entry) => state.tilesets.has(entry?.tileset));
  if (Number.isFinite(config.sideWidth)) setSideWidth(config.sideWidth);
  for (const [id, entries] of config.mixtures ?? []) {
    const set = state.tilesets.get(id);
    if (!set || !Array.isArray(entries)) continue;
    const seen = new Set();
    state.mixtures.set(id, entries.filter((entry) => {
      const tile = entry?.tile;
      if (!Number.isInteger(tile) || tile <= 0 || tile >= set.count || seen.has(tile) || !validWeight(entry.weight)) return false;
      seen.add(tile);
      return true;
    }));
  }
  return config;
}

// ---------------------------------------------------------------------------
// Capas e historial
// ---------------------------------------------------------------------------
function gridFor(layer) {
  const set = state.tilesets.get(layer?.tileset ?? state.palette);
  if (!layer || !set) return null;
  const { tileWidth, tileHeight } = set;
  return {
    columns: layer.columns || Math.ceil(state.room.width / tileWidth),
    rows: layer.rows || Math.ceil(state.room.height / tileHeight),
    x: layer.x, y: layer.y, tileWidth, tileHeight,
  };
}

function bindTileset(layer) {
  if (!layer.tileset) layer.tileset = state.palette;
  if (!layer.columns || !layer.rows) {
    const grid = gridFor(layer);
    layer.columns = grid.columns;
    layer.rows = grid.rows;
    layer.cells = new Uint32Array(grid.columns * grid.rows);
  }
}

function snapshot() {
  return {
    layers: state.layers.map((layer) => ({ ...layer, cells: layer.cells.slice() })),
    active: state.active, version: state.version,
  };
}

function remember(before) {
  state.history.push(before);
  if (state.history.length > 80) state.history.shift();
  state.redo.length = 0;
  state.version = ++state.nextVersion;
  refreshWorkspace();
}

function updateMap(change) {
  if (!editable() || state.gesture) return false;
  const before = snapshot();
  if (!change()) return false;
  for (const layer of state.layers) touch(layer);
  remember(before);
  return true;
}

function restore(from, to) {
  if (state.busy || state.gesture || !from.length) return;
  const previous = from.pop();
  to.push(snapshot());
  state.layers = previous.layers;
  state.active = previous.active;
  state.selection = null;
  state.version = previous.version;
  const layer = activeLayer();
  if (layer?.tileset) selectPalette(layer.tileset);
  refreshWorkspace();
}

function hydrate(room, activeName = null) {
  const previous = new Map(state.layers.map((layer) => [layer.name, layer.id]));
  state.room = room;
  state.selection = null;
  state.lastPaint = null;
  state.layers = room.layers.map((layer) => ({
    ...layer, id: previous.get(layer.name) ?? crypto.randomUUID(),
    cells: Uint32Array.from(layer.cells, normalize), rev: 0,
  }));
  const named = state.layers.find((layer) => layer.name === activeName);
  state.active = named?.id ?? (activeLayer() ? state.active : state.layers[0]?.id ?? null);
  state.history.length = 0;
  state.redo.length = 0;
  state.version = state.savedVersion = state.nextVersion = 0;
  const layer = activeLayer();
  if (layer?.tileset) selectPalette(layer.tileset);
  refreshWorkspace();
}

async function loadRoom(name, { keepView = false, quiet = false, layer = null } = {}) {
  state.busy = true;
  $("room").disabled = true;
  saveStatus();
  const sameRoom = state.room?.name === name;
  const activeName = sameRoom ? activeLayer()?.name : layer;
  try {
    const room = await request(`/api/sala?nombre=${encodeURIComponent(name)}`);
    state.hover = null;
    hydrate(room, activeName);
    state.external = null;
    hideBanner();
    if (!keepView || !sameRoom) fitRoom();
    if (room.warnings.length && !quiet) toast(`Se conservan las capas que el editor no abre: ${room.warnings.join(" · ")}.`);
    savePrefs();
  } catch (error) {
    toast(error.message, "error");
  } finally {
    state.busy = false;
    $("room").disabled = false;
    $("room").value = state.room?.name ?? name;
    refreshWorkspace();
  }
}

async function saveRoom() {
  if (!editable() || !isDirty() || state.gesture) return;
  state.busy = true;
  state.saves++;
  $("room").disabled = true;
  refreshWorkspace();
  try {
    const room = await post("/api/sala", {
      room: state.room.name, revision: state.room.revision,
      layers: state.layers.map((layer) => ({
        source: layer.source, name: layer.name, tileset: layer.tileset, columns: layer.columns,
        rows: layer.rows, cells: Array.from(layer.cells), visible: layer.visible, x: layer.x, y: layer.y,
      })),
    });
    hydrate(room, activeLayer()?.name);
    state.external = null;
    hideBanner();
    toast("Sala guardada. En GameMaker, recárgala para ver los cambios.");
  } catch (error) {
    toast(error.message, "error");
  } finally {
    state.busy = false;
    $("room").disabled = false;
    refreshWorkspace();
  }
}

async function askName(title, value) {
  const dialog = $("name-dialog");
  $("name-title").textContent = title;
  $("name-input").value = value;
  dialog.returnValue = "cancel";
  dialog.showModal();
  $("name-input").select();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => {
      resolve(dialog.returnValue === "accept" ? $("name-input").value.trim() : null);
    }, { once: true });
  });
}

function validName(name, except = null) {
  if (!name) return false;
  if (!state.layers.some((layer) => layer.id !== except && layer.name.toLocaleLowerCase() === name.toLocaleLowerCase())) return true;
  toast("Ya hay una capa con ese nombre.", "error");
  return false;
}

function uniqueLayerName(base) {
  let name = base;
  for (let i = 2; state.layers.some((layer) => layer.name.toLocaleLowerCase() === name.toLocaleLowerCase()); i++) {
    name = `${base} ${i}`;
  }
  return name;
}

function newLayer(name, tileset) {
  const layer = {
    id: crypto.randomUUID(), source: null, name, tileset, x: 0, y: 0, visible: true,
    columns: 0, rows: 0, cells: new Uint32Array(0), rev: 0,
  };
  bindTileset(layer);
  return layer;
}

async function addLayer() {
  const set = currentSet();
  if (!editable() || !set) return;
  const name = await askName("Añadir capa", uniqueLayerName(set.label.replace(/^./, (c) => c.toUpperCase())));
  if (!validName(name)) return;
  updateMap(() => {
    const layer = newLayer(name, set.id);
    state.layers.unshift(layer);
    state.active = layer.id;
    return true;
  });
}

function selectLayer(layer) {
  state.active = layer.id;
  if (layer.tileset) selectPalette(layer.tileset);
  refreshWorkspace();
  savePrefs();
}

function activateLayerFor(tileset, preferredName = null) {
  if (activeLayer()?.tileset === tileset) return;
  const candidates = state.layers.filter((layer) => layer.tileset === tileset);
  const layer = candidates.find((entry) => entry.name === preferredName) ?? candidates[0];
  if (layer) state.active = layer.id;
}

function placeLayer(id, target) {
  const index = state.layers.findIndex((layer) => layer.id === id);
  if (index < 0 || index === target || target < 0 || target >= state.layers.length) return;
  updateMap(() => {
    const [layer] = state.layers.splice(index, 1);
    state.layers.splice(target, 0, layer);
    if (layer.id !== state.active && layer.tileset) selectPalette(layer.tileset);
    state.active = layer.id;
    return true;
  });
}

function moveLayer(offset) {
  const index = state.layers.findIndex((layer) => layer.id === state.active);
  placeLayer(state.active, index + offset);
}

async function renameLayer(layer = activeLayer()) {
  if (!layer || !editable()) return;
  const name = await askName("Renombrar capa", layer.name);
  if (!name || name === layer.name || !validName(name, layer.id)) return;
  const locked = isLocked(layer);
  updateMap(() => {
    if (locked) state.locked.delete(lockKey(layer));
    layer.name = name;
    if (locked) state.locked.add(lockKey(layer));
    return true;
  });
  savePrefs();
}

function toggleLock(layer) {
  const key = lockKey(layer);
  if (state.locked.has(key)) state.locked.delete(key);
  else state.locked.add(key);
  savePrefs();
  refreshWorkspace();
}

function clearLayerDrag() {
  const drag = state.layerDrag;
  if (!drag) return;
  drag.row.classList.remove("dragging");
  if (drag.target) delete drag.target.dataset.dropEdge;
  state.layerDrag = null;
}

function layerDropIndex(event) {
  const drag = state.layerDrag;
  if (!drag || !editable()) return null;
  event.preventDefault();
  event.dataTransfer.dropEffect = "move";
  const rows = [...$("layer-list").querySelectorAll(".layer-row")];
  const row = event.target.closest(".layer-row") ??
    rows.find((item) => item.getBoundingClientRect().bottom > event.clientY) ?? rows.at(-1);
  if (!row) return null;
  const box = row.getBoundingClientRect();
  const below = event.clientY >= box.top + box.height / 2;
  const index = rows.indexOf(row) + Number(below);
  const origin = rows.indexOf(drag.row);
  const target = index - Number(origin < index);
  if (drag.target && drag.target !== row) delete drag.target.dataset.dropEdge;
  if (target !== origin) row.dataset.dropEdge = below ? "below" : "above";
  else delete row.dataset.dropEdge;
  drag.target = row;
  return target;
}

function countTiles(layer) {
  let total = 0;
  for (const value of layer.cells) if (value & INDEX_MASK) total++;
  return total;
}

function renderLayers() {
  clearLayerDrag();
  const layerList = $("layer-list");
  const index = state.layers.findIndex((layer) => layer.id === state.active);
  const canReorder = Boolean(editable()) && state.layers.length > 1;
  $("layer-order").hidden = state.layers.length < 2;
  layerList.replaceChildren();
  if (!state.layers.length && state.room) {
    const info = document.createElement("p");
    info.className = "small";
    info.textContent = "Añade una capa con + para empezar a pintar.";
    layerList.append(info);
  }
  for (const layer of state.layers) {
    const row = document.createElement("div");
    row.className = `layer-row${layer.id === state.active ? " selected" : ""}${layer.visible ? "" : " hidden-layer"}`;
    row.dataset.layerId = layer.id;
    const grip = document.createElement("span");
    grip.className = "layer-grip";
    grip.draggable = canReorder;
    grip.title = "Arrastra para cambiar qué capa queda delante";
    grip.setAttribute("aria-hidden", "true");

    const visibility = document.createElement("button");
    visibility.type = "button";
    visibility.className = `layer-toggle${layer.visible ? "" : " off"}`;
    visibility.append(svgIcon(layer.visible ? "eye" : "eye-off"));
    visibility.title = layer.visible ? "Ocultar capa" : "Mostrar capa";
    visibility.setAttribute("aria-label", `${visibility.title} ${layer.name}`);
    visibility.disabled = !editable();
    visibility.addEventListener("click", () => updateMap(() => {
      layer.visible = !layer.visible;
      return true;
    }));

    const select = document.createElement("button");
    select.type = "button";
    select.className = "layer-name";
    select.disabled = state.busy;
    select.title = "Doble clic para renombrar";
    select.setAttribute("aria-pressed", String(layer.id === state.active));
    const name = document.createElement("span");
    name.textContent = layer.name;
    const meta = document.createElement("span");
    const set = state.tilesets.get(layer.tileset);
    meta.textContent = set ? `${set.label} · ${countTiles(layer)} tiles` : "Sin Tile Set";
    select.append(name, meta);
    select.addEventListener("click", () => selectLayer(layer));
    select.addEventListener("dblclick", () => renameLayer(layer));

    const lock = document.createElement("button");
    lock.type = "button";
    const locked = isLocked(layer);
    lock.className = `layer-toggle${locked ? " locked" : " off"}`;
    lock.append(svgIcon(locked ? "lock" : "unlock"));
    lock.title = locked ? "Desbloquear la capa" : "Bloquear la capa para no pintarla sin querer";
    lock.setAttribute("aria-label", `${lock.title} ${layer.name}`);
    lock.setAttribute("aria-pressed", String(locked));
    lock.addEventListener("click", () => toggleLock(layer));
    row.append(grip, visibility, select, lock);
    layerList.append(row);
  }
  $("add-layer").disabled = !editable() || !currentSet();
  $("raise-layer").disabled = !editable() || index <= 0;
  $("lower-layer").disabled = !editable() || index < 0 || index === state.layers.length - 1;
  $("rename-layer").disabled = !editable() || index < 0;
  $("remove-layer").disabled = !editable() || index < 0;
  $("dim").checked = state.dim;
}

function refreshWorkspace() {
  renderLayers();
  renderControls();
  saveStatus();
  scheduleDraw();
  scheduleSession();
}

// ---------------------------------------------------------------------------
// Controles y pincel
// ---------------------------------------------------------------------------
function describeBrush() {
  const brush = state.brush;
  if (usesMix()) return `mezcla de ${mixture().length} tiles`;
  if (!brush) return "sin pincel";
  if (brush.multi) {
    const parts = brush.multi.layers.length;
    return `sello «${brush.multi.name}» (${brush.width}×${brush.height}${parts > 1 ? `, ${parts} capas` : ""})`;
  }
  if (brush.width > 1 || brush.height > 1) return `sello ${brush.width}×${brush.height}`;
  return mosaicValue() ? `tile ${tileName(currentSet(), mosaicValue())}` : "celda vacía";
}

function renderControls() {
  const set = currentSet();
  const layer = activeLayer();
  const assign = $("use-tileset");
  assign.hidden = !set || !state.room || layer?.tileset === set.id;
  assign.disabled = !editable();
  assign.textContent = layer && !layer.tileset ? `Asignar «${set?.label}» a ${layer.name}` : `Crear una capa con «${set?.label ?? "este Tile Set"}»`;
  $("capture").disabled = !layer?.tileset || !editable();
  $("capture").setAttribute("aria-pressed", String(state.tool === "capture"));
  $("save-brush").disabled = !state.brush || Boolean(state.brush.multi) || usesMix() || !mosaicValue();
  $("stamp-from-brush").disabled = $("save-brush").disabled;
  $("stamp-from-selection").disabled = !selectedArea(layer);
  $("brush-shape").value = state.brushShape;
  $("brush-size").value = state.brushSize;
  $("brush-shape").disabled = $("brush-size").disabled = !sizedTools.has(state.tool);
  $("mix-toggle").disabled = !set;
  $("mix-toggle").setAttribute("aria-pressed", String(usesMix()));
  for (const button of tools) button.setAttribute("aria-pressed", String(button.dataset.tool === state.tool));
  const single = state.brush && !state.brush.multi && state.brush.width === 1 && state.brush.height === 1 ? mosaicValue() : 0;
  for (const button of $("transforms").querySelectorAll("button")) {
    button.disabled = !state.brush || usesMix() || (!state.brush.multi && !mosaicValue());
    const bit = { mirror: MIRROR, flip: FLIP, rotate: ROTATE }[button.dataset.transform];
    button.setAttribute("aria-pressed", String(Boolean(single & bit)));
  }
  map.dataset.tool = state.space ? "pan" : state.tool;
  $("room-size").textContent = state.room ? `${state.room.width} × ${state.room.height} px` : "";
  $("zoom").textContent = `${Math.round(state.view.zoom * 100)} %`;
  for (const button of $("palette-zoom").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(Number(button.dataset.zoom) === state.paletteZoom));
  }
  $("selection").textContent = describeBrush().replace(/^./, (c) => c.toUpperCase());

  let hint = "";
  if (state.room?.readOnly) hint = "Esta sala hereda sus capas de otra: no se puede editar aquí.";
  else if (state.room && !set) hint = "El proyecto todavía no tiene un Tile Set con imagen.";
  else if (state.room && !layer) hint = "Añade una capa desde el panel Capas.";
  else if (layer && !layer.visible) hint = "La capa activa está oculta: muéstrala para pintar.";
  else if (layer && isLocked(layer) && !["pan", "pick", "select"].includes(state.tool)) hint = `La capa «${layer.name}» está bloqueada.`;
  else if (state.tool === "select") {
    if (!layer?.cells.length) hint = "Pinta en la capa activa antes de seleccionar.";
    else hint = selectedArea(layer)
      ? "Arrastra dentro para moverla · Ctrl+C copia · Ctrl+X corta · Supr vacía · Esc quita la selección."
      : "Arrastra para seleccionar una zona (Ctrl+A, toda la capa).";
  } else if (state.tool === "pick") hint = "Pulsa un tile del mapa para cogerlo, o arrastra para copiar un trozo.";
  else if (state.brush?.multi?.layers.length > 1 && state.tool === "stamp") hint = "Sello de varias capas: cada parte va a su capa y se crean las que falten.";
  else if (state.brush?.multi && state.tool !== "stamp") hint = "Tienes un sello guardado como pincel: usa la herramienta Sello (S).";
  else if (layer?.tileset && layer.tileset !== state.palette && !["pan", "erase"].includes(state.tool)) {
    hint = "La paleta muestra otro Tile Set: elige el de la capa o crea una capa con este.";
  } else if (state.tool === "auto" && !activeRule()) hint = "Crea o elige una regla en la pestaña Autotile.";
  else if (usesMix() && !mixture().length) hint = "Elige al menos un tile de la paleta para la mezcla.";
  else if (state.tool === "capture") hint = "Arrastra sobre el mapa para copiar un trozo como sello.";
  showHint(hint);
}

function sourceBox(set, index) {
  return {
    x: set.offsetX + index % set.columns * (set.tileWidth + set.gapX),
    y: set.offsetY + Math.floor(index / set.columns) * (set.tileHeight + set.gapY),
  };
}

function chooseAtlas(area) {
  const set = currentSet();
  if (!set) return;
  const cells = new Uint32Array(area.width * area.height);
  for (let y = 0; y < area.height; y++) {
    for (let x = 0; x < area.width; x++) {
      const index = (y + area.y) * set.columns + area.x + x;
      if (index < set.count) cells[y * area.width + x] = index;
    }
  }
  state.brush = { ...area, cells, atlas: true, tileset: set.id };
  state.stampId = null;
  renderPalette();
  renderControls();
  renderStamps();
  scheduleDraw();
}

function selectPalette(id) {
  if (!state.tilesets.has(id)) return;
  const swapped = state.palette !== id;
  state.palette = id;
  if (swapped || !state.brush) {
    const set = currentSet();
    state.mask = null;
    state.ruleId = rulesFor(id)[0]?.id ?? null;
    const index = set.count > 1 ? 1 : 0;
    chooseAtlas({ x: index % set.columns, y: Math.floor(index / set.columns), width: 1, height: 1 });
  }
  renderTilesetOptions();
  renderRules();
  renderMix();
  renderControls();
}

function applyTransform(operation) {
  const brush = state.brush;
  if (!brush || usesMix() || state.gesture) return;
  if (brush.multi) {
    const changed = brush.multi.layers.map((entry) => transformBrush(
      { width: brush.width, height: brush.height, cells: entry.cells }, operation));
    const multi = {
      ...brush.multi, width: changed[0].width, height: changed[0].height,
      layers: brush.multi.layers.map((entry, i) => ({ ...entry, cells: changed[i].cells })),
    };
    state.brush = { ...brush, width: multi.width, height: multi.height, multi };
  } else {
    if (!mosaicValue()) return;
    state.brush = transformBrush(brush, operation);
    if (state.brush.width > 1 || state.brush.height > 1) {
      if (!["stamp"].includes(state.tool)) setTool("stamp");
    }
  }
  renderPalette();
  renderControls();
  scheduleDraw();
  scheduleSession();
}

// ---------------------------------------------------------------------------
// Paleta
// ---------------------------------------------------------------------------
function renderTilesetOptions() {
  const select = $("tileset");
  const query = state.search.trim().toLocaleLowerCase();
  const groups = new Map();
  for (const set of state.tilesets.values()) {
    const text = `${set.label} ${set.id} ${set.group}`.toLocaleLowerCase();
    if (query && !text.includes(query) && set.id !== state.palette) continue;
    if (!groups.has(set.group)) groups.set(set.group, []);
    groups.get(set.group).push(set);
  }
  const children = [];
  for (const [group, sets] of [...groups].sort(([a], [b]) => a.localeCompare(b, "es"))) {
    const element = document.createElement("optgroup");
    element.label = group.replaceAll("/", " › ");
    element.append(...sets.sort((a, b) => a.label.localeCompare(b.label, "es"))
      .map((set) => option(set.label, set.id, `${set.id} · ${set.columns}×${set.rows} tiles`)));
    children.push(element);
  }
  select.replaceChildren(...children);
  select.disabled = !state.tilesets.size;
  if (state.palette) select.value = state.palette;
}

function applyPaletteSize() {
  const set = currentSet();
  if (!set) return;
  const scroll = atlas.closest(".palette-scroll");
  const available = Math.max(120, scroll.clientWidth - 34);
  const natural = set.columns * set.tileWidth;
  const width = state.paletteZoom ? natural * state.paletteZoom : Math.min(available, natural * 4);
  atlas.style.width = `${Math.round(width)}px`;
}

function renderPalette() {
  const set = currentSet();
  const brush = state.brush;
  if (!set) return;
  const { columns, rows, tileWidth: w, tileHeight: h } = set;
  if (atlas.width !== columns * w || atlas.height !== rows * h) {
    atlas.width = columns * w;
    atlas.height = rows * h;
  }
  applyPaletteSize();
  paletteContext.imageSmoothingEnabled = false;
  for (let index = 0; index < columns * rows; index++) {
    const col = index % columns;
    const row = Math.floor(index / columns);
    paletteContext.fillStyle = (col + row) % 2 ? "#273530" : "#202d29";
    paletteContext.fillRect(col * w, row * h, w, h);
    if (index > 0 && index < set.count && set.image) {
      const box = sourceBox(set, index);
      paletteContext.drawImage(set.image, box.x, box.y, w, h, col * w, row * h, w, h);
    }
  }
  paletteContext.lineWidth = 1;
  if (usesMix()) {
    paletteContext.strokeStyle = "#d1ffae";
    for (const { tile } of mixture()) {
      paletteContext.strokeRect(tile % columns * w + .5, Math.floor(tile / columns) * h + .5, w - 1, h - 1);
    }
  } else if (brush?.atlas && brush.tileset === set.id) {
    paletteContext.strokeStyle = "#d1ffae";
    paletteContext.strokeRect(brush.x * w + .5, brush.y * h + .5, brush.width * w - 1, brush.height * h - 1);
  }
  const rule = state.tab === "rules" ? activeRule() : null;
  if (rule) {
    paletteContext.strokeStyle = "#8ec5ff";
    for (const tile of [rule.base, ...rule.variants].filter(Boolean)) {
      paletteContext.strokeRect(tile % columns * w + 1.5, Math.floor(tile / columns) * h + 1.5, w - 3, h - 3);
    }
  }
}

function atlasPoint(event) {
  const set = currentSet();
  const rect = atlas.getBoundingClientRect();
  if (!set || !rect.width || !rect.height) return null;
  return {
    x: Math.max(0, Math.min(set.columns - 1, Math.floor((event.clientX - rect.left) * set.columns / rect.width))),
    y: Math.max(0, Math.min(set.rows - 1, Math.floor((event.clientY - rect.top) * set.rows / rect.height))),
  };
}

function showAtlasHover(point) {
  const box = $("atlas-hover");
  const set = currentSet();
  if (!point || !set) {
    box.hidden = true;
    $("palette-info").textContent = "";
    return;
  }
  const cell = atlas.getBoundingClientRect().width / set.columns;
  const cellY = atlas.getBoundingClientRect().height / set.rows;
  Object.assign(box.style, {
    left: `${atlas.offsetLeft + point.x * cell}px`, top: `${atlas.offsetTop + point.y * cellY}px`,
    width: `${cell}px`, height: `${cellY}px`,
  });
  box.hidden = false;
  const index = point.y * set.columns + point.x;
  $("palette-info").textContent = `${point.x},${point.y} · #${index}`;
}

function setPaletteZoom(zoom) {
  state.paletteZoom = zoom;
  savePrefs();
  renderPalette();
  renderControls();
}

function pushRecent() {
  const brush = state.brush;
  if (!brush?.atlas || usesMix()) return;
  const entry = { tileset: brush.tileset, x: brush.x, y: brush.y, width: brush.width, height: brush.height };
  const same = (other) => other.tileset === entry.tileset && other.x === entry.x && other.y === entry.y &&
    other.width === entry.width && other.height === entry.height;
  if (same(state.recent[0] ?? {})) return;
  state.recent = [entry, ...state.recent.filter((other) => !same(other))].slice(0, MAX_RECENT);
  savePrefs();
  renderRecent();
}

function brushThumbnail(width, height, entries) {
  const canvas = document.createElement("canvas");
  const first = state.tilesets.get(entries[0]?.tileset);
  const tw = first?.tileWidth ?? 16, th = first?.tileHeight ?? 16;
  canvas.width = width * tw;
  canvas.height = height * th;
  const ctx = canvas.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  for (const entry of [...entries].reverse()) {
    const set = state.tilesets.get(entry.tileset);
    if (!set) continue;
    entry.cells.forEach((value, i) => drawTile(ctx, set, value, i % width * tw, Math.floor(i / width) * th));
  }
  const scale = 34 / Math.max(canvas.width, canvas.height);
  canvas.style.width = `${Math.round(canvas.width * scale)}px`;
  canvas.style.height = `${Math.round(canvas.height * scale)}px`;
  canvas.setAttribute("aria-hidden", "true");
  return canvas;
}

function renderRecent() {
  const list = $("recent");
  list.replaceChildren();
  for (const entry of state.recent) {
    const set = state.tilesets.get(entry.tileset);
    if (!set) continue;
    const w = Math.min(entry.width, 4), h = Math.min(entry.height, 4);
    const cells = [];
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) cells.push((entry.y + y) * set.columns + entry.x + x);
    const button = document.createElement("button");
    button.type = "button";
    button.title = `${set.label} · ${entry.x},${entry.y}${entry.width > 1 || entry.height > 1 ? ` · ${entry.width}×${entry.height}` : ""}`;
    button.append(brushThumbnail(w, h, [{ tileset: set.id, cells }]));
    button.addEventListener("click", () => {
      selectPalette(entry.tileset);
      activateLayerFor(entry.tileset);
      chooseAtlas({ x: entry.x, y: entry.y, width: entry.width, height: entry.height });
      setTool(entry.width > 1 || entry.height > 1 ? "stamp" : (["paint", "fill", "rectangle"].includes(state.tool) ? state.tool : "paint"));
      refreshWorkspace();
    });
    list.append(button);
  }
  $("recent-section").hidden = !list.children.length;
}

function setTool(tool) {
  if (state.gesture) return;
  if (tool === "capture" && (!editable() || !activeLayer()?.tileset)) return;
  state.tool = tool;
  if (tool === "auto" && !activeRule()) setTab("rules");
  renderControls();
  renderPalette();
  renderMix();
  scheduleDraw();
  scheduleSession();
}

function refreshBrush() {
  savePrefs();
  renderControls();
  renderPalette();
  renderMix();
  scheduleDraw();
}

function toggleMix() {
  if (!currentSet() || state.gesture) return;
  state.mix = !usesMix();
  if (state.mix) {
    state.mask = null;
    if (!mixTools.has(state.tool)) setTool("paint");
    if (!mixture().length && mosaicValue()) {
      state.mixtures.set(state.palette, [{ tile: mosaicValue() & INDEX_MASK, weight: 1 }]);
    }
    renderRules();
  }
  refreshBrush();
}

function toggleMixTile(tile) {
  const entries = mixture();
  const index = entries.findIndex((entry) => entry.tile === tile);
  if (index < 0) entries.push({ tile, weight: 1 });
  else entries.splice(index, 1);
  state.mixtures.set(state.palette, entries);
  refreshBrush();
}

function renderMixShares() {
  const shares = tileWeights(mixture());
  const outputs = $("mix-list").querySelectorAll("output");
  shares.forEach(({ share }, index) => { outputs[index].textContent = percentage.format(share); });
}

function renderMix() {
  const active = usesMix() && Boolean(currentSet());
  $("mixture").hidden = !active;
  if (!active) return;
  const set = currentSet();
  const list = $("mix-list");
  const rows = mixture();
  $("mix-clear").disabled = !rows.length;
  list.replaceChildren();
  for (const entry of rows) {
    const row = document.createElement("div");
    row.className = "mix-row";
    const tile = document.createElement("span");
    tile.className = "mix-tile metric";
    const thumbnail = document.createElement("canvas");
    thumbnail.width = set.tileWidth;
    thumbnail.height = set.tileHeight;
    thumbnail.setAttribute("aria-hidden", "true");
    drawTile(thumbnail.getContext("2d"), set, entry.tile, 0, 0);
    tile.append(thumbnail, tileName(set, entry.tile));
    const label = document.createElement("label");
    const weight = document.createElement("input");
    weight.id = `tile-weight-${entry.tile}`;
    weight.type = "number";
    weight.step = "any";
    weight.value = entry.weight;
    weight.setAttribute("aria-label", `Peso del tile ${entry.tile}`);
    label.htmlFor = weight.id;
    label.textContent = "Peso";
    weight.addEventListener("change", () => {
      if (validWeight(weight.valueAsNumber)) {
        entry.weight = weight.valueAsNumber;
        savePrefs();
        renderMixShares();
      }
      weight.value = entry.weight;
    });
    const share = document.createElement("output");
    share.htmlFor = weight.id;
    share.className = "metric";
    row.append(tile, label, weight, share);
    list.append(row);
  }
  renderMixShares();
}

// ---------------------------------------------------------------------------
// Pestañas y panel lateral
// ---------------------------------------------------------------------------
function setTab(tab) {
  state.tab = tab;
  for (const name of ["tiles", "stamps", "rules"]) {
    $(`tab-${name}`).setAttribute("aria-selected", String(name === tab));
    $(`panel-${name}`).hidden = name !== tab;
  }
  const slot = tab === "rules" ? $("rules-atlas-slot") : $("palette-scroll");
  if ($("atlas-wrap").parentElement !== slot) slot.append($("atlas-wrap"));
  state.mask = null;
  renderRules();
  renderStamps();
  renderPalette();
}

function setSideWidth(width) {
  state.sideWidth = Math.round(Math.max(260, Math.min(760, width)));
  $("workspace").style.setProperty("--side-width", `${state.sideWidth}px`);
}

// ---------------------------------------------------------------------------
// Biblioteca: sellos y reglas compartidos con la CLI
// ---------------------------------------------------------------------------
function setLibrary(doc) {
  state.library = { reglas: doc.reglas ?? [], sellos: doc.sellos ?? [], firma: doc.firma };
  state.live.biblioteca = doc.firma;
  if (state.ruleId && !activeRule()) state.ruleId = rulesFor(state.palette)[0]?.id ?? null;
  $("stamp-count").textContent = state.library.sellos.length ? `(${state.library.sellos.length})` : "";
  renderStamps();
  renderRules();
  renderControls();
}

async function loadLibrary() {
  setLibrary(await request("/api/biblioteca"));
}

async function libraryAction(body) {
  try {
    setLibrary(await post("/api/biblioteca", body));
    return true;
  } catch (error) {
    toast(error.message, "error");
    await loadLibrary().catch(() => {});
    return false;
  }
}

async function migrateLocalRules() {
  const key = `editorTiles.rules.${state.project.id}`;
  let stored;
  try {
    stored = JSON.parse(localStorage.getItem(key) ?? "null");
  } catch {
    return;
  }
  if (!Array.isArray(stored) || !stored.length) return;
  if (await libraryAction({ accion: "importar_reglas", reglas: stored })) {
    localStorage.removeItem(key);
    toast("Las reglas de autotile del navegador ahora se guardan con el proyecto.");
  }
}

function renderStamps() {
  if (state.tab !== "stamps") return;
  const list = $("stamp-list");
  list.replaceChildren();
  const stamps = [...state.library.sellos].sort((a, b) => a.name.localeCompare(b.name, "es"));
  if (!stamps.length) {
    const info = document.createElement("p");
    info.className = "small";
    info.textContent = "Todavía no hay sellos. Elige varios tiles en la paleta o marca una zona del mapa y guárdala.";
    list.append(info);
  }
  for (const stampData of stamps) {
    const row = document.createElement("div");
    row.className = `stamp-row${stampData.id === state.stampId ? " selected" : ""}`;
    const thumb = document.createElement("button");
    thumb.type = "button";
    thumb.className = "stamp-thumb";
    thumb.append(brushThumbnail(stampData.width, stampData.height, stampData.layers));
    const meta = document.createElement("button");
    meta.type = "button";
    meta.className = "stamp-meta";
    const name = document.createElement("span");
    name.textContent = stampData.name;
    const detail = document.createElement("span");
    const missing = stampData.layers.some((entry) => !state.tilesets.has(entry.tileset));
    detail.textContent = missing ? "Falta algún Tile Set" : `${stampData.width}×${stampData.height} · ${
      stampData.layers.length === 1 ? state.tilesets.get(stampData.layers[0].tileset).label : `${stampData.layers.length} capas`}`;
    meta.append(name, detail);
    for (const button of [thumb, meta]) {
      button.title = stampData.layers.map((entry) => `${entry.layer} (${entry.tileset})`).join(" · ");
      button.addEventListener("click", () => useStamp(stampData));
    }
    const rename = document.createElement("button");
    rename.type = "button";
    rename.className = "square-button";
    rename.textContent = "✎";
    rename.title = "Renombrar";
    rename.setAttribute("aria-label", `Renombrar ${stampData.name}`);
    rename.addEventListener("click", async () => {
      const value = await askName("Renombrar sello", stampData.name);
      if (value && value !== stampData.name) libraryAction({ accion: "guardar_sello", sello: { ...stampData, name: value } });
    });
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "square-button";
    remove.textContent = "×";
    remove.title = "Eliminar";
    remove.setAttribute("aria-label", `Eliminar ${stampData.name}`);
    remove.addEventListener("click", () => {
      if (confirm(`¿Eliminar el sello «${stampData.name}»?`)) libraryAction({ accion: "quitar_sello", id: stampData.id });
    });
    row.append(thumb, meta, rename, remove);
    list.append(row);
  }
}

function useStamp(stampData) {
  if (stampData.layers.some((entry) => !state.tilesets.has(entry.tileset))) {
    toast("Este sello usa un Tile Set que ya no está en el proyecto.", "error");
    return;
  }
  const layers = stampData.layers.map((entry) => ({ ...entry, cells: Uint32Array.from(entry.cells) }));
  if (layers.length === 1) {
    selectPalette(layers[0].tileset);
    activateLayerFor(layers[0].tileset, layers[0].layer);
  }
  state.brush = { width: stampData.width, height: stampData.height, cells: null, atlas: false, multi: { ...stampData, layers } };
  state.stampId = stampData.id;
  setTool("stamp");
  renderStamps();
  refreshWorkspace();
}

async function saveBrushStamp() {
  const brush = state.brush;
  if (!brush || brush.multi || usesMix() || !mosaicValue()) return;
  const tileset = brush.tileset ?? state.palette;
  const set = state.tilesets.get(tileset);
  const name = await askName("Guardar sello", `${set.label} ${brush.width}×${brush.height}`);
  if (!name) return;
  const layerName = activeLayer()?.tileset === tileset ? activeLayer().name : set.label;
  if (await libraryAction({
    accion: "guardar_sello",
    sello: { name, width: brush.width, height: brush.height, layers: [{ tileset, layer: layerName, cells: Array.from(brush.cells) }] },
  })) {
    toast(`Sello «${name}» guardado.`);
    setTab("stamps");
  }
}

async function saveSelectionStamp() {
  const layer = activeLayer();
  const area = selectedArea(layer);
  if (!area) {
    toast("Marca primero una zona con la herramienta Selección (V).");
    return;
  }
  const grid = gridFor(layer);
  const entries = [];
  for (const other of state.layers) {
    const set = state.tilesets.get(other.tileset);
    if (!other.visible || !set || set.tileWidth !== grid.tileWidth || set.tileHeight !== grid.tileHeight) continue;
    if (other.x !== layer.x || other.y !== layer.y || !other.cells.length) continue;
    const part = capture(other, area);
    if (part.cells.some((value) => value & INDEX_MASK)) entries.push({ tileset: other.tileset, layer: other.name, cells: Array.from(part.cells) });
  }
  if (!entries.length) {
    toast("La zona no tiene tiles en las capas visibles.");
    return;
  }
  const name = await askName("Guardar la selección como sello", `Sello ${area.width}×${area.height}`);
  if (!name) return;
  if (await libraryAction({ accion: "guardar_sello", sello: { name, width: area.width, height: area.height, layers: entries } })) {
    toast(`Sello «${name}» guardado con ${entries.length} ${entries.length === 1 ? "capa" : "capas"}.`);
    setTab("stamps");
  }
}

function stampTarget(entry, single) {
  const same = state.layers.filter((layer) => layer.tileset === entry.tileset);
  if (single && activeLayer()?.tileset === entry.tileset) return activeLayer();
  return same.find((layer) => layer.name.toLocaleLowerCase() === entry.layer.toLocaleLowerCase()) ?? same[0] ?? null;
}

function placeMultiStamp(cell) {
  const multi = state.brush.multi;
  updateMap(() => {
    let changed = false;
    const created = [];
    for (const entry of multi.layers) {
      let target = stampTarget(entry, multi.layers.length === 1);
      if (!target) {
        const name = uniqueLayerName(entry.layer);
        target = newLayer(created.some((layer) => layer.name === name) ? `${name} ${created.length + 2}` : name, entry.tileset);
        created.push(target);
      }
      if (isLocked(target)) continue;
      bindTileset(target);
      if (stamp(target, cell, { width: multi.width, height: multi.height, cells: entry.cells })) changed = true;
    }
    if (created.length) {
      // Conserva el orden del sello: su primera capa queda delante.
      state.layers = [...created, ...state.layers];
      toast(`Capas nuevas: ${created.map((layer) => layer.name).join(", ")}.`);
      changed = true;
    }
    return changed;
  });
}

// ---------------------------------------------------------------------------
// Autotile
// ---------------------------------------------------------------------------
const neighborNames = [[1, "Norte"], [2, "Este"], [4, "Sur"], [8, "Oeste"]];

function renderRules() {
  if (state.tab !== "rules") return;
  const select = $("rule");
  const set = currentSet();
  const matching = rulesFor(state.palette);
  const rule = activeRule();
  select.replaceChildren(...matching.map((entry) => option(entry.name, entry.id)));
  if (!matching.length) select.append(option(`Sin reglas en ${set?.label ?? "este Tile Set"}`, ""));
  select.value = rule?.id ?? "";
  select.disabled = !matching.length;
  $("add-rule").disabled = !set || !mosaicValue() || Boolean(state.brush?.multi);
  $("remove-rule").disabled = !rule;
  $("rule-details").hidden = !rule;
  $("rule-empty").hidden = Boolean(rule);
  if (!rule) return;

  $("rule-hint").textContent = state.mask === null
    ? `Base: ${tileName(set, rule.base)}. Elige una combinación de vecinos y después su tile en la hoja de abajo.`
    : "Pulsa en la hoja el tile para esta combinación (Esc cancela).";
  const masks = $("masks");
  masks.replaceChildren();
  for (let mask = 0; mask < 16; mask++) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "mask";
    button.setAttribute("aria-pressed", String(state.mask === mask));
    const pattern = neighborNames.filter(([bit]) => (mask & bit)).map(([, label]) => label).join(", ");
    const index = rule.variants[mask];
    button.title = `${pattern || "Sin vecinos"}: ${index ? tileName(set, index) : `base ${tileName(set, rule.base)}`}`;
    button.setAttribute("aria-label", button.title);
    const graph = document.createElement("span");
    graph.className = "mask-graph";
    graph.setAttribute("aria-hidden", "true");
    for (const bit of [0, 1, 0, 8, 16, 2, 0, 4, 0]) {
      const pixel = document.createElement("i");
      if (bit === 16 || (mask & bit)) pixel.className = "connected";
      graph.append(pixel);
    }
    button.append(graph);
    if (index) {
      const thumbnail = document.createElement("canvas");
      thumbnail.width = set.tileWidth;
      thumbnail.height = set.tileHeight;
      drawTile(thumbnail.getContext("2d"), set, index, 0, 0);
      button.append(thumbnail);
    }
    button.addEventListener("click", () => {
      state.mask = state.mask === mask ? null : mask;
      renderRules();
    });
    masks.append(button);
  }
  $("unassign-mask").disabled = state.mask === null || !rule.variants[state.mask];
}

function ruleConflict(value, current = null) {
  const conflict = rulesFor(state.palette).find((rule) => rule !== current && ruleContains(rule, value));
  if (!conflict) return false;
  toast(`El tile ${tileName(currentSet(), value)} ya pertenece a la regla «${conflict.name}».`, "error");
  return true;
}

function assignMask(value) {
  const rule = activeRule();
  const tile = value & INDEX_MASK;
  if (!rule || state.mask === null || !tile || ruleConflict(tile, rule)) return false;
  rule.variants[state.mask] = tile;
  state.mask = null;
  libraryAction({ accion: "guardar_regla", regla: rule });
  renderRules();
  return true;
}

// ---------------------------------------------------------------------------
// Dibujo del mapa
// ---------------------------------------------------------------------------
function scheduleDraw() {
  if (!state.frame) state.frame = requestAnimationFrame(drawMap);
}

function fitRoom() {
  if (!state.room) return;
  const rect = map.getBoundingClientRect();
  const zoom = Math.max(.05, Math.min(
    (rect.width - 56) / state.room.width, (rect.height - 56) / state.room.height, 3,
  ));
  state.view = {
    x: Math.round((rect.width - state.room.width * zoom) / 2),
    y: Math.round((rect.height - state.room.height * zoom) / 2), zoom,
  };
  renderControls();
  scheduleDraw();
}

function zoomMap(factor, point = null) {
  if (!state.room) return;
  const { width, height } = map.getBoundingClientRect();
  const center = point ?? { x: width / 2, y: height / 2 };
  const view = state.view;
  const next = Math.max(.05, Math.min(16, view.zoom * factor));
  const ratio = next / view.zoom;
  view.x = center.x - (center.x - view.x) * ratio;
  view.y = center.y - (center.y - view.y) * ratio;
  view.zoom = next;
  state.hover = null;
  renderControls();
  scheduleDraw();
}

function centerOn(zone) {
  const grid = gridFor(activeLayer() ?? state.layers[0]) ?? { tileWidth: 16, tileHeight: 16, x: 0, y: 0 };
  const rect = map.getBoundingClientRect();
  const [x0, y0, x1, y1] = zone;
  const width = (x1 - x0 + 1) * grid.tileWidth, height = (y1 - y0 + 1) * grid.tileHeight;
  const zoom = Math.max(.25, Math.min(6, (rect.width - 120) / width, (rect.height - 120) / height));
  state.view = {
    zoom,
    x: rect.width / 2 - (grid.x + (x0 * grid.tileWidth + width / 2)) * zoom,
    y: rect.height / 2 - (grid.y + (y0 * grid.tileHeight + height / 2)) * zoom,
  };
  renderControls();
  scheduleDraw();
}

function flashArea(zone, seconds = 2.6) {
  state.flash = { zone, until: performance.now() + seconds * 1000 };
  scheduleDraw();
}

function mapPoint(event) {
  const rect = map.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

function cellPoint(point, grid, clamp = false) {
  if (!grid) return null;
  const worldX = (point.x - state.view.x) / state.view.zoom;
  const worldY = (point.y - state.view.y) / state.view.zoom;
  const x = Math.floor((worldX - grid.x) / grid.tileWidth);
  const y = Math.floor((worldY - grid.y) / grid.tileHeight);
  if (clamp) return { x: Math.max(0, Math.min(grid.columns - 1, x)), y: Math.max(0, Math.min(grid.rows - 1, y)) };
  return contains(grid, x, y) ? { x, y } : null;
}

function moveDestination({ grid, source, start, last }) {
  return {
    x: Math.max(0, Math.min(grid.columns - source.width, source.x + last.x - start.x)),
    y: Math.max(0, Math.min(grid.rows - source.height, source.y + last.y - start.y)),
    width: source.width,
    height: source.height,
  };
}

/** Cada capa se dibuja una vez en un lienzo propio; mover o hacer zoom sólo lo copia. */
function layerImage(layer, set) {
  const key = `${layer.rev ?? 0}|${set.id}|${set.version}|${layer.columns}x${layer.rows}`;
  const cached = layerCache.get(layer);
  if (cached?.key === key) return cached.canvas;
  const canvas = cached?.canvas ?? document.createElement("canvas");
  canvas.width = Math.max(1, layer.columns * set.tileWidth);
  canvas.height = Math.max(1, layer.rows * set.tileHeight);
  const ctx = canvas.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  for (let i = 0; i < layer.cells.length; i++) {
    const value = layer.cells[i];
    if (value & INDEX_MASK) drawTile(ctx, set, value, i % layer.columns * set.tileWidth, Math.floor(i / layer.columns) * set.tileHeight);
  }
  layerCache.set(layer, { canvas, key });
  return canvas;
}

function drawMovingLayer(layer, set, moving, destination, rect) {
  const { x, y, zoom } = state.view;
  const startX = Math.max(0, Math.floor((-x / zoom - layer.x) / set.tileWidth));
  const startY = Math.max(0, Math.floor((-y / zoom - layer.y) / set.tileHeight));
  const endX = Math.min(layer.columns, Math.ceil(((rect.width - x) / zoom - layer.x) / set.tileWidth));
  const endY = Math.min(layer.rows, Math.ceil(((rect.height - y) / zoom - layer.y) / set.tileHeight));
  const source = moving.source;
  for (let row = startY; row < endY; row++) {
    for (let col = startX; col < endX; col++) {
      let value = layer.cells[row * layer.columns + col];
      if (inArea(source, col, row)) value = 0;
      if (inArea(destination, col, row)) {
        const moved = source.cells[(row - destination.y) * source.width + col - destination.x];
        if (moved & INDEX_MASK) value = moved;
      }
      drawTile(context, set, value, layer.x + col * set.tileWidth, layer.y + row * set.tileHeight);
    }
  }
}

function drawMap() {
  state.frame = 0;
  const rect = map.getBoundingClientRect();
  const scale = window.devicePixelRatio || 1;
  const w = Math.round(rect.width * scale), h = Math.round(rect.height * scale);
  if (map.width !== w || map.height !== h) { map.width = w; map.height = h; }
  context.setTransform(scale, 0, 0, scale, 0, 0);
  context.clearRect(0, 0, rect.width, rect.height);
  context.imageSmoothingEnabled = false;
  if (!state.room) return;

  const { x, y, zoom } = state.view;
  const room = state.room;
  context.translate(x, y);
  context.scale(zoom, zoom);
  context.fillStyle = "#21312c";
  context.fillRect(0, 0, room.width, room.height);
  const moving = state.gesture?.kind === "move-area" ? state.gesture : null;
  const destination = moving && moveDestination(moving);
  for (let i = state.layers.length - 1; i >= 0; i--) {
    const layer = state.layers[i];
    const set = state.tilesets.get(layer.tileset);
    if (!layer.visible || !set?.image || !layer.cells.length) continue;
    context.globalAlpha = state.dim && layer.id !== state.active ? .28 : 1;
    if (moving?.layer === layer) drawMovingLayer(layer, set, moving, destination, rect);
    else context.drawImage(layerImage(layer, set), layer.x, layer.y);
  }
  context.globalAlpha = 1;

  const layer = activeLayer();
  const grid = gridFor(layer);
  if (grid && $("grid").checked && Math.min(grid.tileWidth, grid.tileHeight) * zoom >= 5) {
    context.strokeStyle = "#afccb12c";
    context.lineWidth = 1 / zoom;
    context.beginPath();
    const minX = Math.max(0, Math.ceil((-x / zoom - grid.x) / grid.tileWidth));
    const maxX = Math.min(grid.columns, Math.floor(((rect.width - x) / zoom - grid.x) / grid.tileWidth));
    const minY = Math.max(0, Math.ceil((-y / zoom - grid.y) / grid.tileHeight));
    const maxY = Math.min(grid.rows, Math.floor(((rect.height - y) / zoom - grid.y) / grid.tileHeight));
    for (let col = minX; col <= maxX; col++) {
      const gx = grid.x + col * grid.tileWidth;
      context.moveTo(gx, grid.y);
      context.lineTo(gx, grid.y + grid.rows * grid.tileHeight);
    }
    for (let row = minY; row <= maxY; row++) {
      const gy = grid.y + row * grid.tileHeight;
      context.moveTo(grid.x, gy);
      context.lineTo(grid.x + grid.columns * grid.tileWidth, gy);
    }
    context.stroke();
  }
  context.strokeStyle = "#668b79";
  context.lineWidth = 1 / zoom;
  context.strokeRect(0, 0, room.width, room.height);
  if (state.selection && grid && state.tool !== "select") {
    const area = state.selection;
    context.strokeStyle = "#d1ffae99";
    context.setLineDash([4 / zoom, 3 / zoom]);
    context.strokeRect(grid.x + area.x * grid.tileWidth, grid.y + area.y * grid.tileHeight,
      area.width * grid.tileWidth, area.height * grid.tileHeight);
    context.setLineDash([]);
  }
  drawFlash(grid ?? gridFor(state.layers[0]));
  drawCursor(layer, grid);
}

function drawFlash(grid) {
  const flash = state.flash;
  if (!flash || !grid) return;
  const left = flash.until - performance.now();
  if (left <= 0) {
    state.flash = null;
    return;
  }
  const [x0, y0, x1, y1] = flash.zone;
  const pulse = .55 + .45 * Math.sin(performance.now() / 140);
  context.save();
  context.globalAlpha = Math.min(1, left / 600) * pulse;
  context.strokeStyle = "#7cc6ff";
  context.fillStyle = "#7cc6ff22";
  context.lineWidth = 2.5 / state.view.zoom;
  const x = grid.x + x0 * grid.tileWidth, y = grid.y + y0 * grid.tileHeight;
  const w = (x1 - x0 + 1) * grid.tileWidth, h = (y1 - y0 + 1) * grid.tileHeight;
  context.fillRect(x, y, w, h);
  context.strokeRect(x, y, w, h);
  context.restore();
  scheduleDraw();
}

function drawStampPreview(brush, x, y, w, h) {
  context.globalAlpha = .6;
  if (brush.multi) {
    for (const entry of [...brush.multi.layers].reverse()) {
      const set = state.tilesets.get(entry.tileset);
      if (!set) continue;
      entry.cells.forEach((value, i) => drawTile(context, set, value, x + i % brush.width * w, y + Math.floor(i / brush.width) * h));
    }
  } else {
    const set = currentSet();
    for (let row = 0; row < brush.height; row++) {
      for (let col = 0; col < brush.width; col++) {
        drawTile(context, set, brush.cells[row * brush.width + col], x + col * w, y + row * h);
      }
    }
  }
  context.globalAlpha = 1;
}

function drawCursor(layer, grid) {
  if (!layer?.visible || !grid || state.tool === "pan" || state.space || state.busy) return;
  const gesture = state.gesture;
  const selectingArea = ["rectangle", "capture", "pick"].includes(gesture?.kind);
  const erase = state.tool === "erase";
  const blocked = isLocked(layer) && !["select", "pick"].includes(state.tool);
  context.fillStyle = blocked ? "#9994" : erase ? "#e9a37a35" : "#d1ffae25";
  context.strokeStyle = blocked ? "#aaa" : erase ? "#efa985" : gesture?.kind === "pick" ? "#8ec5ff" : "#d1ffae";
  context.lineWidth = 1.5 / state.view.zoom;

  const { tileWidth: w, tileHeight: h } = grid;
  const set = currentSet();
  const paletteMatches = layer.tileset === null || layer.tileset === set?.id;
  if (state.tool === "select") {
    const area = gesture?.kind === "move-area" ? moveDestination(gesture)
      : gesture?.kind === "select" ? bounds(gesture.start, gesture.last) : selectedArea(layer);
    if (area) {
      const x = grid.x + area.x * w, y = grid.y + area.y * h;
      context.setLineDash([4 / state.view.zoom, 3 / state.view.zoom]);
      context.strokeRect(x, y, area.width * w, area.height * h);
      context.setLineDash([]);
    }
    return;
  }
  if (!selectingArea && sizedTools.has(state.tool) && state.hover) {
    const offsets = gesture?.offsets ?? brushOffsets(state.brushShape, state.brushSize);
    const value = state.tool === "auto" ? activeRule()?.base ?? 0 : mosaicValue();
    for (const [dx, dy] of offsets) {
      const col = state.hover.x + dx;
      const row = state.hover.y + dy;
      if (!contains(grid, col, row)) continue;
      const x = grid.x + col * w;
      const y = grid.y + row * h;
      if (!gesture && !erase && !usesMix() && paletteMatches && set && !blocked) {
        context.globalAlpha = .6;
        drawTile(context, set, value, x, y);
        context.globalAlpha = 1;
      }
      context.fillRect(x, y, w, h);
      context.strokeRect(x, y, w, h);
    }
    return;
  }

  let area;
  if (selectingArea) area = bounds(gesture.start, gesture.last);
  else if (state.hover) {
    area = { ...state.hover, width: 1, height: 1 };
    if (state.tool === "stamp" && state.brush) {
      area.width = Math.min(state.brush.width, grid.columns - area.x);
      area.height = Math.min(state.brush.height, grid.rows - area.y);
    }
  } else return;

  const x = grid.x + area.x * w, y = grid.y + area.y * h;
  if (state.brush && !gesture && !usesMix() && !blocked) {
    if (state.tool === "stamp" && (state.brush.multi || (paletteMatches && set))) drawStampPreview(state.brush, x, y, w, h);
    else if ((state.tool === "fill" || state.tool === "rectangle") && paletteMatches && set) {
      context.globalAlpha = .6;
      drawTile(context, set, mosaicValue(), x, y);
      context.globalAlpha = 1;
    }
  }
  context.fillRect(x, y, area.width * w, area.height * h);
  context.strokeRect(x, y, area.width * w, area.height * h);
}

// ---------------------------------------------------------------------------
// Ratón sobre el mapa
// ---------------------------------------------------------------------------
function startPick(event) {
  const layer = activeLayer() ?? state.layers[0];
  const grid = gridFor(layer);
  const cell = cellPoint(mapPoint(event), grid);
  if (!cell) return;
  event.preventDefault();
  state.gesture = { kind: "pick", id: event.pointerId, start: cell, last: cell, grid, layer };
  map.setPointerCapture(event.pointerId);
  scheduleDraw();
}

function pickTile(cell) {
  let layer = activeLayer();
  const valueAt = (entry) => (entry?.visible && entry.cells.length && contains(entry, cell.x, cell.y))
    ? entry.cells[cell.y * entry.columns + cell.x] : 0;
  let value = valueAt(layer);
  if (!(value & INDEX_MASK)) {
    layer = state.layers.find((entry) => entry.tileset && (valueAt(entry) & INDEX_MASK));
    value = valueAt(layer);
  }
  if (!(value & INDEX_MASK)) {
    toast("No hay ningún tile en esa celda.");
    return;
  }
  if (layer.id !== state.active) {
    state.active = layer.id;
    toast(`Capa activa: ${layer.name}`);
  }
  selectPalette(layer.tileset);
  const set = currentSet();
  const index = value & INDEX_MASK;
  state.brush = {
    x: index % set.columns, y: Math.floor(index / set.columns), width: 1, height: 1,
    cells: Uint32Array.of(value), atlas: !flagsOf(value), tileset: set.id,
  };
  state.stampId = null;
  if (!["paint", "fill", "rectangle"].includes(state.tool)) setTool("paint");
  renderPalette();
  refreshWorkspace();
}

function captureArea(layer, area) {
  if (!layer?.tileset || !layer.cells.length) return;
  const brush = capture(layer, area);
  if (!brush.cells.some((value) => value & INDEX_MASK)) {
    toast("Esa zona no tiene tiles en la capa activa.");
    return;
  }
  selectPalette(layer.tileset);
  state.brush = { ...brush, tileset: layer.tileset };
  state.stampId = null;
  setTool("stamp");
  renderPalette();
  refreshWorkspace();
}

function startStroke(event) {
  if (!state.room || state.gesture) return;
  if (event.button === 2) {
    startPick(event);
    return;
  }
  if (![0, 1].includes(event.button)) return;
  const point = mapPoint(event);
  if (state.tool === "pan" || state.space || event.button === 1) {
    state.gesture = { kind: "pan", id: event.pointerId, last: point };
    map.setPointerCapture(event.pointerId);
    map.dataset.dragging = "true";
    event.preventDefault();
    return;
  }
  if (state.tool === "pick") {
    startPick(event);
    return;
  }
  const layer = activeLayer();
  if (!editable() || !layer?.visible) return;
  const grid = gridFor(layer);
  const cell = cellPoint(point, grid);
  if (!cell) return;
  const kind = state.tool;
  if (kind === "select") {
    if (!layer.cells.length) return;
    const area = selectedArea(layer);
    const source = area && inArea(area, cell.x, cell.y) && !isLocked(layer) ? capture(layer, area) : null;
    state.gesture = {
      kind: source ? "move-area" : "select", id: event.pointerId, start: cell, last: cell, layer, grid, source,
    };
    map.setPointerCapture(event.pointerId);
    event.preventDefault();
    scheduleDraw();
    return;
  }
  if (isLocked(layer) && kind !== "capture") {
    toast(`La capa «${layer.name}» está bloqueada: desbloquéala con el candado.`);
    return;
  }
  if (kind === "stamp" && state.brush?.multi) {
    event.preventDefault();
    placeMultiStamp(cell);
    return;
  }
  const rule = kind === "auto" ? activeRule() : null;
  const value = brushValue(kind);
  if (kind !== "capture" && kind !== "erase" && layer.tileset && layer.tileset !== state.palette) {
    toast("La paleta muestra otro Tile Set que el de esta capa.");
    return;
  }
  if (kind === "erase" && (!layer.tileset || !layer.cells.length)) return;
  if (kind === "auto" && !rule) return;
  if (["paint", "rectangle", "fill", "stamp"].includes(kind) && !value) return;

  event.preventDefault();
  if (kind === "fill" || kind === "stamp") {
    if (updateMap(() => {
      bindTileset(layer);
      return kind === "fill" ? fill(layer, cell.x, cell.y, value) : stamp(layer, cell, state.brush);
    })) pushRecent();
    return;
  }

  const mode = rule && event.shiftKey ? "rectangle" : kind;
  const gesture = { kind: mode, id: event.pointerId, start: cell, last: cell, layer, grid, rule, value, changed: false };
  state.gesture = gesture;
  map.setPointerCapture(event.pointerId);
  if (mode !== "rectangle" && mode !== "capture") {
    gesture.before = snapshot();
    gesture.offsets = brushOffsets(state.brushShape, state.brushSize);
    gesture.visited = new Set();
    bindTileset(layer);
    const last = state.lastPaint;
    if (event.shiftKey && last?.layerId === layer.id && (mode === "paint" || mode === "erase")) {
      gesture.last = { x: last.x, y: last.y };
    }
    paintLine(gesture, cell);
  }
  scheduleDraw();
}

function paintLine(gesture, cell) {
  const { kind, layer, last, rule, offsets, visited } = gesture;
  const edited = new Set();
  const value = kind === "erase" ? 0 : (rule?.base ?? gesture.value);
  const choose = typeof value === "function" ? value : () => value;
  line(last, cell, (x, y) => {
    for (const [dx, dy] of offsets) {
      const col = x + dx;
      const row = y + dy;
      if (!contains(layer, col, row)) continue;
      const index = row * layer.columns + col;
      if (visited.has(index)) continue;
      visited.add(index);
      edited.add(index);
      if (!rule || !ruleContains(rule, layer.cells[index])) {
        if (setCell(layer, col, row, choose())) gesture.changed = true;
      }
    }
  });
  if (kind === "auto" || kind === "erase") {
    if (autotile(layer, edited, rulesFor(layer.tileset))) gesture.changed = true;
  }
  gesture.last = cell;
  touch(layer);
}

function updatePointerInfo() {
  const hover = state.hover;
  const layer = activeLayer();
  const grid = gridFor(layer);
  if (!hover || !grid) {
    $("position").textContent = "";
    $("tile-info").textContent = "";
    return;
  }
  $("position").textContent = `x ${hover.x} · y ${hover.y}  (${grid.x + hover.x * grid.tileWidth}, ${grid.y + hover.y * grid.tileHeight} px)`;
  const value = layer.cells.length ? layer.cells[hover.y * layer.columns + hover.x] : 0;
  const set = state.tilesets.get(layer.tileset);
  $("tile-info").textContent = value & INDEX_MASK ? `${layer.name}: ${tileName(set, value)}` : "";
}

function moveStroke(event) {
  const point = mapPoint(event);
  const gesture = state.gesture;
  if (gesture?.id === event.pointerId) {
    if (gesture.kind === "pan") {
      state.view.x += point.x - gesture.last.x;
      state.view.y += point.y - gesture.last.y;
      gesture.last = point;
      state.hover = null;
      scheduleDraw();
      return;
    }
    const cell = cellPoint(point, gesture.grid, true);
    if (cell.x !== gesture.last.x || cell.y !== gesture.last.y) {
      if (["rectangle", "capture", "select", "move-area", "pick"].includes(gesture.kind)) gesture.last = cell;
      else paintLine(gesture, cell);
    }
  }
  const hover = cellPoint(point, gridFor(activeLayer()));
  if (hover?.x !== state.hover?.x || hover?.y !== state.hover?.y) {
    state.hover = hover;
    updatePointerInfo();
    scheduleSession();
  }
  scheduleDraw();
}

function finishStroke(event, canceled = false) {
  const gesture = state.gesture;
  if (gesture?.id !== event.pointerId) return;
  if (!canceled) moveStroke(event);
  state.gesture = null;
  map.dataset.dragging = "false";
  if (canceled) {
    if (gesture.revert && gesture.before) {
      state.layers = gesture.before.layers;
      state.active = gesture.before.active;
      refreshWorkspace();
    } else if (gesture.changed && gesture.before) remember(gesture.before);
  } else if (gesture.kind === "pick") {
    const area = bounds(gesture.start, gesture.last);
    if (area.width === 1 && area.height === 1) pickTile(gesture.start);
    else captureArea(activeLayer(), area);
  } else if (gesture.kind === "select") {
    state.selection = { ...bounds(gesture.start, gesture.last), layerId: gesture.layer.id };
    renderControls();
    scheduleSession();
  } else if (gesture.kind === "move-area") {
    const destination = moveDestination(gesture);
    updateMap(() => {
      state.selection = { ...destination, layerId: gesture.layer.id };
      return moveArea(gesture.layer, gesture.source, destination);
    });
  } else if (gesture.kind === "rectangle") {
    if (updateMap(() => {
      bindTileset(gesture.layer);
      const area = bounds(gesture.start, gesture.last);
      if (gesture.rule) return autotileRectangle(gesture.layer, area, gesture.rule, rulesFor(gesture.layer.tileset));
      return rectangle(gesture.layer, area, gesture.value);
    })) pushRecent();
  } else if (gesture.kind === "capture") {
    captureArea(gesture.layer, bounds(gesture.start, gesture.last));
  } else {
    state.lastPaint = { layerId: gesture.layer.id, x: gesture.last.x, y: gesture.last.y };
    if (gesture.changed) {
      remember(gesture.before);
      if (gesture.kind === "paint") pushRecent();
    }
  }
  scheduleDraw();
}

// ---------------------------------------------------------------------------
// Portapapeles y selección
// ---------------------------------------------------------------------------
function selectionOrHint() {
  const layer = activeLayer();
  const area = selectedArea(layer);
  if (!area) toast("Marca primero una zona con la herramienta Selección (V).");
  return area ? { layer, area } : null;
}

function copySelection(cut) {
  const found = selectionOrHint();
  if (!found) return;
  const { layer, area } = found;
  state.clipboard = { ...capture(layer, area), tileset: layer.tileset };
  if (cut) {
    if (isLocked(layer)) {
      toast(`La capa «${layer.name}» está bloqueada.`);
      return;
    }
    updateMap(() => rectangle(layer, area, 0));
  }
  toast(`${cut ? "Cortado" : "Copiado"} ${area.width}×${area.height}. Pégalo con Ctrl+V.`);
}

function pasteClipboard() {
  const clip = state.clipboard;
  if (!clip) {
    toast("No hay nada copiado. Selecciona una zona (V) y pulsa Ctrl+C.");
    return;
  }
  selectPalette(clip.tileset);
  activateLayerFor(clip.tileset);
  state.brush = { ...clip, cells: clip.cells.slice() };
  state.stampId = null;
  setTool("stamp");
  refreshWorkspace();
}

function clearSelection() {
  const found = selectionOrHint();
  if (!found || isLocked(found.layer)) return;
  updateMap(() => rectangle(found.layer, found.area, 0));
}

function selectAll() {
  const layer = activeLayer();
  if (!layer?.cells.length) return;
  setTool("select");
  state.selection = { x: 0, y: 0, width: layer.columns, height: layer.rows, layerId: layer.id };
  refreshWorkspace();
}

// ---------------------------------------------------------------------------
// Sincronización en vivo y órdenes de la CLI
// ---------------------------------------------------------------------------
async function loadTilesets(list) {
  const next = new Map();
  await Promise.all(list.map(async (set) => {
    const old = state.tilesets.get(set.id);
    if (old?.version === set.version && old.image) {
      set.image = old.image;
    } else {
      const image = new Image();
      image.src = set.url;
      try {
        await image.decode();
        set.image = image;
      } catch {
        set.image = old?.image ?? null;
      }
    }
    next.set(set.id, set);
  }));
  state.tilesets = new Map([...next].sort(([, a], [, b]) => `${a.group}/${a.label}`.localeCompare(`${b.group}/${b.label}`, "es")));
}

async function refreshProject(announce = true) {
  const project = await request("/api/proyecto");
  const before = new Set(state.tilesets.keys());
  await loadTilesets(project.tilesets);
  state.project = project;
  state.live.proyecto = project.firma;
  $("project-name").textContent = project.name;
  document.title = `${project.name} · Editor de tiles`;
  const roomSelect = $("room");
  const current = state.room?.name ?? roomSelect.value;
  roomSelect.replaceChildren(...project.rooms.map((name) => option(name, name)));
  if (current) roomSelect.value = current;
  if (announce) {
    const added = project.tilesets.filter((set) => !before.has(set.id)).map((set) => set.label);
    if (added.length) toast(`Tile Set nuevo detectado: ${added.join(", ")}.`, "external");
    if (project.warnings.length) toast(`No se abrieron algunos Tile Sets: ${project.warnings.join(" · ")}.`, "error");
  }
  if (!state.tilesets.has(state.palette)) {
    state.palette = null;
    const first = state.tilesets.keys().next().value;
    if (first) selectPalette(first);
  }
  state.recent = state.recent.filter((entry) => state.tilesets.has(entry.tileset));
  renderTilesetOptions();
  renderPalette();
  renderRecent();
  renderStamps();
  refreshWorkspace();
}

async function roomChangedOutside(revision, quietly) {
  if (state.gesture || state.busy) return;
  if (!isDirty()) {
    await loadRoom(state.room.name, { keepView: true, quiet: true });
    if (!quietly) toast("La sala cambió fuera del editor y se ha recargado.", "external");
  } else if (state.external !== revision) {
    state.external = revision;
    showBanner("La sala cambió en disco (IDE o CLI) mientras tenías cambios sin guardar. Para guardar hay que recargarla y tus cambios se perderán: antes puedes copiar lo que quieras conservar con Selección + Ctrl+C, que sobrevive a la recarga.");
  }
}

async function runOrder(order) {
  if (order.tipo === "aviso") {
    toast(order.texto ?? "", "external");
    return;
  }
  if (order.sala && order.sala !== state.room?.name) {
    if (isDirty()) {
      toast(`La CLI pidió abrir ${order.sala}, pero tienes cambios sin guardar aquí.`, "external");
      return;
    }
    await loadRoom(order.sala);
  }
  if (order.tipo === "enfocar") {
    if (order.zona) {
      flashArea(order.zona);
      if (order.mover) centerOn(order.zona);
    }
    if (order.texto) toast(`Desde la CLI · ${order.texto}`, "external");
  }
}

async function poll() {
  clearTimeout(state.live.timer);
  if (!document.hidden && state.project) {
    const saves = state.saves;
    try {
      const params = new URLSearchParams({ sala: state.room?.name ?? "", orden: state.live.orden ?? 0 });
      const status = await request(`/api/estado?${params}`);
      setLive(true);
      if (status.proyecto !== state.live.proyecto) await refreshProject();
      if (status.biblioteca !== state.live.biblioteca) await loadLibrary();
      const orders = state.live.orden === null ? [] : status.ordenes;
      state.live.orden = Math.max(state.live.orden ?? 0, status.ultimaOrden);
      const explained = orders.some((order) => order.sala === state.room?.name && order.texto);
      if (state.room && status.sala && status.sala !== state.room.revision && saves === state.saves) {
        await roomChangedOutside(status.sala, explained);
      }
      for (const order of orders) await runOrder(order);
      if (++state.live.tick % 4 === 0) sendSession(true);
    } catch {
      setLive(false);
    }
  }
  state.live.timer = setTimeout(poll, 1000);
}

function sessionData() {
  const layer = activeLayer();
  const area = selectedArea(layer);
  return {
    sala: state.room?.name ?? null, capa: layer?.name ?? null, tileset: layer?.tileset ?? null,
    herramienta: toolNames[state.tool] ?? state.tool, sinGuardar: isDirty(),
    seleccion: area ? { x: area.x, y: area.y, ancho: area.width, alto: area.height } : null,
    cursor: state.hover ? { x: state.hover.x, y: state.hover.y } : null,
    pincel: { tileset: state.brush?.tileset ?? state.palette, descripcion: describeBrush() },
  };
}

function scheduleSession() {
  clearTimeout(state.sessionTimer);
  state.sessionTimer = setTimeout(() => sendSession(false), 250);
}

async function sendSession(force) {
  if (!state.project) return;
  const body = JSON.stringify(sessionData());
  if (!force && body === state.sessionKey) return;
  state.sessionKey = body;
  try {
    await fetch("/api/sesion", { method: "POST", headers: { "Content-Type": "application/json" }, body });
  } catch {
    // El indicador «En vivo» ya avisa si el servidor no responde.
  }
}

// ---------------------------------------------------------------------------
// Historial de guardados
// ---------------------------------------------------------------------------
async function openHistory() {
  if (!state.room) return;
  try {
    const { historial } = await request(`/api/historial?nombre=${encodeURIComponent(state.room.name)}`);
    const list = $("history-list");
    list.replaceChildren(...historial.map((entry) => {
      const item = document.createElement("li");
      item.textContent = `${entry.fecha} · guardado desde ${entry.origen === "cli" ? "la CLI" : "el editor"}`;
      return item;
    }));
    if (!historial.length) {
      const item = document.createElement("li");
      item.textContent = "Todavía no hay guardados de esta sala hechos con el editor o la CLI.";
      list.append(item);
    }
    $("history-undo").disabled = !historial.length;
    $("history-dialog").showModal();
  } catch (error) {
    toast(error.message, "error");
  }
}

async function undoLastSave() {
  if (isDirty() && !confirm("Tienes cambios sin guardar que se perderán. ¿Deshacer igualmente el último guardado?")) return;
  try {
    state.saves++;
    await post("/api/deshacer", { sala: state.room.name });
    $("history-dialog").close();
    await loadRoom(state.room.name, { keepView: true, quiet: true });
    toast("La sala ha vuelto a como estaba antes del último guardado.");
  } catch (error) {
    toast(error.message, "error");
  }
}

// ---------------------------------------------------------------------------
// Eventos
// ---------------------------------------------------------------------------
$("room").addEventListener("change", (event) => {
  if (state.gesture || (isDirty() && !confirm("¿Cambiar de sala y descartar los cambios sin guardar?"))) {
    event.target.value = state.room.name;
    return;
  }
  loadRoom(event.target.value);
});
$("save").addEventListener("click", saveRoom);
$("add-layer").addEventListener("click", addLayer);
$("raise-layer").addEventListener("click", () => moveLayer(-1));
$("lower-layer").addEventListener("click", () => moveLayer(1));
$("layer-list").addEventListener("dragstart", (event) => {
  const grip = event.target.closest(".layer-grip[draggable=true]");
  if (!grip || !editable() || state.gesture) {
    event.preventDefault();
    return;
  }
  const row = grip.closest(".layer-row");
  state.layerDrag = { row, target: null };
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", row.dataset.layerId);
  event.dataTransfer.setDragImage(row, grip.offsetWidth / 2, row.offsetHeight / 2);
  row.classList.add("dragging");
});
$("layer-list").addEventListener("dragover", layerDropIndex);
$("layer-list").addEventListener("dragleave", (event) => {
  const drag = state.layerDrag;
  if (drag?.target && !event.currentTarget.contains(event.relatedTarget)) {
    delete drag.target.dataset.dropEdge;
    drag.target = null;
  }
});
$("layer-list").addEventListener("drop", (event) => {
  const target = layerDropIndex(event);
  const id = state.layerDrag?.row.dataset.layerId;
  clearLayerDrag();
  if (target !== null && id) placeLayer(id, target);
});
$("layer-list").addEventListener("dragend", clearLayerDrag);
$("rename-layer").addEventListener("click", () => renameLayer());
$("remove-layer").addEventListener("click", () => {
  const layer = activeLayer();
  if (!layer || !editable() || !confirm(`¿Quitar la capa «${layer.name}»?`)) return;
  updateMap(() => {
    const index = state.layers.indexOf(layer);
    state.layers.splice(index, 1);
    const next = state.layers[Math.min(index, state.layers.length - 1)];
    state.active = next?.id ?? null;
    if (next?.tileset) selectPalette(next.tileset);
    return true;
  });
});
$("dim").addEventListener("change", (event) => {
  state.dim = event.target.checked;
  savePrefs();
  scheduleDraw();
});
$("undo").addEventListener("click", () => restore(state.history, state.redo));
$("redo").addEventListener("click", () => restore(state.redo, state.history));
$("grid").addEventListener("change", () => {
  savePrefs();
  scheduleDraw();
});
$("zoom-out").addEventListener("click", () => zoomMap(1 / 1.25));
$("zoom-in").addEventListener("click", () => zoomMap(1.25));
$("zoom").addEventListener("click", () => zoomMap(1 / state.view.zoom));
$("fit").addEventListener("click", fitRoom);
$("brush-size").replaceChildren(...Array.from({ length: MAX_BRUSH }, (_, i) => option(`${i + 1} × ${i + 1}`, i + 1)));
$("brush-shape").addEventListener("change", (event) => {
  state.brushShape = event.target.value;
  refreshBrush();
});
$("brush-size").addEventListener("change", (event) => {
  state.brushSize = Number(event.target.value);
  refreshBrush();
});
$("mix-toggle").addEventListener("click", toggleMix);
$("mix-clear").addEventListener("click", () => {
  state.mixtures.delete(state.palette);
  refreshBrush();
});
for (const button of $("transforms").querySelectorAll("button")) {
  button.addEventListener("click", () => applyTransform(button.dataset.transform));
}
$("tileset").addEventListener("change", (event) => {
  selectPalette(event.target.value);
  savePrefs();
  refreshWorkspace();
});
$("tileset-search").addEventListener("input", (event) => {
  state.search = event.target.value;
  renderTilesetOptions();
});
$("tileset-search").addEventListener("keydown", (event) => {
  if (event.key !== "Enter") return;
  const first = $("tileset").querySelector("option");
  if (first) {
    selectPalette(first.value);
    refreshWorkspace();
  }
});
$("use-tileset").addEventListener("click", () => {
  const layer = activeLayer();
  if (layer && !layer.tileset) {
    updateMap(() => {
      bindTileset(layer);
      return true;
    });
  } else addLayer();
});
$("capture").addEventListener("click", () => {
  const layer = activeLayer();
  if (layer?.tileset) selectPalette(layer.tileset);
  setTool(state.tool === "capture" ? "stamp" : "capture");
});
$("save-brush").addEventListener("click", saveBrushStamp);
$("stamp-from-brush").addEventListener("click", saveBrushStamp);
$("stamp-from-selection").addEventListener("click", saveSelectionStamp);
for (const name of ["tiles", "stamps", "rules"]) $(`tab-${name}`).addEventListener("click", () => setTab(name));
for (const button of $("palette-zoom").querySelectorAll("button")) {
  button.addEventListener("click", () => setPaletteZoom(Number(button.dataset.zoom)));
}
$("rule").addEventListener("change", (event) => {
  state.ruleId = event.target.value;
  state.mask = null;
  renderRules();
  renderPalette();
  renderControls();
  scheduleDraw();
});
$("add-rule").addEventListener("click", async () => {
  const base = mosaicValue() & INDEX_MASK;
  const set = currentSet();
  if (!base || !set || ruleConflict(base)) return;
  const name = await askName("Nueva regla de autotile", set.label);
  if (!name) return;
  const rule = { id: crypto.randomUUID(), name, tileset: set.id, base, variants: Array(16).fill(0) };
  state.library.reglas.push(rule);
  state.ruleId = rule.id;
  state.mask = null;
  await libraryAction({ accion: "guardar_regla", regla: rule });
  renderPalette();
  renderControls();
});
$("remove-rule").addEventListener("click", async () => {
  const rule = activeRule();
  if (!rule || !confirm(`¿Quitar la regla «${rule.name}»?`)) return;
  await libraryAction({ accion: "quitar_regla", id: rule.id });
  state.ruleId = rulesFor(state.palette)[0]?.id ?? null;
  state.mask = null;
  renderRules();
  renderPalette();
  renderControls();
});
$("unassign-mask").addEventListener("click", () => {
  const rule = activeRule();
  if (!rule || state.mask === null) return;
  rule.variants[state.mask] = 0;
  state.mask = null;
  libraryAction({ accion: "guardar_regla", regla: rule });
  renderRules();
});
for (const button of tools) button.addEventListener("click", () => setTool(button.dataset.tool));
$("help-button").addEventListener("click", () => $("help-dialog").showModal());
$("history-button").addEventListener("click", openHistory);
$("history-undo").addEventListener("click", undoLastSave);
$("banner-reload").addEventListener("click", () => {
  if (state.room) loadRoom(state.room.name, { keepView: true });
});
$("banner-dismiss").addEventListener("click", hideBanner);

const resize = $("side-resize");
resize.addEventListener("pointerdown", (event) => {
  resize.setPointerCapture(event.pointerId);
  resize.classList.add("active");
});
resize.addEventListener("pointermove", (event) => {
  if (!resize.hasPointerCapture(event.pointerId)) return;
  setSideWidth($("workspace").getBoundingClientRect().right - event.clientX);
  applyPaletteSize();
});
resize.addEventListener("pointerup", (event) => {
  resize.releasePointerCapture(event.pointerId);
  resize.classList.remove("active");
  savePrefs();
  scheduleDraw();
});

atlas.addEventListener("pointerdown", (event) => {
  if (event.button !== 0 || state.gesture || state.paletteDrag) return;
  const point = atlasPoint(event);
  if (!point) return;
  const set = currentSet();
  const index = point.y * set.columns + point.x;
  if (state.mask !== null) {
    if (index < set.count && assignMask(index)) {
      chooseAtlas(bounds(point, point));
      renderPalette();
    }
    return;
  }
  if (usesMix()) {
    event.preventDefault();
    if (index > 0 && index < set.count) toggleMixTile(index);
    return;
  }
  event.preventDefault();
  atlas.setPointerCapture(event.pointerId);
  state.paletteDrag = { id: event.pointerId, start: point, last: point };
  chooseAtlas(bounds(point, point));
});
atlas.addEventListener("pointermove", (event) => {
  const point = atlasPoint(event);
  showAtlasHover(point);
  const drag = state.paletteDrag;
  if (drag?.id !== event.pointerId) return;
  if (!point || (point.x === drag.last.x && point.y === drag.last.y)) return;
  drag.last = point;
  chooseAtlas(bounds(drag.start, point));
});
atlas.addEventListener("pointerleave", () => showAtlasHover(null));
function finishPalette(event) {
  const drag = state.paletteDrag;
  if (drag?.id !== event.pointerId) return;
  state.paletteDrag = null;
  const point = atlasPoint(event);
  if (!point) return;
  chooseAtlas(bounds(drag.start, point));
  if (!mosaicValue()) setTool("erase");
  else if (state.brush.width > 1 || state.brush.height > 1) setTool("stamp");
  else if (["erase", "stamp", "pan", "capture", "pick", "select"].includes(state.tool)) setTool("paint");
  renderRules();
  scheduleSession();
}
atlas.addEventListener("pointerup", finishPalette);
atlas.addEventListener("pointercancel", (event) => {
  if (state.paletteDrag?.id === event.pointerId) state.paletteDrag = null;
});
$("atlas-wrap").addEventListener("wheel", (event) => {
  if (!event.ctrlKey) return;
  event.preventDefault();
  setPaletteZoom(Math.max(0, Math.min(3, state.paletteZoom + (event.deltaY < 0 ? 1 : -1))));
}, { passive: false });

map.addEventListener("pointerdown", startStroke);
map.addEventListener("pointermove", moveStroke);
map.addEventListener("pointerup", finishStroke);
map.addEventListener("pointercancel", (event) => finishStroke(event, true));
map.addEventListener("lostpointercapture", (event) => finishStroke(event, true));
map.addEventListener("contextmenu", (event) => event.preventDefault());
map.addEventListener("pointerleave", () => {
  if (state.gesture) return;
  state.hover = null;
  updatePointerInfo();
  scheduleDraw();
  scheduleSession();
});
map.addEventListener("wheel", (event) => {
  event.preventDefault();
  if (!state.gesture) zoomMap(event.deltaY < 0 ? 1.15 : 1 / 1.15, mapPoint(event));
}, { passive: false });

window.addEventListener("keydown", (event) => {
  if (event.target.closest?.("input:not([type=checkbox]), select, textarea, dialog")) return;
  const key = event.key.toLowerCase();
  if (event.ctrlKey || event.metaKey) {
    const actions = {
      s: saveRoom,
      z: () => (event.shiftKey ? restore(state.redo, state.history) : restore(state.history, state.redo)),
      y: () => restore(state.redo, state.history),
      c: () => copySelection(false),
      x: () => copySelection(true),
      v: pasteClipboard,
      a: selectAll,
    };
    if (actions[key]) {
      event.preventDefault();
      actions[key]();
    }
    return;
  }
  if (event.altKey) return;
  if (key === " " && !event.target.closest?.("button")) {
    event.preventDefault();
    state.space = true;
    map.dataset.tool = "pan";
    scheduleDraw();
  } else if (key === "g" && !event.repeat) {
    $("grid").click();
  } else if (key === "d" && !event.repeat) {
    $("dim").click();
  } else if (key === "m" && !event.repeat) {
    toggleMix();
  } else if (key === "x" || key === "y" || key === "z") {
    applyTransform({ x: "mirror", y: "flip", z: "rotate" }[key]);
  } else if (key === "[" || key === "]") {
    state.brushSize = Math.max(1, Math.min(MAX_BRUSH, state.brushSize + (key === "]" ? 1 : -1)));
    refreshBrush();
  } else if (key === "0") {
    fitRoom();
  } else if (key === "1") {
    zoomMap(1 / state.view.zoom);
  } else if (event.key === "?") {
    $("help-dialog").showModal();
  } else if ((key === "delete" || key === "backspace") && state.tool === "select") {
    event.preventDefault();
    clearSelection();
  } else if (key === "escape") {
    const gesture = state.gesture;
    if (gesture && gesture.kind !== "pan") {
      gesture.revert = true;
      finishStroke({ pointerId: gesture.id }, true);
      if (map.hasPointerCapture(gesture.id)) map.releasePointerCapture(gesture.id);
    } else if (state.mask !== null) {
      state.mask = null;
      renderRules();
    } else if (state.selection) {
      state.selection = null;
      refreshWorkspace();
    }
  } else if (keys[key]) {
    event.preventDefault();
    if (key === "c" && activeLayer()?.tileset) selectPalette(activeLayer().tileset);
    setTool(keys[key]);
  }
});
window.addEventListener("keyup", (event) => {
  if (event.key === " ") {
    state.space = false;
    renderControls();
    scheduleDraw();
  }
});
window.addEventListener("blur", () => {
  state.space = false;
  renderControls();
});
window.addEventListener("beforeunload", (event) => {
  if (isDirty()) event.preventDefault();
});
window.addEventListener("pagehide", () => {
  fetch("/api/sesion", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => {});
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) poll();
});
new ResizeObserver(scheduleDraw).observe($("viewport"));
new ResizeObserver(() => applyPaletteSize()).observe($("side"));

async function start() {
  refreshWorkspace();
  try {
    await refreshProject(false);
    const prefs = loadPrefs();
    await loadLibrary();
    await migrateLocalRules();
    selectPalette(state.tilesets.has(prefs.palette) ? prefs.palette : state.tilesets.keys().next().value);
    renderRecent();
    const rooms = state.project.rooms;
    if (!rooms.length) throw new Error("El proyecto todavía no tiene salas registradas.");
    const first = rooms.includes(prefs.room) ? prefs.room : rooms[0];
    await loadRoom(first, { layer: prefs.layer });
    if (state.project.warnings.length) toast(`No se abrieron algunos Tile Sets: ${state.project.warnings.join(" · ")}.`, "error");
  } catch (error) {
    toast(error.message, "error");
    saveStatus();
  }
  setLive(true);
  poll();
}

start();
