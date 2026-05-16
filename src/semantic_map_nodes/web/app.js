const state = {
  map: {
    map_id: "site01",
    frame_id: "map",
    pcd_file: "",
    objects: [],
  },
  points: null,
  bounds: null,
  selectedId: null,
  tool: "center",
  radius: 1.2,
  density: 45,
  view: { scale: 1, offsetX: 0, offsetY: 0 },
  dragging: false,
  lastPointer: null,
  hoverWorld: { x: 0, y: 0, z: 0 },
};

const els = {
  canvas: document.querySelector("#mapCanvas"),
  pcdInput: document.querySelector("#pcdInput"),
  jsonInput: document.querySelector("#jsonInput"),
  exportButton: document.querySelector("#exportButton"),
  mapName: document.querySelector("#mapName"),
  pointCount: document.querySelector("#pointCount"),
  sampleCount: document.querySelector("#sampleCount"),
  objectCount: document.querySelector("#objectCount"),
  frameId: document.querySelector("#frameId"),
  frameInput: document.querySelector("#frameInput"),
  objectList: document.querySelector("#objectList"),
  dropHint: document.querySelector("#dropHint"),
  cursorReadout: document.querySelector("#cursorReadout"),
  zoomReadout: document.querySelector("#zoomReadout"),
  radiusInput: document.querySelector("#radiusInput"),
  radiusValue: document.querySelector("#radiusValue"),
  densityInput: document.querySelector("#densityInput"),
  densityValue: document.querySelector("#densityValue"),
  form: document.querySelector("#annotationForm"),
  editorTitle: document.querySelector("#editorTitle"),
  newObjectButton: document.querySelector("#newObjectButton"),
  deleteObjectButton: document.querySelector("#deleteObjectButton"),
  fields: {
    name: document.querySelector("#nameInput"),
    type: document.querySelector("#typeInput"),
    aliases: document.querySelector("#aliasesInput"),
    functions: document.querySelector("#functionsInput"),
    description: document.querySelector("#descriptionInput"),
    navigable: document.querySelector("#navigableInput"),
    centerX: document.querySelector("#centerX"),
    centerY: document.querySelector("#centerY"),
    centerZ: document.querySelector("#centerZ"),
    entryX: document.querySelector("#entryX"),
    entryY: document.querySelector("#entryY"),
    entryYaw: document.querySelector("#entryYaw"),
    relationPredicate: document.querySelector("#relationPredicate"),
    relationObject: document.querySelector("#relationObject"),
  },
};

const ctx = els.canvas.getContext("2d", { alpha: false });
const MAX_STORED_POINTS = 1200000;
const MIN_RENDER_POINTS = 40000;
const MAX_RENDER_POINTS = 520000;

function parseList(value) {
  return value
    .split(/[,，]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function slug(value) {
  const safe = value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9_\u4e00-\u9fa5]+/gi, "_")
    .replace(/^_+|_+$/g, "");
  return safe || "object";
}

function objectIdFor(name) {
  return `${slug(name)}_${Math.random().toString(16).slice(2, 10)}`;
}

function yawToQuaternion(yaw) {
  const half = yaw * 0.5;
  return { x: 0, y: 0, z: Math.sin(half), w: Math.cos(half) };
}

function quaternionToYaw(q = {}) {
  return Math.atan2(2 * ((q.w ?? 1) * (q.z ?? 0)), 1 - 2 * (q.z ?? 0) * (q.z ?? 0));
}

function activeObject() {
  return state.map.objects.find((obj) => obj.object_id === state.selectedId) || null;
}

function currentFrameId() {
  return (els.frameInput?.value || state.map.frame_id || "map").trim() || "map";
}

function setFrameId(frameId) {
  state.map.frame_id = (frameId || "map").trim() || "map";
  if (els.frameInput) els.frameInput.value = state.map.frame_id;
  for (const obj of state.map.objects) {
    if (obj.entry_pose) obj.entry_pose.frame_id = state.map.frame_id;
  }
}

function normalizeObject(obj) {
  const frameId = currentFrameId();
  const center = obj.center?.position || obj.center || { x: 0, y: 0, z: 0 };
  const entryPose = obj.entry_pose || {};
  const position = entryPose.position || center;
  return {
    object_id: obj.object_id || objectIdFor(obj.name || obj.type || "object"),
    type: obj.type || obj.label || "semantic_object",
    name: obj.name || obj.instance_name || obj.label || "未命名对象",
    aliases: Array.isArray(obj.aliases) ? obj.aliases : [],
    description: obj.description || "",
    functions: Array.isArray(obj.functions) ? obj.functions : [],
    center: {
      x: Number(center.x || 0),
      y: Number(center.y || 0),
      z: Number(center.z || 0),
    },
    entry_pose: {
      frame_id: entryPose.frame_id || frameId,
      position: {
        x: Number(position.x || 0),
        y: Number(position.y || 0),
        z: Number(position.z || 0),
      },
      orientation: entryPose.orientation || { x: 0, y: 0, z: 0, w: 1 },
    },
    relations: Array.isArray(obj.relations) ? obj.relations : [],
    geometry: obj.geometry || { selection_mode: "radius", radius: state.radius },
    navigable: obj.navigable !== false,
    confidence: Number(obj.confidence ?? 0.95),
    source: obj.source || "human_teaching",
  };
}

function readHeader(bytes) {
  let headerEnd = -1;
  for (let i = 0; i < Math.min(bytes.length - 1, 65536); i += 1) {
    if (bytes[i] === 10) {
      const lineStart = findLineStart(bytes, i);
      const line = new TextDecoder().decode(bytes.slice(lineStart, i)).trim();
      if (line.startsWith("DATA ")) {
        headerEnd = i + 1;
        break;
      }
    }
  }
  if (headerEnd < 0) throw new Error("PCD header missing DATA line.");
  const text = new TextDecoder().decode(bytes.slice(0, headerEnd));
  const meta = {};
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const [key, ...rest] = line.split(/\s+/);
    meta[key.toLowerCase()] = rest;
  }
  return { meta, headerEnd };
}

function findLineStart(bytes, end) {
  for (let i = end - 1; i >= 0; i -= 1) {
    if (bytes[i] === 10) return i + 1;
  }
  return 0;
}

function fieldLayout(meta) {
  const fields = meta.fields || [];
  const sizes = (meta.size || []).map(Number);
  const counts = (meta.count || fields.map(() => "1")).map(Number);
  const offsets = {};
  let cursor = 0;
  for (let i = 0; i < fields.length; i += 1) {
    offsets[fields[i]] = cursor;
    cursor += (sizes[i] || 4) * (counts[i] || 1);
  }
  return { fields, sizes, offsets, pointStep: cursor };
}

function lzfDecompress(input, outputLength) {
  const output = new Uint8Array(outputLength);
  let ip = 0;
  let op = 0;
  while (ip < input.length) {
    const ctrl = input[ip++];
    if (ctrl < 32) {
      const length = ctrl + 1;
      output.set(input.subarray(ip, ip + length), op);
      ip += length;
      op += length;
    } else {
      let length = ctrl >> 5;
      let ref = op - ((ctrl & 0x1f) << 8) - 1;
      if (length === 7) length += input[ip++];
      ref -= input[ip++];
      length += 2;
      while (length-- > 0) output[op++] = output[ref++];
    }
  }
  return output;
}

async function parsePcd(file) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  const { meta, headerEnd } = readHeader(bytes);
  const pointCount = Number(meta.points?.[0] || meta.width?.[0] || 0);
  const dataType = meta.data?.[0];
  const layout = fieldLayout(meta);
  if (!["ascii", "binary", "binary_compressed"].includes(dataType)) {
    throw new Error(`Unsupported PCD DATA mode: ${dataType}`);
  }
  if (!("x" in layout.offsets) || !("y" in layout.offsets)) {
    throw new Error("PCD must contain x and y fields.");
  }
  const stride = Math.max(1, Math.ceil(pointCount / MAX_STORED_POINTS));
  if (dataType === "ascii") return parseAsciiPcd(bytes, headerEnd, pointCount, stride, layout);
  if (dataType === "binary") return parseBinaryPcd(bytes.slice(headerEnd), pointCount, stride, layout);
  return parseCompressedPcd(bytes.slice(headerEnd), pointCount, stride, layout);
}

function parseAsciiPcd(bytes, headerEnd, pointCount, stride, layout) {
  const text = new TextDecoder().decode(bytes.slice(headerEnd));
  const sampled = [];
  const lines = text.split(/\r?\n/);
  const xIndex = layout.fields.indexOf("x");
  const yIndex = layout.fields.indexOf("y");
  const zIndex = layout.fields.indexOf("z");
  for (let i = 0; i < lines.length; i += stride) {
    const parts = lines[i].trim().split(/\s+/);
    if (parts.length < 2) continue;
    sampled.push(Number(parts[xIndex]), Number(parts[yIndex]), Number(parts[zIndex] || 0));
  }
  return buildPointStore(sampled, pointCount);
}

function parseBinaryPcd(bytes, pointCount, stride, layout) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const sampled = [];
  for (let i = 0; i < pointCount; i += stride) {
    const base = i * layout.pointStep;
    sampled.push(
      view.getFloat32(base + layout.offsets.x, true),
      view.getFloat32(base + layout.offsets.y, true),
      "z" in layout.offsets ? view.getFloat32(base + layout.offsets.z, true) : 0,
    );
  }
  return buildPointStore(sampled, pointCount);
}

function parseCompressedPcd(bytes, pointCount, stride, layout) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const compressedSize = view.getUint32(0, true);
  const uncompressedSize = view.getUint32(4, true);
  const compressed = bytes.slice(8, 8 + compressedSize);
  const raw = lzfDecompress(compressed, uncompressedSize);
  const rawView = new DataView(raw.buffer);
  const fieldBlock = pointCount * 4;
  const xIndex = layout.fields.indexOf("x");
  const yIndex = layout.fields.indexOf("y");
  const zIndex = layout.fields.indexOf("z");
  const sampled = [];
  for (let i = 0; i < pointCount; i += stride) {
    sampled.push(
      rawView.getFloat32(xIndex * fieldBlock + i * 4, true),
      rawView.getFloat32(yIndex * fieldBlock + i * 4, true),
      zIndex >= 0 ? rawView.getFloat32(zIndex * fieldBlock + i * 4, true) : 0,
    );
  }
  return buildPointStore(sampled, pointCount);
}

function buildPointStore(values, total) {
  const data = new Float32Array(values);
  const bounds = { minX: Infinity, maxX: -Infinity, minY: Infinity, maxY: -Infinity, minZ: Infinity, maxZ: -Infinity };
  for (let i = 0; i < data.length; i += 3) {
    const x = data[i];
    const y = data[i + 1];
    const z = data[i + 2];
    if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) continue;
    bounds.minX = Math.min(bounds.minX, x);
    bounds.maxX = Math.max(bounds.maxX, x);
    bounds.minY = Math.min(bounds.minY, y);
    bounds.maxY = Math.max(bounds.maxY, y);
    bounds.minZ = Math.min(bounds.minZ, z);
    bounds.maxZ = Math.max(bounds.maxZ, z);
  }
  return { data, total, sampled: data.length / 3, bounds };
}

function renderStep() {
  if (!state.points) return 1;
  const stored = state.points.sampled;
  const target = MIN_RENDER_POINTS + ((MAX_RENDER_POINTS - MIN_RENDER_POINTS) * state.density) / 100;
  return Math.max(1, Math.ceil(stored / target));
}

function resizeCanvas() {
  const rect = els.canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  els.canvas.width = Math.max(1, Math.floor(rect.width * ratio));
  els.canvas.height = Math.max(1, Math.floor(rect.height * ratio));
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  draw();
}

function fitView() {
  if (!state.bounds) return;
  const rect = els.canvas.getBoundingClientRect();
  const width = Math.max(1, state.bounds.maxX - state.bounds.minX);
  const height = Math.max(1, state.bounds.maxY - state.bounds.minY);
  const scale = Math.min(rect.width / width, rect.height / height) * 0.88;
  state.view.scale = scale;
  state.view.offsetX = rect.width / 2 - ((state.bounds.minX + state.bounds.maxX) / 2) * scale;
  state.view.offsetY = rect.height / 2 + ((state.bounds.minY + state.bounds.maxY) / 2) * scale;
}

function worldToScreen(point) {
  return {
    x: point.x * state.view.scale + state.view.offsetX,
    y: -point.y * state.view.scale + state.view.offsetY,
  };
}

function screenToWorld(x, y) {
  return {
    x: (x - state.view.offsetX) / state.view.scale,
    y: -(y - state.view.offsetY) / state.view.scale,
    z: state.hoverWorld.z || 0,
  };
}

function draw() {
  const rect = els.canvas.getBoundingClientRect();
  ctx.fillStyle = "#090b09";
  ctx.fillRect(0, 0, rect.width, rect.height);
  drawGrid(rect);
  if (state.points) drawPoints();
  drawObjects();
  updateStats();
}

function drawGrid(rect) {
  const spacing = Math.max(22, state.view.scale);
  ctx.strokeStyle = "rgba(215,255,95,0.08)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let x = state.view.offsetX % spacing; x < rect.width; x += spacing) {
    ctx.moveTo(x, 0);
    ctx.lineTo(x, rect.height);
  }
  for (let y = state.view.offsetY % spacing; y < rect.height; y += spacing) {
    ctx.moveTo(0, y);
    ctx.lineTo(rect.width, y);
  }
  ctx.stroke();
}

function drawPoints() {
  const { data, bounds } = state.points;
  const zSpan = Math.max(0.001, bounds.maxZ - bounds.minZ);
  const step = renderStep() * 3;
  ctx.globalAlpha = 0.82;
  for (let i = 0; i < data.length; i += step) {
    const x = data[i];
    const y = data[i + 1];
    const z = data[i + 2];
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
    const p = worldToScreen({ x, y });
    const heat = (z - bounds.minZ) / zSpan;
    ctx.fillStyle = `rgb(${68 + heat * 130}, ${184 + heat * 48}, ${170 - heat * 70})`;
    ctx.fillRect(p.x, p.y, 1.35, 1.35);
  }
  ctx.globalAlpha = 1;
}

function drawObjects() {
  for (const obj of state.map.objects) {
    const center = worldToScreen(obj.center || { x: 0, y: 0 });
    const entry = worldToScreen(obj.entry_pose?.position || obj.center || { x: 0, y: 0 });
    const selected = obj.object_id === state.selectedId;
    const radius = Number(obj.geometry?.radius || state.radius) * state.view.scale;
    ctx.strokeStyle = selected ? "#d7ff5f" : "rgba(215,255,95,0.55)";
    ctx.fillStyle = selected ? "#d7ff5f" : "#42d6c2";
    ctx.lineWidth = selected ? 2 : 1;
    ctx.beginPath();
    ctx.arc(center.x, center.y, Math.max(4, radius), 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(center.x, center.y, selected ? 6 : 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,0.72)";
    ctx.beginPath();
    ctx.moveTo(center.x, center.y);
    ctx.lineTo(entry.x, entry.y);
    ctx.stroke();
    ctx.fillStyle = "#f4efe1";
    ctx.fillRect(entry.x - 4, entry.y - 4, 8, 8);
    ctx.font = "12px Cascadia Mono, monospace";
    ctx.fillText(obj.name || obj.object_id, center.x + 10, center.y - 10);
  }
}

function updateStats() {
  els.mapName.textContent = state.map.pcd_file || state.map.map_id || "未加载地图";
  els.pointCount.textContent = state.points ? state.points.total.toLocaleString() : "0";
  els.sampleCount.textContent = state.points ? Math.ceil(state.points.sampled / renderStep()).toLocaleString() : "0";
  els.objectCount.textContent = state.map.objects.length.toString();
  els.frameId.textContent = currentFrameId();
  els.zoomReadout.textContent = `${Math.round(state.view.scale * 100)}%`;
  els.dropHint.classList.toggle("is-hidden", Boolean(state.points));
}

function renderObjectList() {
  els.objectList.replaceChildren();
  for (const obj of state.map.objects) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `object-item${obj.object_id === state.selectedId ? " is-selected" : ""}`;
    button.innerHTML = `<strong>${obj.name}</strong><span>${obj.object_id} / ${obj.type}</span>`;
    button.addEventListener("click", () => selectObject(obj.object_id));
    els.objectList.append(button);
  }
}

function selectObject(id) {
  state.selectedId = id;
  syncForm();
  renderObjectList();
  draw();
}

function syncForm() {
  const obj = activeObject();
  els.editorTitle.textContent = obj ? obj.name : "新语义对象";
  const fields = els.fields;
  fields.name.value = obj?.name || "";
  fields.type.value = obj?.type || "semantic_object";
  fields.aliases.value = (obj?.aliases || []).join(", ");
  fields.functions.value = (obj?.functions || []).join(", ");
  fields.description.value = obj?.description || "";
  fields.navigable.checked = obj?.navigable !== false;
  fields.centerX.value = obj ? obj.center.x.toFixed(2) : "";
  fields.centerY.value = obj ? obj.center.y.toFixed(2) : "";
  fields.centerZ.value = obj ? obj.center.z.toFixed(2) : "";
  fields.entryX.value = obj ? obj.entry_pose.position.x.toFixed(2) : "";
  fields.entryY.value = obj ? obj.entry_pose.position.y.toFixed(2) : "";
  fields.entryYaw.value = obj ? quaternionToYaw(obj.entry_pose.orientation).toFixed(2) : "0.00";
  const relation = obj?.relations?.[0] || {};
  fields.relationPredicate.value = relation.predicate || "";
  fields.relationObject.value = relation.object || "";
}

function saveFromForm(event) {
  event.preventDefault();
  const fields = els.fields;
  const name = fields.name.value.trim() || "未命名对象";
  const existing = activeObject();
  const relation = fields.relationPredicate.value && fields.relationObject.value.trim()
    ? [{ predicate: fields.relationPredicate.value, object: fields.relationObject.value.trim() }]
    : [];
  const obj = normalizeObject({
    object_id: existing?.object_id || objectIdFor(name),
    type: fields.type.value,
    name,
    aliases: parseList(fields.aliases.value),
    functions: parseList(fields.functions.value),
    description: fields.description.value.trim(),
    center: {
      x: Number(fields.centerX.value || 0),
      y: Number(fields.centerY.value || 0),
      z: Number(fields.centerZ.value || 0),
    },
    entry_pose: {
      frame_id: currentFrameId(),
      position: {
        x: Number(fields.entryX.value || fields.centerX.value || 0),
        y: Number(fields.entryY.value || fields.centerY.value || 0),
        z: 0,
      },
      orientation: yawToQuaternion(Number(fields.entryYaw.value || 0)),
    },
    relations: relation,
    geometry: { selection_mode: "radius", radius: state.radius },
    navigable: fields.navigable.checked,
    confidence: existing?.confidence ?? 0.95,
    source: existing?.source || "human_teaching",
  });
  const index = state.map.objects.findIndex((item) => item.object_id === obj.object_id);
  if (index >= 0) state.map.objects[index] = obj;
  else state.map.objects.push(obj);
  selectObject(obj.object_id);
}

function newObject(seed = state.hoverWorld) {
  const obj = normalizeObject({
    name: "新语义对象",
    type: "semantic_object",
    center: seed,
    entry_pose: { frame_id: currentFrameId(), position: seed, orientation: { x: 0, y: 0, z: 0, w: 1 } },
    geometry: { selection_mode: "radius", radius: state.radius },
  });
  state.map.objects.push(obj);
  selectObject(obj.object_id);
}

function nearestCloudPoint(world, maxScreenDistance = 18) {
  if (!state.points) return null;
  const data = state.points.data;
  const target = worldToScreen(world);
  const step = renderStep() * 3;
  let best = null;
  let bestDistance = maxScreenDistance;
  for (let i = 0; i < data.length; i += step) {
    const point = { x: data[i], y: data[i + 1], z: data[i + 2] };
    if (!Number.isFinite(point.x) || !Number.isFinite(point.y)) continue;
    const screen = worldToScreen(point);
    const distance = Math.hypot(screen.x - target.x, screen.y - target.y);
    if (distance < bestDistance) {
      bestDistance = distance;
      best = point;
    }
  }
  return best;
}

function setActivePoint(world) {
  const snapped = nearestCloudPoint(world) || world;
  let obj = activeObject();
  if (!obj) {
    newObject(snapped);
    obj = activeObject();
  }
  if (!obj) return;
  if (state.tool === "entry") {
    obj.entry_pose.position = { x: snapped.x, y: snapped.y, z: snapped.z || 0 };
  } else if (state.tool === "center") {
    obj.center = { x: snapped.x, y: snapped.y, z: snapped.z || 0 };
    obj.geometry = { ...(obj.geometry || {}), selection_mode: "radius", radius: state.radius };
    if (!obj.entry_pose?.position) obj.entry_pose.position = { ...obj.center };
  } else {
    const nearest = nearestObject(world);
    if (nearest) selectObject(nearest.object_id);
  }
  syncForm();
  draw();
}

function nearestObject(world) {
  let best = null;
  let bestDistance = Infinity;
  for (const obj of state.map.objects) {
    const dx = obj.center.x - world.x;
    const dy = obj.center.y - world.y;
    const distance = Math.hypot(dx, dy);
    if (distance < bestDistance && distance < Math.max(0.5, 18 / state.view.scale)) {
      best = obj;
      bestDistance = distance;
    }
  }
  return best;
}

function exportJson() {
  setFrameId(currentFrameId());
  const payload = {
    map_id: state.map.map_id || "site01",
    frame_id: currentFrameId(),
    pcd_file: state.map.pcd_file || "",
    objects: state.map.objects.map(normalizeObject),
  };
  const blob = new Blob([JSON.stringify(payload, null, 2) + "\n"], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${payload.map_id || "semantic_map"}.json`;
  link.click();
  URL.revokeObjectURL(url);
}

function pointerPosition(event) {
  const rect = els.canvas.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

function isPanPointer(event) {
  return event.button === 1 || event.button === 2 || event.altKey || event.buttons === 4;
}

async function loadPcd(file) {
  els.dropHint.classList.remove("is-hidden");
  els.dropHint.querySelector("strong").textContent = "正在解析点云";
  els.dropHint.querySelector("span").textContent = "大地图会自动采样显示，请稍候。";
  await new Promise((resolve) => setTimeout(resolve, 40));
  const parsed = await parsePcd(file);
  state.points = parsed;
  state.bounds = parsed.bounds;
  state.map.pcd_file = file.name;
  fitView();
  els.dropHint.querySelector("strong").textContent = "导入点云地图开始标注";
  els.dropHint.querySelector("span").textContent = "支持 ASCII、binary 和 binary_compressed PCD；拖拽或使用左上方按钮导入。";
  draw();
}

async function loadJson(file) {
  const text = await file.text();
  const parsed = JSON.parse(text);
  state.map = {
    map_id: parsed.map_id || file.name.replace(/\.json$/i, ""),
    frame_id: parsed.frame_id || "map",
    pcd_file: parsed.pcd_file || state.map.pcd_file || "",
    objects: Array.isArray(parsed.objects) ? parsed.objects.map(normalizeObject) : [],
  };
  setFrameId(state.map.frame_id);
  if (state.map.objects[0]) state.selectedId = state.map.objects[0].object_id;
  renderObjectList();
  syncForm();
  draw();
}

els.pcdInput.addEventListener("change", (event) => {
  const file = event.target.files?.[0];
  if (file) loadPcd(file).catch((error) => alert(error.message));
});

els.jsonInput.addEventListener("change", (event) => {
  const file = event.target.files?.[0];
  if (file) loadJson(file).catch((error) => alert(error.message));
});

els.exportButton.addEventListener("click", exportJson);
els.frameInput.addEventListener("change", () => {
  setFrameId(currentFrameId());
  syncForm();
  draw();
});
els.form.addEventListener("submit", saveFromForm);
els.newObjectButton.addEventListener("click", () => newObject());
els.deleteObjectButton.addEventListener("click", () => {
  if (!state.selectedId) return;
  state.map.objects = state.map.objects.filter((obj) => obj.object_id !== state.selectedId);
  state.selectedId = state.map.objects[0]?.object_id || null;
  renderObjectList();
  syncForm();
  draw();
});

document.querySelectorAll(".tool-button").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".tool-button").forEach((item) => item.classList.remove("is-active"));
    button.classList.add("is-active");
    state.tool = button.dataset.tool;
  });
});

els.radiusInput.addEventListener("input", () => {
  state.radius = Number(els.radiusInput.value);
  els.radiusValue.value = `${state.radius.toFixed(1)} m`;
  const obj = activeObject();
  if (obj) obj.geometry = { ...(obj.geometry || {}), selection_mode: "radius", radius: state.radius };
  draw();
});

els.densityInput.addEventListener("input", () => {
  state.density = Number(els.densityInput.value);
  els.densityValue.value = `${state.density}%`;
  draw();
});

els.canvas.addEventListener("pointerdown", (event) => {
  state.dragging = isPanPointer(event);
  if (state.dragging) event.preventDefault();
  state.lastPointer = pointerPosition(event);
  els.canvas.setPointerCapture(event.pointerId);
});

els.canvas.addEventListener("pointermove", (event) => {
  const pos = pointerPosition(event);
  const world = screenToWorld(pos.x, pos.y);
  state.hoverWorld = world;
  els.cursorReadout.textContent = `x ${world.x.toFixed(2)} / y ${world.y.toFixed(2)} / z ${world.z.toFixed(2)}`;
  if (state.dragging && state.lastPointer) {
    state.view.offsetX += pos.x - state.lastPointer.x;
    state.view.offsetY += pos.y - state.lastPointer.y;
    state.lastPointer = pos;
    draw();
  }
});

els.canvas.addEventListener("pointerup", (event) => {
  const pos = pointerPosition(event);
  if (!state.dragging && event.button === 0) setActivePoint(screenToWorld(pos.x, pos.y));
  state.dragging = false;
  state.lastPointer = null;
});

els.canvas.addEventListener("contextmenu", (event) => {
  event.preventDefault();
});

els.canvas.addEventListener("wheel", (event) => {
  event.preventDefault();
  const pos = pointerPosition(event);
  const before = screenToWorld(pos.x, pos.y);
  const factor = event.deltaY > 0 ? 0.88 : 1.14;
  state.view.scale = Math.min(600, Math.max(2, state.view.scale * factor));
  state.view.offsetX = pos.x - before.x * state.view.scale;
  state.view.offsetY = pos.y + before.y * state.view.scale;
  draw();
}, { passive: false });

window.addEventListener("resize", resizeCanvas);

for (const target of [document.body, els.canvas]) {
  target.addEventListener("dragover", (event) => event.preventDefault());
  target.addEventListener("drop", (event) => {
    event.preventDefault();
    for (const file of event.dataTransfer.files) {
      if (file.name.endsWith(".pcd")) loadPcd(file).catch((error) => alert(error.message));
      if (file.name.endsWith(".json")) loadJson(file).catch((error) => alert(error.message));
    }
  });
}

renderObjectList();
syncForm();
resizeCanvas();
