const COLORS = {
  blocked: "#ff5a3c",
  likely: "#ff8a4a",
  watch: "#e6b325",
  clear: "#3d4a57",
  naive: "#7aa2ff",
  safe: "#2fd3c3",
};

// "Is the site under water" and "can a vehicle still get there" are different
// questions. The sidebar has to answer both or it reads as a contradiction.
const ROAD_ACCESS = {
  clear: "all approach roads open",
  degraded: "some approach roads flooded",
  cut_off: "no dry road reaches it",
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
// Feature 1 overlay reads JalMarg.map. Feature 2 should Object.assign, not replace.
window.JalMarg = Object.assign(window.JalMarg || {}, { map, layers });

let meta = null;
let clickMode = "origin";
let origin = null;
let dest = null;
let routeResult = null;
let selectedRouteId = null;
let prefer = "balanced";

const OPTION_COLORS = ["#2fd3c3", "#7aa2ff", "#e6b325", "#c08bff", "#ff8a4a"];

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
    }).bindPopup(
      `<h3>${f.name}</h3><div>${f.kind.replace("_", " ")} · ${f.status_label}</div>
       <ul><li>Site: ${f.site_flooded ? "inside a flood radius" : "not in a flood radius"}</li>
       <li>Road access: ${ROAD_ACCESS[f.road_access]} (${f.flooded_approaches}/${f.approach_count} approaches flooded)</li></ul>
       <p>${f.notes}</p>`
    );
    marker.addTo(layers.facilities);
  }

  statsEl.innerHTML = `
    <li>Blocked spots <b>${data.counts.blocked}</b></li>
    <li>Likely / watch <b>${data.counts.likely} / ${data.counts.watch}</b></li>
    <li>Roads blocked <b>${data.counts.roads_blocked}</b></li>
    <li>Facility sites flooded <b>${data.counts.facilities_site_flooded}</b></li>
    <li>Unreachable by road <b>${data.counts.facilities_cut_off}</b></li>
  `;

  const trouble = data.facilities.filter((f) => f.status !== "open");
  facilityList.innerHTML = trouble.length
    ? trouble
        .map(
          (f) =>
            `<li class="${f.status}"><div class="kind">${f.kind.replace("_", " ")} · ${f.status_label}</div>${f.name}</li>`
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

function roadTypesLine(types) {
  if (!types) return "";
  const order = ["highway", "arterial", "local", "other"];
  const bits = order
    .filter((k) => types[k])
    .map((k) => `${types[k]}% ${k}`);
  return bits.length ? bits.join(" · ") : "";
}

function drawRouteOptions(result, activeId) {
  layers.route.clearLayers();
  const options = result.options || [];
  if (!options.length && result.naive) {
    L.polyline(result.naive.coords, {
      color: COLORS.naive,
      weight: 4,
      dashArray: "8 8",
      opacity: 0.95,
    }).addTo(layers.route);
    map.fitBounds(L.polyline(result.naive.coords).getBounds(), { padding: [40, 40] });
    return;
  }

  let activeBounds = null;
  options.forEach((opt, i) => {
    const selected = opt.id === activeId;
    const color = selected ? COLORS.safe : OPTION_COLORS[i % OPTION_COLORS.length];
    const line = L.polyline(opt.coords, {
      color,
      weight: selected ? 7 : 3,
      opacity: selected ? 0.98 : 0.45,
      dashArray: selected ? null : "6 8",
    }).addTo(layers.route);
    if (selected) activeBounds = line.getBounds();
  });
  if (activeBounds) map.fitBounds(activeBounds, { padding: [40, 40] });
}

function renderRouteBox(result) {
  const options = result.options || [];
  const head = `<strong>${result.origin_name} → ${result.dest_name}</strong>`;

  if (result.unreachable && !options.some((o) => !o.uses_flooded_roads)) {
    const floodBits = (result.naive && result.naive.flooded_segments.length)
      ? result.naive.flooded_segments.join("; ")
      : "none on shortest path";
    routeBox.innerHTML = `${head}
      <div>Fastest known path: ${result.naive.km} km · ${result.naive.minutes} min</div>
      <div class="bad">Flooded segments: ${floodBits}</div>
      <div class="bad">No dry path on the available road network. ${result.unreachable_reason || ""}</div>`;
    return;
  }

  if (!options.length) {
    routeBox.innerHTML = `${head}<div class="bad">No route options found.</div>`;
    return;
  }

  const cards = options
    .map((opt, i) => {
      const selected = opt.id === selectedRouteId;
      const rec = opt.recommended ? `<span class="rec">Recommended</span>` : "";
      const wet = opt.uses_flooded_roads ? `<span class="tag bad-tag">uses flooded roads</span>` : `<span class="tag ok-tag">dry</span>`;
      const types = roadTypesLine(opt.road_types);
      const via = opt.via && opt.via.length ? `via ${opt.via.slice(0, 3).join(" → ")}` : "";
      const notes = (opt.safety_notes || []).slice(0, 1).join(" ");
      return `<button type="button" class="route-opt${selected ? " is-selected" : ""}${opt.recommended ? " is-recommended" : ""}" data-route-id="${opt.id}" style="--opt-accent:${OPTION_COLORS[i % OPTION_COLORS.length]}">
        <div class="route-opt-top"><span class="route-opt-label">${opt.label}</span>${rec}${wet}</div>
        <div class="route-opt-metrics">
          <span>${opt.minutes} min</span>
          <span>${opt.km} km</span>
          <span>safety ${opt.safety_score}</span>
        </div>
        <div class="route-opt-meta">${types}</div>
        <div class="route-opt-meta">${via}</div>
        <div class="route-opt-note">${notes}</div>
      </button>`;
    })
    .join("");

  routeBox.innerHTML = `${head}
    <p class="route-hint">Prefer: ${result.prefer}. Click a route to select it on the map.</p>
    <div class="route-opts">${cards}</div>`;

  routeBox.querySelectorAll("[data-route-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectedRouteId = btn.getAttribute("data-route-id");
      drawRouteOptions(result, selectedRouteId);
      renderRouteBox(result);
    });
  });
}

async function computeRoute() {
  if (!origin || !dest) {
    routeBox.innerHTML = "Set origin and destination first.";
    return;
  }
  routeBox.textContent = "Finding route options…";
  const result = await getJson("/api/route", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ origin, dest, rain_mm: rainMm(), prefer }),
  });
  if (result.error) {
    layers.route.clearLayers();
    routeBox.innerHTML = `<span class="bad">${result.error}</span>`;
    return;
  }
  routeResult = result;
  selectedRouteId = result.recommended_id
    || (result.options && result.options[0] && result.options[0].id)
    || null;
  drawRouteOptions(result, selectedRouteId);
  renderRouteBox(result);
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

document.querySelectorAll("[data-prefer]").forEach((btn) => {
  btn.addEventListener("click", () => {
    prefer = btn.dataset.prefer;
    document.querySelectorAll("[data-prefer]").forEach((b) => b.classList.toggle("is-active", b === btn));
    if (origin && dest) computeRoute();
  });
});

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
