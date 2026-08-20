const COLORS = {
  blocked: "#ff5a3c",
  likely: "#ff8a4a",
  watch: "#e6b325",
  clear: "#3d4a57",
  naive: "#7aa2ff",
  safe: "#2fd3c3",
};

const map = L.map("map", { zoomControl: true });
L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
  attribution: "&copy; OpenStreetMap &copy; CARTO",
  maxZoom: 19,
}).addTo(map);

const layers = {
  floods: L.layerGroup().addTo(map),
  roads: L.layerGroup().addTo(map),
  spots: L.layerGroup().addTo(map),
  facilities: L.layerGroup().addTo(map),
  route: L.layerGroup().addTo(map),
  picks: L.layerGroup().addTo(map),
};

let meta = null;
let clickMode = "origin";
let origin = null;
let dest = null;

const rainEl = document.getElementById("rain");
const rainValue = document.getElementById("rainValue");
const statsEl = document.getElementById("stats");
const facilityList = document.getElementById("facilityList");
const routeBox = document.getElementById("routeBox");
const presetEl = document.getElementById("preset");
const presetStory = document.getElementById("presetStory");
const disclaimer = document.getElementById("disclaimer");
const updatedAt = document.getElementById("updatedAt");
const liveRainNote = document.getElementById("liveRainNote");

function rainMm() {
  return Number(rainEl.value);
}

function fmtTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

async function getJson(url, opts) {
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  return res.json();
}

function popupHtml(spot) {
  const reasons = (spot.reasons || []).map((r) => `<li>${r}</li>`).join("");
  return `<h3>${spot.name}</h3>
    <div>${spot.area} · risk ${(spot.risk * 100).toFixed(0)}% · ${spot.level}</div>
    <ul>${reasons}</ul>
    <div style="color:#8b98a5">${spot.source}</div>
    <p>${spot.notes}</p>`;
}

function drawScenario(data) {
  layers.floods.clearLayers();
  layers.roads.clearLayers();
  layers.spots.clearLayers();
  layers.facilities.clearLayers();

  for (const e of data.edges) {
    if (e.level === "clear") continue;
    L.polyline(e.coords, {
      color: COLORS[e.level],
      weight: e.blocked ? 6 : 4,
      opacity: 0.85,
    })
      .bindPopup(`<b>${e.name}</b><br>${e.level}${e.near_hotspots.length ? "<br>" + e.near_hotspots.join(", ") : ""}`)
      .addTo(layers.roads);
  }

  for (const s of data.hotspots) {
    if (s.radius_m > 0) {
      L.circle([s.lat, s.lon], {
        radius: s.radius_m,
        color: COLORS[s.level],
        fillColor: COLORS[s.level],
        fillOpacity: 0.12,
        weight: 1,
      }).addTo(layers.floods);
    }
    L.circleMarker([s.lat, s.lon], {
      radius: 7,
      color: "#101418",
      weight: 1,
      fillColor: COLORS[s.level],
      fillOpacity: 1,
    })
      .bindPopup(popupHtml(s))
      .addTo(layers.spots);
  }

  for (const f of data.facilities) {
    const color =
      f.status === "cut_off" ? COLORS.blocked : f.status === "at_risk" ? COLORS.likely : COLORS.safe;
    const marker = L.circleMarker([f.lat, f.lon], {
      radius: f.kind === "hospital" ? 6 : 5,
      color,
      fillColor: "#101418",
      fillOpacity: 1,
      weight: 2,
    }).bindPopup(`<h3>${f.name}</h3><div>${f.kind} · ${f.status.replace("_", " ")}</div><p>${f.notes}</p>`);
    marker.addTo(layers.facilities);
  }

  statsEl.innerHTML = `
    <li>Blocked spots <b>${data.counts.blocked}</b></li>
    <li>Likely / watch <b>${data.counts.likely} / ${data.counts.watch}</b></li>
    <li>Roads blocked <b>${data.counts.roads_blocked}</b></li>
    <li>Facilities cut off <b>${data.counts.facilities_cut_off}</b></li>
    <li>Facilities at risk <b>${data.counts.facilities_at_risk}</b></li>
  `;

  const trouble = data.facilities.filter((f) => f.status !== "open");
  facilityList.innerHTML = trouble.length
    ? trouble
        .map(
          (f) => `<li class="${f.status}"><div class="kind">${f.kind} · ${f.status.replace("_", " ")}</div>${f.name}</li>`
        )
        .join("")
    : `<li>None at this rainfall.</li>`;

  disclaimer.textContent = data.disclaimer;
  updatedAt.textContent = fmtTime(data.updated_at);
}

function nodeLatLng(nodeId) {
  const n = meta.nodes.find((x) => x.id === nodeId);
  return n ? { lat: n.lat, lon: n.lon, node: n.id } : null;
}

function drawPicks() {
  layers.picks.clearLayers();
  if (origin) {
    L.marker([origin.lat, origin.lon], { title: "Origin" }).bindTooltip("A origin", { permanent: true }).addTo(layers.picks);
  }
  if (dest) {
    L.marker([dest.lat, dest.lon], { title: "Dest" }).bindTooltip("B dest", { permanent: true }).addTo(layers.picks);
  }
}

function applyPreset() {
  const p = meta.presets.find((x) => x.id === presetEl.value);
  if (!p) return;
  origin = nodeLatLng(p.origin.node);
  dest = nodeLatLng(p.dest.node);
  presetStory.textContent = p.story;
  drawPicks();
}

async function loadScenario() {
  rainValue.textContent = String(rainMm());
  const data = await getJson(`/api/scenario?rain_mm=${rainMm()}`);
  drawScenario(data);
}

async function computeRoute() {
  if (!origin || !dest) {
    routeBox.innerHTML = "Set origin and destination first.";
    return;
  }
  routeBox.textContent = "Routing…";
  const result = await getJson("/api/route", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ origin, dest, rain_mm: rainMm() }),
  });
  layers.route.clearLayers();
  if (result.error) {
    routeBox.innerHTML = `<span class="bad">${result.error}</span>`;
    return;
  }
  if (result.naive) {
    L.polyline(result.naive.coords, { color: COLORS.naive, weight: 4, dashArray: "8 8", opacity: 0.95 }).addTo(layers.route);
  }
  if (result.safe) {
    L.polyline(result.safe.coords, { color: COLORS.safe, weight: 6, opacity: 0.95 }).addTo(layers.route);
    map.fitBounds(L.polyline(result.safe.coords).getBounds(), { padding: [40, 40] });
  }
  const floodBits = result.naive.flooded_segments.length
    ? result.naive.flooded_segments.join("; ")
    : "none on shortest path";
  if (result.unreachable) {
    routeBox.innerHTML = `<strong class="bad">${result.origin_name} → ${result.dest_name}</strong>
      Naive ${result.naive.km} km / ${result.naive.minutes} min crosses: ${floodBits}.
      <span class="bad">No dry path remains on this demo network.</span>`;
    return;
  }
  routeBox.innerHTML = `<strong>${result.origin_name} → ${result.dest_name}</strong>
    <div>Naive shortest: ${result.naive.km} km · ${result.naive.minutes} min</div>
    <div class="bad">Flooded segments: ${floodBits}</div>
    <div class="ok">Safer: ${result.safe.km} km · ${result.safe.minutes} min
      ${result.safe.via.length ? " via " + result.safe.via.slice(0, 4).join(" → ") : ""}</div>`;
}

let rainTimer = null;
rainEl.addEventListener("input", () => {
  rainValue.textContent = String(rainMm());
  clearTimeout(rainTimer);
  rainTimer = setTimeout(async () => {
    await loadScenario();
    layers.route.clearLayers();
  }, 120);
});

document.querySelectorAll("[data-rain]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    rainEl.value = btn.dataset.rain;
    await loadScenario();
    layers.route.clearLayers();
  });
});

document.getElementById("liveRain").addEventListener("click", async () => {
  const live = await getJson("/api/rainfall");
  if (!live.ok) {
    liveRainNote.textContent = `Open-Meteo failed: ${live.error}`;
    return;
  }
  const mm = Math.round(live.suggested_slider_mm);
  rainEl.value = String(mm);
  liveRainNote.textContent = `Live: ${live.current_mm} mm now, ${live.past3h_mm} mm in past 3h (${live.source}). Slider set to ${mm} mm so the map is visible.`;
  await loadScenario();
});

document.getElementById("routeBtn").addEventListener("click", computeRoute);
presetEl.addEventListener("change", applyPreset);

map.on("click", (ev) => {
  const pt = { lat: ev.latlng.lat, lon: ev.latlng.lng };
  if (clickMode === "origin") {
    origin = pt;
    clickMode = "dest";
  } else {
    dest = pt;
    clickMode = "origin";
  }
  drawPicks();
});

(async function init() {
  meta = await getJson("/api/meta");
  map.setView([meta.city.lat, meta.city.lon], meta.city.zoom);
  for (const p of meta.presets) {
    const opt = document.createElement("option");
    opt.value = p.id;
    opt.textContent = p.label;
    presetEl.appendChild(opt);
  }
  applyPreset();
  await loadScenario();
})();
