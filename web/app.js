"use strict";

/*
 * Author: HAMAILI Ahmed-Imad
 * Live browser client for the Sentinel IoT Twin.
 *
 * The browser receives Server-Sent Events from the Python backend. Those events
 * are not invented by the UI: the backend emits them while real MQTT and STOMP
 * frames are flowing through loopback TCP sockets. This script renders the
 * machines, animates packets, shows the scoring decision, and exposes operator
 * controls to add devices or inject faults while the system is running.
 */

const NS = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);

const HW = 70;
const HH = 35;
const OX = 535;
const OY = 315;
const MW = 0.78;
const MH = 46;
const P = (gx, gy, gz = 0) => [OX + (gx - gy) * HW, OY + (gx + gy) * HH - gz];

const svg = $("twin");
const units = new Map();
const logTimes = [];
let threshold = 0;
let eventCount = 0;
let traceCount = 0;
let cableLayer;
let solidLayer;
let packetLayer;
let gatewayG;
let lastMachinesKey = "";

function svgEl(tag, attrs = {}, kids = []) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  for (const child of kids) node.appendChild(child);
  return node;
}

function textEl(cls, x, y, value, anchor) {
  const attrs = anchor ? { class: cls, x, y, "text-anchor": anchor } : { class: cls, x, y };
  return svgEl("text", attrs, [document.createTextNode(value)]);
}

function polygon(cls, points) {
  return svgEl("polygon", { class: cls, points: points.map((p) => p.join(",")).join(" ") });
}

function isoBox(group, gx, gy, width, depth, z0, height, prefix) {
  const topA = P(gx, gy, z0 + height);
  const topB = P(gx + width, gy, z0 + height);
  const topC = P(gx + width, gy + depth, z0 + height);
  const topD = P(gx, gy + depth, z0 + height);
  const bottomB = P(gx + width, gy, z0);
  const bottomC = P(gx + width, gy + depth, z0);
  const bottomD = P(gx, gy + depth, z0);

  group.appendChild(polygon(`${prefix}-left`, [topD, topC, bottomC, bottomD]));
  group.appendChild(polygon(`${prefix}-right`, [topB, topC, bottomC, bottomB]));
  group.appendChild(polygon(`${prefix}-top`, [topA, topB, topC, topD]));
  group.appendChild(polygon("m-edge", [topA, topB, topC, topD]));
  return { topA, topB, topC, topD };
}

function displayId(id) {
  const match = String(id).match(/^m(\d+)$/i);
  return match ? `M-${match[1].padStart(2, "0")}` : String(id).toUpperCase();
}

function makeUnit(id, gx, gy) {
  const group = svgEl("g", { class: "unit", "data-id": id });
  const centerX = gx + MW / 2;
  const centerY = gy + MW / 2;
  const shadow = P(centerX + 0.12, centerY + 0.16, 0);
  group.appendChild(svgEl("ellipse", { class: "m-shadow", cx: shadow[0], cy: shadow[1], rx: 64, ry: 30, filter: "url(#f-soft)" }));

  const body = isoBox(group, gx, gy, MW, MW, 0, MH, "m");
  const s1 = P(gx + MW, gy + 0.12, MH - 8);
  const s2 = P(gx + MW, gy + MW - 0.12, MH - 8);
  const s3 = P(gx + MW, gy + MW - 0.12, MH - 16);
  const s4 = P(gx + MW, gy + 0.12, MH - 16);
  group.appendChild(polygon("stripe", [s1, s2, s3, s4]));
  isoBox(group, gx + 0.16, gy + 0.16, 0.42, 0.42, MH, 15, "m");

  const beaconBaseX = gx + 0.7;
  const beaconBaseY = gy + 0.2;
  isoBox(group, beaconBaseX, beaconBaseY, 0.12, 0.12, MH, 9, "m");
  const beacon = P(beaconBaseX + 0.06, beaconBaseY + 0.06, MH + 9);
  group.appendChild(svgEl("circle", { class: "beacon-glow", cx: beacon[0], cy: beacon[1], r: 8 }));
  group.appendChild(svgEl("circle", { class: "beacon-core", cx: beacon[0], cy: beacon[1], r: 3.4 }));

  const heatAnchor = P(centerX, centerY, MH);
  for (let index = 0; index < 3; index += 1) {
    group.appendChild(svgEl("path", {
      class: `heat${index ? ` d${index + 1}` : ""}`,
      d: `M ${heatAnchor[0] - 12} ${heatAnchor[1] - 6 - index * 8} q 7 -7 14 0 t 14 0`,
    }));
  }

  const tagAnchor = P(centerX, centerY, MH + 105);
  const tagStemEnd = P(centerX, centerY, MH + 6);
  group.appendChild(svgEl("line", { class: "tag-stem", x1: tagAnchor[0], y1: tagAnchor[1], x2: tagStemEnd[0], y2: tagStemEnd[1] }));
  group.appendChild(svgEl("rect", { class: "tag-card", x: tagAnchor[0] - 70, y: tagAnchor[1] - 64, width: 140, height: 70, rx: 10 }));
  group.appendChild(textEl("tag-id", tagAnchor[0] - 58, tagAnchor[1] - 44, displayId(id)));
  const statusDot = svgEl("circle", { class: "tag-dot", cx: tagAnchor[0] + 18, cy: tagAnchor[1] - 48 });
  const statusText = textEl("tag-status", tagAnchor[0] + 28, tagAnchor[1] - 44, "OK");
  group.appendChild(statusDot);
  group.appendChild(statusText);
  group.appendChild(svgEl("line", { x1: tagAnchor[0] - 58, y1: tagAnchor[1] - 36, x2: tagAnchor[0] + 58, y2: tagAnchor[1] - 36, stroke: "var(--line)", "stroke-width": 1 }));

  const cols = [tagAnchor[0] - 44, tagAnchor[0], tagAnchor[0] + 45];
  ["VIB", "TEMP", "SCR"].forEach((label, index) => group.appendChild(textEl("tag-row", cols[index], tagAnchor[1] - 22, label, "middle")));
  const vibrationText = textEl("tag-big", cols[0], tagAnchor[1] - 7, "--", "middle");
  const temperatureText = textEl("tag-big", cols[1], tagAnchor[1] - 7, "--", "middle");
  const scoreText = textEl("tag-big", cols[2], tagAnchor[1] - 7, "--", "middle");
  group.appendChild(vibrationText);
  group.appendChild(temperatureText);
  group.appendChild(scoreText);

  const hit = polygon("hit", [body.topA, body.topB, body.topC, body.topD]);
  hit.setAttribute("tabindex", "0");
  hit.setAttribute("role", "button");
  hit.setAttribute("aria-label", `toggle fault on ${id}`);
  hit.addEventListener("click", () => toggleFault(id));
  hit.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      toggleFault(id);
    }
  });
  group.appendChild(hit);

  units.set(id, {
    group,
    vibrationText,
    temperatureText,
    scoreText,
    statusText,
    statusDot,
    faulting: false,
  });
  return group;
}

function makeGateway(gx, gy) {
  const width = 1.5;
  const depth = 1.0;
  const height = 44;
  const group = svgEl("g", { class: "gateway", id: "gateway" });
  const center = P(gx + width / 2, gy + depth / 2, 0);
  group.appendChild(svgEl("ellipse", { class: "m-shadow", cx: center[0] + 8, cy: center[1] + 10, rx: 110, ry: 44, filter: "url(#f-soft)" }));
  isoBox(group, gx, gy, width, depth, 0, height, "g");

  for (let index = 0; index < 4; index += 1) {
    const a = P(gx + width, gy + 0.2 + index * 0.18, height - 10);
    const b = P(gx + width, gy + 0.32 + index * 0.18, height - 10);
    const c = P(gx + width, gy + 0.32 + index * 0.18, height - 18);
    const d = P(gx + width, gy + 0.2 + index * 0.18, height - 18);
    group.appendChild(polygon("g-port", [a, b, c, d]));
  }

  const labelPoint = P(gx + width / 2, gy + depth / 2, height + 2);
  group.appendChild(textEl("g-label", labelPoint[0], labelPoint[1] + 2, "EDGE GATEWAY", "middle"));
  group.appendChild(textEl("g-sub", labelPoint[0], labelPoint[1] + 16, "MQTT  →  AI  →  STOMP", "middle"));
  gatewayG = group;
  return { group, gx, gy, width, depth, height };
}

function buildCable(machineX, machineY, gateway) {
  const gatewayCenterX = gateway.gx + gateway.width / 2;
  const start = P(machineX, machineY, 1);
  const bend = P(machineX, gateway.gy, 1);
  const end = P(gatewayCenterX, gateway.gy, 1);
  const d = `M ${start[0]} ${start[1]} L ${bend[0]} ${bend[1]} L ${end[0]} ${end[1]}`;
  cableLayer.appendChild(svgEl("path", { class: "cable", d }));
  const core = svgEl("path", { class: "cable-core", d });
  cableLayer.appendChild(core);
  return core;
}

function clearScene() {
  Array.from(svg.children).forEach((child) => {
    if (child.tagName.toLowerCase() !== "defs") child.remove();
  });
  units.clear();
  cableLayer = null;
  solidLayer = null;
  packetLayer = null;
  gatewayG = null;
}

function buildScene(machines) {
  clearScene();
  const machineIds = machines.slice();
  const sum = 1.7;
  const positions = machineIds.map((_, index) => {
    const spread = Math.max(4.8, machineIds.length * 1.35);
    const k = machineIds.length === 1 ? 0 : -spread / 2 + (spread * index) / (machineIds.length - 1);
    return { gx: (sum + k) / 2, gy: (sum - k) / 2 };
  });
  const gateway = { gx: 1.5, gy: 2.1, width: 1.5, depth: 0.95, height: 28 };

  const minX = -1.4;
  const maxX = 4.4;
  const minY = -1.2;
  const maxY = 3.4;
  const floor = svgEl("g");
  const floorTop = P(minX, minY);
  const floorRight = P(maxX, minY);
  const floorBottom = P(maxX, maxY);
  const floorLeft = P(minX, maxY);
  const depth = 20;
  floor.appendChild(polygon("floor-edge-l", [floorLeft, floorBottom, [floorBottom[0], floorBottom[1] + depth], [floorLeft[0], floorLeft[1] + depth]]));
  floor.appendChild(polygon("floor-edge-r", [floorBottom, floorRight, [floorRight[0], floorRight[1] + depth], [floorBottom[0], floorBottom[1] + depth]]));
  floor.appendChild(polygon("floor-top", [floorTop, floorRight, floorBottom, floorLeft]));
  for (let gx = Math.ceil(minX); gx <= Math.floor(maxX); gx += 1) {
    const a = P(gx, minY);
    const b = P(gx, maxY);
    floor.appendChild(svgEl("line", { class: "grid-line", x1: a[0], y1: a[1], x2: b[0], y2: b[1] }));
  }
  for (let gy = Math.ceil(minY); gy <= Math.floor(maxY); gy += 1) {
    const a = P(minX, gy);
    const b = P(maxX, gy);
    floor.appendChild(svgEl("line", { class: "grid-line", x1: a[0], y1: a[1], x2: b[0], y2: b[1] }));
  }
  svg.appendChild(floor);

  cableLayer = svgEl("g");
  solidLayer = svgEl("g");
  packetLayer = svgEl("g");
  svg.appendChild(cableLayer);
  svg.appendChild(solidLayer);
  svg.appendChild(packetLayer);

  const cables = new Map();
  machineIds.forEach((id, index) => {
    const pos = positions[index];
    cables.set(id, buildCable(pos.gx + MW / 2, pos.gy + MW, gateway));
  });

  const solids = [];
  machineIds.forEach((id, index) => {
    const pos = positions[index];
    solids.push({ sort: pos.gx + pos.gy, node: makeUnit(id, pos.gx, pos.gy) });
  });
  const gatewayObject = makeGateway(gateway.gx, gateway.gy);
  solids.push({ sort: gateway.gx + gateway.gy + 0.5, node: gatewayObject.group });
  solids.sort((a, b) => a.sort - b.sort).forEach((item) => solidLayer.appendChild(item.node));

  for (const [id, cable] of cables.entries()) {
    const unit = units.get(id);
    if (unit) unit.cable = cable;
  }

  const railStart = P(gateway.gx + gateway.width, gateway.gy + gateway.depth / 2, 2);
  svg.appendChild(svgEl("path", { class: "cable-core", id: "alert-rail", d: `M ${railStart[0]} ${railStart[1]} L 1040 ${railStart[1] + 48}`, opacity: 0 }));
}

function spawnPacket(pathElement, hot, duration = 1100) {
  if (!pathElement || !packetLayer) return;
  const length = pathElement.getTotalLength();
  const packet = svgEl("rect", { class: `packet${hot ? " hot" : ""}`, x: -5, y: -5, width: 10, height: 10, rx: 2 });
  packetLayer.appendChild(packet);
  const start = performance.now();

  function step(now) {
    const progress = (now - start) / duration;
    if (progress >= 1) {
      packet.remove();
      return;
    }
    const point = pathElement.getPointAtLength(progress * length);
    packet.setAttribute("transform", `translate(${point.x.toFixed(1)} ${(point.y - 4).toFixed(1)}) rotate(45)`);
    requestAnimationFrame(step);
  }

  requestAnimationFrame(step);
}

function setFaulting(id, isFaulting) {
  const unit = units.get(id);
  if (unit) unit.faulting = isFaulting;
}

function toggleFault(id) {
  const unit = units.get(id);
  if (!unit) return;
  fetch(unit.faulting ? "/api/clear" : "/api/inject", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ machine: id }),
  }).catch(() => {});
}

function onTelemetry(event) {
  const unit = units.get(event.machine);
  if (!unit) return;
  unit.temperatureText.textContent = Number(event.temperature).toFixed(1);
  unit.vibrationText.textContent = Number(event.vibration).toFixed(2);
  unit.scoreText.textContent = event.score;
  unit.scoreText.style.fill = event.anomaly ? "var(--alarm)" : "var(--ink)";
  unit.group.classList.toggle("alarm", Boolean(event.anomaly));
  unit.statusText.textContent = event.anomaly ? "ALARM" : "OK";
  unit.statusText.style.fill = event.anomaly ? "var(--alarm)" : "var(--ok)";
  unit.statusDot.style.fill = event.anomaly ? "var(--alarm)" : "var(--ok)";
  spawnPacket(unit.cable, event.anomaly, 1250);

  const activeAlarms = Array.from(units.values()).filter((item) => item.group.classList.contains("alarm")).length;
  $("s-alarm").textContent = activeAlarms;
}

function updateAiPanel(event) {
  if (event.event !== "ai.score") return;
  const ratio = Math.max(0, Math.min(1, Number(event.score) / Math.max(Number(event.threshold), 1)));
  $("ai-fill").style.width = `${Math.round(ratio * 100)}%`;
  $("ai-score").textContent = event.score;
  $("ai-threshold").textContent = event.threshold;
  $("ai-decision").textContent = event.anomaly ? "anomaly" : "normal";
  $("ai-decision").className = event.anomaly ? "bad" : "ok";
}

function addTrace(event) {
  traceCount += 1;
  $("trace-count").textContent = traceCount;
  updateAiPanel(event);

  const item = document.createElement("div");
  item.className = `trace-item ${String(event.protocol || "system").toLowerCase()}`;
  const label = event.protocol || "SYSTEM";
  const target = event.topic || event.destination || event.machine || "runtime";
  item.innerHTML = `<div class="trace-top"><b>${label}</b><span>${event.event || "event"}</span></div>` +
    `<div class="trace-target">${target}</div>` +
    `<div class="trace-detail">${event.detail || ""}</div>`;

  const list = $("trace-log");
  list.insertBefore(item, list.firstChild);
  while (list.children.length > 80) list.removeChild(list.lastChild);
}

function flashGateway() {
  if (!gatewayG) return;
  gatewayG.classList.add("flash");
  setTimeout(() => gatewayG?.classList.remove("flash"), 160);
}

function relativeTime(timestamp) {
  const seconds = Math.max(0, Math.floor(Date.now() / 1000 - timestamp));
  if (seconds < 1) return "now";
  if (seconds < 60) return `${seconds}s`;
  return `${Math.floor(seconds / 60)}m`;
}

function onAlert(event) {
  $("log-empty")?.remove();
  eventCount += 1;
  $("s-events").textContent = eventCount;
  $("log-count").textContent = eventCount;
  flashGateway();
  spawnPacket($("alert-rail"), true, 650);

  const reading = event.reading || {};
  const entry = document.createElement("div");
  entry.className = "log-item";
  entry.innerHTML = `<div class="li-top"><span class="li-unit">${displayId(event.machine || "?")}</span><span class="li-time" data-ts="${event.ts}">now</span></div>` +
    `<div class="li-detail"><span class="h">${reading.temperature ?? "?"} °C</span> · ${reading.vibration ?? "?"} g · score ${event.score}</div>`;
  const list = $("log");
  list.insertBefore(entry, list.firstChild);
  logTimes.unshift({ element: entry.querySelector(".li-time"), ts: event.ts });
  while (list.children.length > 50) {
    list.removeChild(list.lastChild);
    logTimes.pop();
  }
}

setInterval(() => {
  for (const item of logTimes) item.element.textContent = relativeTime(item.ts);
}, 1000);

function onMeta(event) {
  threshold = event.threshold;
  $("ai-threshold").textContent = threshold || "--";
  const machineKey = (event.machines || []).join("|");
  if (machineKey !== lastMachinesKey) {
    buildScene(event.machines || []);
    lastMachinesKey = machineKey;
    $("s-units").textContent = (event.machines || []).length;
  }
  for (const unit of units.values()) unit.faulting = false;
  (event.faulting || []).forEach((machine) => setFaulting(machine, true));
}

function setConnectionState(state) {
  const connection = $("conn");
  connection.classList.toggle("live", state === "live");
  connection.classList.toggle("down", state === "down");
  $("conn-t").textContent = state === "live" ? "live" : state === "down" ? "reconnecting" : "connecting";
}

function connectEventStream() {
  const eventSource = new EventSource("/events");
  eventSource.onopen = () => setConnectionState("live");
  eventSource.onerror = () => setConnectionState("down");
  eventSource.onmessage = (message) => {
    let event;
    try {
      event = JSON.parse(message.data);
    } catch {
      return;
    }
    if (event.type === "meta") onMeta(event);
    else if (event.type === "telemetry") onTelemetry(event);
    else if (event.type === "alert") onAlert(event);
    else if (event.type === "status") setFaulting(event.machine, event.faulting);
    else if (event.type === "trace") addTrace(event);
  };
}

function addDevice(event) {
  event.preventDefault();
  const input = $("device-id");
  const machine = input.value.trim().toLowerCase();
  if (!machine) return;
  fetch("/api/machines", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ machine }),
  })
    .then((response) => response.json())
    .then((result) => {
      if (!result.ok) throw new Error(result.error || "device creation failed");
      input.value = "";
    })
    .catch((error) => {
      input.value = "";
      input.placeholder = error.message;
    });
}

$("add-device-form").addEventListener("submit", addDevice);
$("reset-view").addEventListener("click", () => fetch("/api/meta").then((r) => r.json()).then(onMeta));
connectEventStream();
