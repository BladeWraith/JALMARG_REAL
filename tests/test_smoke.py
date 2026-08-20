from fastapi.testclient import TestClient

from app.graph_data import EDGES, NODES
from app.main import PRESETS, app
from app.routing import GRAPH

client = TestClient(app)

NODE_IDS = {n[0] for n in NODES}


def test_graph_builds_from_node_and_edge_tables():
    assert GRAPH.number_of_nodes() == len(NODES)
    assert GRAPH.number_of_edges() > 0


def test_every_edge_references_a_declared_node():
    for a, b, road in EDGES:
        assert a in NODE_IDS, f"{road}: unknown node {a}"
        assert b in NODE_IDS, f"{road}: unknown node {b}"


def test_graph_is_connected():
    import networkx as nx

    assert nx.is_connected(GRAPH), "isolated junctions make routing results meaningless"


def test_every_preset_points_at_a_real_node():
    for preset in PRESETS:
        for end in ("origin", "dest"):
            node = preset[end]["node"]
            assert node in NODE_IDS, f"preset {preset['id']} has unknown {end} {node}"


def test_index_and_meta_respond():
    assert client.get("/").status_code == 200
    meta = client.get("/api/meta").json()
    assert meta["city"]["name"] == "Delhi NCR"
    assert len(meta["presets"]) == len(PRESETS)


def test_scenario_escalates_with_rainfall():
    dry = client.get("/api/scenario?rain_mm=0").json()
    wet = client.get("/api/scenario?rain_mm=80").json()
    assert dry["counts"]["blocked"] == 0
    assert wet["counts"]["blocked"] > 0
    assert wet["counts"]["roads_blocked"] > dry["counts"]["roads_blocked"]


def test_every_preset_routes_without_error():
    for preset in PRESETS:
        body = {"origin": preset["origin"], "dest": preset["dest"], "rain_mm": 50}
        result = client.post("/api/route", json=body).json()
        assert "error" not in result, f"{preset['id']}: {result.get('error')}"
        assert result["naive"]["km"] > 0
        if not result["unreachable"]:
            assert result["safe"]["km"] >= result["naive"]["km"]


def test_safe_route_avoids_blocked_edges():
    scenario = client.get("/api/scenario?rain_mm=50").json()
    blocked = {frozenset((e["a"], e["b"])) for e in scenario["edges"] if e["blocked"]}
    assert blocked, "50 mm should block something, otherwise this test proves nothing"

    body = {"origin": {"node": "cp"}, "dest": {"node": "aiims"}, "rain_mm": 50}
    result = client.post("/api/route", json=body).json()
    assert not result["unreachable"]
    hops = result["safe"]["nodes"]
    for u, v in zip(hops, hops[1:]):
        assert frozenset((u, v)) not in blocked
