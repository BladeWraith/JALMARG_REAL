from __future__ import annotations

from datetime import datetime, timezone

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.loaders import STATIC, load_facilities, load_hotspots, load_news
from app.news import match_news
from app.rainfall import fetch_rainfall
from app.risk import hotspot_risk
from app.routing import facility_access, route, scored_edges, node_records

app = FastAPI(title="JalMarg", version="0.1.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

HOTSPOTS = load_hotspots()
FACILITIES = load_facilities()
NEWS = load_news()
NEWS_IDS, NEWS_ANNOTATED = match_news(NEWS, HOTSPOTS)

PRESETS = [
    {
        "id": "cp_aiims",
        "label": "Ambulance: Connaught Place → AIIMS",
        "origin": {"node": "cp"},
        "dest": {"node": "aiims"},
        "story": "50 mm rain. The AIIMS Ring Road underpass shuts, so the 8 km run down Aurobindo Marg becomes a 17 km loop via India Gate, INA and Dhaula Kuan.",
    },
    {
        "id": "anand_vihar_lnjp",
        "label": "Ambulance: Anand Vihar → LNJP Hospital",
        "origin": {"node": "anand_vihar"},
        "dest": {"node": "lnjp"},
        "story": "Vikas Marg at Laxmi Nagar and the ITO approach both go under. The dry path leaves Delhi entirely — 9 km becomes 35 km through Indirapuram and Noida.",
    },
    {
        "id": "punjabi_rml",
        "label": "Ambulance: Punjabi Bagh → RML (cut off)",
        "origin": {"node": "punjabi_bagh"},
        "dest": {"node": "rml"},
        "story": "Club Road and Raja Garden are chronic west-Delhi spots. At 50 mm no dry path remains on this network — that is the point, the desk should say so instead of guessing.",
    },
    {
        "id": "rajpur_lnjp",
        "label": "Ambulance: Rajpur Road → LNJP (cut off)",
        "origin": {"node": "rajpur"},
        "dest": {"node": "lnjp"},
        "story": "The Civil Lines underpass is the only sane way south from Rajpur Road. When it floods, Hindu Rao's catchment is stranded.",
    },
    {
        "id": "gurugram_mg",
        "label": "Ambulance: Cyber Hub → Golf Course Road",
        "origin": {"node": "cyber_hub"},
        "dest": {"node": "golf_course"},
        "story": "MG Road service lanes and IFFCO Chowk flood first in Gurugram. Reroute holds on the NH-48 mainline via Rajiv Chowk.",
    },
    {
        "id": "noida_fortis",
        "label": "Ambulance: Mayur Vihar → Fortis Noida (Sec 62)",
        "origin": {"node": "mayur_vihar"},
        "dest": {"node": "noida_62"},
        "story": "Sector 18 market and the Mahamaya underpass go under. Botanical Garden keeps the link open at a small cost.",
    },
]


class Point(BaseModel):
    lat: float | None = None
    lon: float | None = None
    node: str | None = None


class RouteRequest(BaseModel):
    origin: Point
    dest: Point
    rain_mm: float = Field(50, ge=0, le=200)


def _scenario(rain_mm: float) -> dict:
    scored = [hotspot_risk(s, rain_mm, NEWS_IDS) for s in HOTSPOTS]
    edges = scored_edges(scored)
    facilities = facility_access(FACILITIES, scored, edges)
    counts = {
        "watch": sum(1 for s in scored if s["level"] == "watch"),
        "likely": sum(1 for s in scored if s["level"] == "likely"),
        "blocked": sum(1 for s in scored if s["level"] == "blocked"),
        "facilities_cut_off": sum(1 for f in facilities if f["status"] == "cut_off"),
        "facilities_at_risk": sum(1 for f in facilities if f["status"] == "at_risk"),
        "roads_blocked": sum(1 for e in edges if e["blocked"]),
    }
    return {
        "city": "Delhi NCR",
        "rain_mm": rain_mm,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "disclaimer": (
            "Known spots compiled from public MCD/NDMC and NCR civic lists plus news archives, for a demo. "
            "Risk is a scoring model (rain × severity × underpass/elevation × news), "
            "not a hydrology engine. A human decides."
        ),
        "counts": counts,
        "hotspots": scored,
        "edges": edges,
        "facilities": facilities,
        "news": NEWS_ANNOTATED,
    }


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/meta")
def meta():
    return {
        "name": "JalMarg",
        "tagline": "Urban waterlogging and emergency accessibility",
        "city": {"name": "Delhi NCR", "lat": 28.57, "lon": 77.22, "zoom": 11},
        "presets": PRESETS,
        "nodes": node_records(),
        "news_place_ids": sorted(NEWS_IDS),
    }


@app.get("/api/rainfall")
def rainfall():
    return fetch_rainfall()


@app.get("/api/scenario")
def scenario(rain_mm: float = Query(50, ge=0, le=200)):
    return _scenario(rain_mm)


@app.post("/api/route")
def route_api(body: RouteRequest):
    scored = _scenario(body.rain_mm)
    result = route(body.origin.model_dump(), body.dest.model_dump(), scored["edges"])
    result["rain_mm"] = body.rain_mm
    return result
