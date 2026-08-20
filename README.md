# JalMarg — urban waterlogging & emergency access

Delhi NCR monsoon operations desk. Known waterlogging pins, a rainfall slider, facilities that lose access, and an ambulance route that **cannot use flooded roads**.

This is a **scoring model**, not a hydrology engine. Spots are compiled from public MCD/NDMC and NCR civic lists plus news archives, so the map names real streets.

Coverage: Delhi, Gurugram, Noida, and the Ghaziabad edge — 68 junctions, 105 road segments, 25 hotspots, 22 facilities.

## Run

From this folder, with the project venv:

```powershell
..\..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8765
```

Open http://127.0.0.1:8765

Or: `.\run.ps1`

## Pitch walkthrough (5 minutes)

1. Open the map. Red pins are chronic spots (Minto Bridge, Rajpur Road underpass, AIIMS Ring Road, Punjabi Bagh, MG Road Gurugram, …).
2. Set rain to **50 mm**. Underpasses go red first; AIIMS, Safdarjung and Hindu Rao show **cut off**.
3. Keep the preset **Ambulance: Connaught Place → AIIMS**. Compute safer route. The 8.2 km run down Aurobindo Marg becomes **17.5 km** via India Gate, INA and Dhaula Kuan.
4. Switch to **Anand Vihar → LNJP** for the headline number: 9.5 km becomes **35 km**, because the dry path leaves Delhi through Indirapuram and Noida.
5. Switch to **Punjabi Bagh → RML** to show the honest failure case — no dry path remains, and the desk says so instead of guessing.
6. Click a pin: severity, underpass flag, news mention, civic/news source.

## Demo presets

| Preset | At 50 mm |
|---|---|
| Connaught Place → AIIMS | 8.2 km → 17.5 km |
| Anand Vihar → LNJP | 9.5 km → 35.0 km |
| Punjabi Bagh → RML | no dry path |
| Rajpur Road → LNJP | no dry path |
| Cyber Hub → Golf Course Rd | 5.9 km → 6.7 km |
| Mayur Vihar → Fortis Sec 62 | 11.4 km → 12.5 km |

## What is in the box

| Piece | Where |
|---|---|
| Hotspots CSV | `data/hotspots.csv` |
| Hospitals, fire, schools | `data/facilities.csv` |
| Sample headlines → place names | `data/news_samples.json` + `app/news.py` |
| Road graph (named junctions) | `app/graph_data.py` |
| Risk = rain × severity × underpass/elevation × news | `app/risk.py` |
| Dijkstra on dry graph | `app/routing.py` |
| Live rain | Open-Meteo via `app/rainfall.py` |

Routing uses a **hand-built major-road graph**, not a full OSMnx extract, so the demo starts instantly. Swap that file for OSM later if you need more streets.

## Tests

```powershell
..\..\.venv\Scripts\python.exe -m pytest -q
```

Covers the things that actually broke: graph builds, every preset points at a real node, and each API endpoint answers.
