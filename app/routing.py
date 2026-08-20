from __future__ import annotations

import networkx as nx

from app.geo import haversine_m, min_dist_to_polyline_m, nearest
from app.graph_data import EDGES, NODES
from app.risk import _level, edge_risk


CITY_KMH = 28.0


def node_records() -> list[dict]:
    return [
        {"id": i, "name": n, "lat": lat, "lon": lon} for i, n, lat, lon in NODES
    ]


def build_graph() -> nx.Graph:
    g = nx.Graph()
    for i, name, lat, lon in NODES:
        g.add_node(i, name=name, lat=lat, lon=lon)
    for a, b, road in EDGES:
        na, nb = g.nodes[a], g.nodes[b]
        metres = haversine_m(na["lat"], na["lon"], nb["lat"], nb["lon"])
        g.add_edge(a, b, name=road, metres=metres, minutes=metres / 1000 / CITY_KMH * 60)
    return g


GRAPH = build_graph()


def _blocked_pairs(edge_scores: list[dict]) -> set[tuple[str, str]]:
    blocked = {(e["a"], e["b"]) for e in edge_scores if e["blocked"]}
    blocked |= {(b, a) for a, b in list(blocked)}
    return blocked


def _dry_graph(blocked: set[tuple[str, str]]) -> nx.Graph:
    dry = GRAPH.copy()
    dry.remove_edges_from(
        [(a, b) for a, b in list(dry.edges()) if (a, b) in blocked or (b, a) in blocked]
    )
    return dry


def scored_edges(scored_spots: list[dict]) -> list[dict]:
    out = []
    for a, b, data in GRAPH.edges(data=True):
        na, nb = GRAPH.nodes[a], GRAPH.nodes[b]
        risk, near = edge_risk(
            na["lat"],
            na["lon"],
            nb["lat"],
            nb["lon"],
            scored_spots,
            min_dist_to_polyline_m,
        )
        out.append(
            {
                "a": a,
                "b": b,
                "name": data["name"],
                "coords": [[na["lat"], na["lon"]], [nb["lat"], nb["lon"]]],
                "risk": risk,
                "level": _level(risk),
                "near_hotspots": near,
                "blocked": risk >= 0.55,
            }
        )
    return out


def _path_payload(g: nx.Graph, path: list[str], flooded_names: list[str] | None = None) -> dict:
    coords = []
    metres = 0.0
    minutes = 0.0
    roads = []
    for u, v in zip(path, path[1:]):
        n = g.nodes[u]
        coords.append([n["lat"], n["lon"]])
        e = g.edges[u, v]
        metres += e["metres"]
        minutes += e["minutes"]
        roads.append(e["name"])
    last = g.nodes[path[-1]]
    coords.append([last["lat"], last["lon"]])
    via = [g.nodes[n]["name"] for n in path[1:-1]]
    return {
        "nodes": path,
        "coords": coords,
        "km": round(metres / 1000, 2),
        "minutes": round(minutes, 1),
        "roads": roads,
        "via": via[:6],
        "flooded_segments": flooded_names or [],
    }


def snap(lat: float, lon: float) -> tuple[str, float]:
    pts = [(i, d["lat"], d["lon"]) for i, d in GRAPH.nodes(data=True)]
    return nearest(lat, lon, pts)


def route(origin: dict, dest: dict, edge_scores: list[dict]) -> dict:
    blocked = _blocked_pairs(edge_scores)
    o_id, o_d = _resolve(origin)
    d_id, d_d = _resolve(dest)

    try:
        naive_path = nx.shortest_path(GRAPH, o_id, d_id, weight="metres")
    except nx.NetworkXNoPath:
        return {"error": "No path on the base network.", "origin_node": o_id, "dest_node": d_id}

    naive_flood = []
    for u, v in zip(naive_path, naive_path[1:]):
        for e in edge_scores:
            if {e["a"], e["b"]} == {u, v} and e["blocked"]:
                naive_flood.append(e["name"] + f" ({', '.join(e['near_hotspots'][:2])})")

    dry = _dry_graph(blocked)

    safe_payload = None
    unreachable = False
    try:
        safe_path = nx.shortest_path(dry, o_id, d_id, weight="metres")
        safe_payload = _path_payload(dry, safe_path)
    except nx.NetworkXNoPath:
        unreachable = True

    return {
        "origin_node": o_id,
        "dest_node": d_id,
        "origin_name": GRAPH.nodes[o_id]["name"],
        "dest_name": GRAPH.nodes[d_id]["name"],
        "snap_m": {"origin": round(o_d), "dest": round(d_d)},
        "naive": _path_payload(GRAPH, naive_path, naive_flood),
        "safe": safe_payload,
        "unreachable": unreachable,
        "blocked_edge_count": len({frozenset(e) for e in blocked}),
    }


def _resolve(point: dict) -> tuple[str, float]:
    if point.get("node") and point["node"] in GRAPH:
        n = GRAPH.nodes[point["node"]]
        return point["node"], 0.0
    lat, lon = float(point["lat"]), float(point["lon"])
    return snap(lat, lon)


def facility_access(facilities: list[dict], scored_spots: list[dict], edge_scores: list[dict]) -> list[dict]:
    blocked = _blocked_pairs(edge_scores)
    dry = _dry_graph(blocked)

    out = []
    for fac in facilities:
        nid, dist = snap(fac["lat"], fac["lon"])
        site_flood = False
        nearest_spot = None
        nearest_d = 1e9
        for spot in scored_spots:
            d = haversine_m(fac["lat"], fac["lon"], spot["lat"], spot["lon"])
            if d < nearest_d:
                nearest_d, nearest_spot = d, spot
            if spot["radius_m"] > 0 and d <= spot["radius_m"] * 0.85:
                site_flood = True

        incident = list(GRAPH.edges(nid))
        flooded_incident = sum(1 for u, v in incident if (u, v) in blocked or (v, u) in blocked)
        connected = nid in dry and dry.degree(nid) > 0

        if site_flood or (incident and flooded_incident == len(incident)):
            status = "cut_off"
        elif flooded_incident or not connected:
            status = "at_risk"
        else:
            status = "open"

        out.append(
            {
                **fac,
                "status": status,
                "snap_node": nid,
                "snap_m": round(dist),
                "nearest_hotspot": None
                if not nearest_spot
                else {
                    "name": nearest_spot["name"],
                    "distance_m": round(nearest_d),
                    "risk": nearest_spot["risk"],
                },
            }
        )
    return out
