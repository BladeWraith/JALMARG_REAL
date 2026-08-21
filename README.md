# JalMarg — urban waterlogging & emergency access

Delhi NCR monsoon operations desk. Known waterlogging pins, a rainfall slider, facilities that lose access, and an ambulance route that **cannot use flooded roads**.

This is a **scoring model**, not a hydrology engine. Spots are compiled from public MCD/NDMC and NCR civic lists plus news archives, so the map names real streets.

Roads are the real thing: an OpenStreetMap driveable-road extract for the region (major and minor, named and unnamed), cached on disk. Restricted-access, foot-only, and incomplete stretches are excluded with a recorded reason.

## Run

From this folder, with the project venv:

```powershell
..\..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8765
```

Open http://127.0.0.1:8765

Or: `.\run.ps1`

Boot is offline. The road network is read from `data/ncr_roads.json`; nothing hits the network until you press **Use live rain**.

## Pitch walkthrough (5 minutes)

1. Open the map. Red pins are chronic spots (Minto Bridge, Rajpur Road underpass, AIIMS Ring Road, Zakhira, Pul Prahladpur, Ashram Chowk, Hero Honda Chowk, …).
2. Set rain to **50 mm**. Underpasses go red first. The sidebar splits two questions that are easy to confuse: **9 facility sites are inside a flood radius**, but **0 are unreachable by road**. AIIMS reads "site flooded, road access clear" — the water is at the gate, the ambulance can still get there.
3. Keep the preset **Nizamuddin → Holy Family**. Compute safer route. Ashram Chowk and Sarai Kale Khan close the Ring Road together, so 4.4 km becomes **12.5 km** back up Bhairon Marg and down through Lajpat Nagar.
4. Switch to **Raja Garden → RML** for the honest failure case: every road out of that junction is inside a flood zone, and the desk says so instead of guessing.
5. Switch to **Noida Sector 18 → Apollo**. At 50 mm nothing changes — Noida's grid has parallel roads. Push the slider to **80 mm** and Sector 18 becomes an island. The model is allowed to say "fine".
6. Click a pin: severity, underpass flag, news mention, civic/news source. Click a road: the real OSM street name and which hotspot is closing it.

## Demo presets

At 50 mm rain:

| Preset | Naive | Safer | Why |
|---|---|---|---|
| Nizamuddin → Holy Family (Okhla) | 4.4 km | **12.5 km** | Ashram Chowk + Sarai Kale Khan close the Ring Road |
| MG Road → Fortis Gurugram | 3.4 km | **7.0 km** | Mehrauli-Gurgaon Road service lanes go under |
| Lajpat Nagar → AIIMS | 4.3 km | **7.1 km** | AIIMS Ring Road underpass and the flyover approach |
| Rajpur Road → LNJP | 5.9 km | **no dry path** | Every road out of the junction is flooded |
| Raja Garden → RML | 9.8 km | **no dry path** | Ring Road, Najafgarh Road and the flyover all go |
| Noida Sector 18 → Apollo | 7.6 km | 7.6 km | Noida's grid absorbs it — until 80 mm, when Sector 18 islands |

Re-derive them at any rainfall with `python scripts/preset_check.py --rain 50`.

## What is in the box

| Piece | Where |
|---|---|
| Hotspots CSV | `data/hotspots.csv` |
| Hospitals, fire, schools | `data/facilities.csv` |
| Sample headlines → place names | `data/news_samples.json` + `app/news.py` |
| Cached OSM road network | `data/ncr_roads.json` (1.5 MB) |
| Named landmarks → OSM nodes | `app/graph_data.py` |
| Risk = rain × severity × underpass/elevation × news | `app/risk.py` |
| Dijkstra on dry graph, facility access | `app/routing.py` |
| Live rain | Open-Meteo via `app/rainfall.py` |

## Rebuilding the road network

`data/ncr_roads.json` is committed so the demo starts instantly. To regenerate it:

```powershell
..\..\.venv\Scripts\python.exe scripts\build_graph.py
```

It pulls `motorway|trunk|primary|secondary` and their links for a Delhi + Gurugram + Faridabad + Noida + Ghaziabad box from the Overpass API in nine tiles (roughly ten minutes, and Overpass will rate-limit you), contracts the ways at intersections, merges same-name runs under 1.2 km, keeps the largest connected component, and writes a compact JSON with real road names and real edge geometry. No new dependency — it uses the `httpx` the app already ships.

Landmark ids like `minto` and `aiims_ring` stay human-readable: `app/graph_data.py` keeps a curated landmark table and snaps each entry to its nearest routable OSM node at import, so `data/hotspots.csv` and the presets keep speaking in place names while Dijkstra runs on integer OSM ids.

## Known limits

- The graph is **undirected** and ignores one-ways and turn restrictions. Fine for a reroute demo, wrong for turn-by-turn navigation.
- Only major roads are in the graph. Where a district's parallel routes are residential or tertiary in OSM — Faridabad is the worst case — a closure on the one arterial produces a detour far longer than a local driver would accept. Treat outer-NCR numbers as indicative.
- Flood radius is a disc around a point, not a modelled inundation extent. On a dense network that means detours are usually short; the dramatic numbers come from topology (rail underpasses, river crossings, single arterials), not from puddle size.
- Facility status answers two questions. `site_flooded` means the site sits inside a hotspot's radius. `road_access` is `clear`, `degraded` (some approach roads flooded) or `cut_off` (no dry road reaches it from the main network). The sidebar only says "cut off" for the second one.

## Tests

```powershell
..\..\.venv\Scripts\python.exe -m pytest -q
```

Covers the things that actually broke: the cached graph loads with real geometry and names, every landmark resolves to a live OSM node, every preset routes, the safer path never touches a blocked edge, and a flooded-site facility is still reported as reachable when it is.
