export const INDEX_MASK = (1 << 19) - 1;
export const MIRROR = 1 << 28;
export const FLIP = 1 << 29;
export const ROTATE = 1 << 30;
const FLAGS = MIRROR | FLIP | ROTATE;

/** GameMaker marca a veces las celdas vacías con el bit 31: aquí todas valen 0. */
export const normalize = (value) => (value & INDEX_MASK) ? value >>> 0 : 0;

// Un tile se dibuja reflejado/volteado y después girado 90° en sentido horario.
const ROTATION = [0, -1, 1, 0];
const OPERATIONS = { mirror: [-1, 0, 0, 1], flip: [1, 0, 0, -1], rotate: ROTATION };
const multiply = (a, b) => [
  a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
  a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
];
function flagMatrix(bits) {
  const scale = [bits & MIRROR ? -1 : 1, 0, 0, bits & FLIP ? -1 : 1];
  return bits & ROTATE ? multiply(ROTATION, scale) : scale;
}
const COMBINATIONS = [0, MIRROR, FLIP, MIRROR | FLIP, ROTATE, ROTATE | MIRROR, ROTATE | FLIP, ROTATE | MIRROR | FLIP];

/** Aplica espejo («mirror»), volteo («flip») o giro («rotate») sobre lo que ya tenga el tile. */
export function transformValue(value, operation) {
  if (!(value & INDEX_MASK)) return value;
  const target = multiply(OPERATIONS[operation], flagMatrix(value & FLAGS));
  const bits = COMBINATIONS.find((combo) => flagMatrix(combo).every((n, i) => n === target[i]));
  return ((value & ~FLAGS) | bits) >>> 0;
}

/** Transforma un pincel entero: reordena sus celdas y transforma cada tile. */
export function transformBrush(brush, operation) {
  const { width: w, height: h, cells } = brush;
  const rotated = operation === "rotate";
  const width = rotated ? h : w;
  const height = rotated ? w : h;
  const result = new Uint32Array(width * height);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const value = transformValue(cells[y * w + x], operation);
      let tx = x, ty = y;
      if (operation === "mirror") tx = w - 1 - x;
      else if (operation === "flip") ty = h - 1 - y;
      else { tx = h - 1 - y; ty = x; }
      result[ty * width + tx] = value;
    }
  }
  return { ...brush, width, height, cells: result, atlas: false };
}

export const flagsOf = (value) => value & FLAGS;

const NEIGHBORS = [[0, -1, 1], [1, 0, 2], [0, 1, 4], [-1, 0, 8]];

export function brushOffsets(shape, size) {
  const center = (size - 1) / 2;
  const anchor = Math.floor(center);
  const offsets = [];
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      if (shape === "round" && Math.hypot(x - center, y - center) > center + .25) continue;
      if (shape === "cross" && x !== anchor && y !== anchor) continue;
      offsets.push([x - anchor, y - anchor]);
    }
  }
  return offsets;
}

export function tileWeights(entries) {
  const max = entries.reduce((largest, { weight }) => Math.max(largest, weight), 0);
  const total = entries.reduce((sum, { weight }) => sum + weight / max, 0);
  return entries.map(({ tile, weight }) => ({ tile, share: (weight / max) / total }));
}

export function weightedTile(entries, random = Math.random) {
  const weights = tileWeights(entries);
  if (!weights.length) return 0;
  if (weights.length === 1) return weights[0].tile;
  return () => {
    let roll = random();
    for (const { tile, share } of weights) {
      if (roll < share) return tile;
      roll -= share;
    }
    return weights.at(-1).tile;
  };
}

export function contains(layer, x, y) {
  return x >= 0 && y >= 0 && x < layer.columns && y < layer.rows;
}

export function setCell(layer, x, y, value) {
  if (!contains(layer, x, y)) return false;
  const index = y * layer.columns + x;
  if (layer.cells[index] === value) return false;
  layer.cells[index] = value;
  return true;
}

export function bounds(a, b) {
  return { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y),
    width: Math.abs(a.x - b.x) + 1, height: Math.abs(a.y - b.y) + 1 };
}

export function line(a, b, visit) {
  let { x, y } = a;
  const dx = Math.abs(b.x - x);
  const dy = -Math.abs(b.y - y);
  const sx = x < b.x ? 1 : -1;
  const sy = y < b.y ? 1 : -1;
  let error = dx + dy;
  for (;;) {
    visit(x, y);
    if (x === b.x && y === b.y) break;
    const step = 2 * error;
    if (step >= dy) { error += dy; x += sx; }
    if (step <= dx) { error += dx; y += sy; }
  }
}

export function fill(layer, x, y, value) {
  if (!contains(layer, x, y)) return false;
  const { columns, rows, cells } = layer;
  const start = y * columns + x;
  const original = normalize(cells[start]);
  if (original === value) return false;
  const choose = typeof value === "function" ? value : () => value;
  const queue = new Uint32Array(cells.length);
  const visited = new Uint8Array(cells.length);
  let end = 0;
  let changed = false;

  function visit(index) {
    if (visited[index] || normalize(cells[index]) !== original) return;
    visited[index] = 1;
    const tile = choose();
    if (tile !== original) {
      cells[index] = tile;
      changed = true;
    }
    queue[end++] = index;
  }

  visit(start);
  for (let i = 0; i < end; i++) {
    const current = queue[i];
    const col = current % columns;
    const row = Math.floor(current / columns);
    if (col > 0) visit(current - 1);
    if (col + 1 < columns) visit(current + 1);
    if (row > 0) visit(current - columns);
    if (row + 1 < rows) visit(current + columns);
  }
  return changed;
}

export function rectangle(layer, area, value) {
  const choose = typeof value === "function" ? value : () => value;
  let changed = false;
  for (let y = area.y; y < area.y + area.height; y++) {
    for (let x = area.x; x < area.x + area.width; x++) {
      if (setCell(layer, x, y, choose())) changed = true;
    }
  }
  return changed;
}

export function stamp(layer, point, brush) {
  let changed = false;
  for (let y = 0; y < brush.height; y++) {
    for (let x = 0; x < brush.width; x++) {
      const value = brush.cells[y * brush.width + x];
      if ((value & INDEX_MASK) && setCell(layer, point.x + x, point.y + y, value)) changed = true;
    }
  }
  return changed;
}

export function capture(layer, area) {
  const cells = new Uint32Array(area.width * area.height);
  for (let y = 0; y < area.height; y++) {
    const start = (area.y + y) * layer.columns + area.x;
    cells.set(layer.cells.subarray(start, start + area.width), y * area.width);
  }
  return { ...area, cells, atlas: false };
}

export function moveArea(layer, source, destination) {
  if (source.x === destination.x && source.y === destination.y) return false;
  if (!contains(layer, destination.x, destination.y) ||
      !contains(layer, destination.x + source.width - 1, destination.y + source.height - 1)) return false;
  if (!source.cells.some((value) => value & INDEX_MASK)) return false;
  rectangle(layer, source, 0);
  for (let y = 0; y < source.height; y++) {
    for (let x = 0; x < source.width; x++) {
      const value = source.cells[y * source.width + x];
      if (value & INDEX_MASK) setCell(layer, destination.x + x, destination.y + y, value);
    }
  }
  return true;
}

export function ruleContains(rule, value) {
  const index = value & INDEX_MASK;
  return index !== 0 && (rule.base === index || rule.variants.includes(index));
}

export function autotile(layer, edited, rules) {
  const affected = new Set(edited);
  for (const index of edited) {
    const x = index % layer.columns;
    const y = Math.floor(index / layer.columns);
    for (const [dx, dy] of NEIGHBORS) {
      if (contains(layer, x + dx, y + dy)) affected.add(index + dy * layer.columns + dx);
    }
  }

  let changed = false;
  for (const index of affected) {
    const value = layer.cells[index];
    const rule = rules.find((entry) => ruleContains(entry, value));
    if (!rule) continue;
    const x = index % layer.columns;
    const y = Math.floor(index / layer.columns);
    let mask = 0;
    for (const [dx, dy, bit] of NEIGHBORS) {
      if (contains(layer, x + dx, y + dy) &&
          ruleContains(rule, layer.cells[index + dy * layer.columns + dx])) mask |= bit;
    }
    const replacement = rule.variants[mask] || rule.base;
    if (replacement !== value) {
      layer.cells[index] = replacement;
      changed = true;
    }
  }
  return changed;
}

export function autotileRectangle(layer, area, rule, rules) {
  const edited = [];
  let changed = false;
  for (let y = area.y; y < area.y + area.height; y++) {
    for (let x = area.x; x < area.x + area.width; x++) {
      const index = y * layer.columns + x;
      if (!ruleContains(rule, layer.cells[index]) && setCell(layer, x, y, rule.base)) changed = true;
      edited.push(index);
    }
  }
  return autotile(layer, edited, rules) || changed;
}

export function drawTile(context, tileset, value, x, y) {
  const index = value & INDEX_MASK;
  if (!index || index >= tileset.count || !tileset.image) return;
  const { tileWidth: w, tileHeight: h, columns, gapX, gapY } = tileset;
  const sx = tileset.offsetX + index % columns * (w + gapX);
  const sy = tileset.offsetY + Math.floor(index / columns) * (h + gapY);
  const transformed = value & (MIRROR | FLIP | ROTATE);
  if (transformed) {
    context.save();
    context.translate(x + w / 2, y + h / 2);
    if (value & ROTATE) context.rotate(Math.PI / 2);
    context.scale(value & MIRROR ? -1 : 1, value & FLIP ? -1 : 1);
    context.drawImage(tileset.image, sx, sy, w, h, -w / 2, -h / 2, w, h);
    context.restore();
  } else {
    context.drawImage(tileset.image, sx, sy, w, h, x, y, w, h);
  }
}
