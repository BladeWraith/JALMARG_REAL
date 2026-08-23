from app.weather_zones import ZONES, rain_at
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_ncr_has_nine_weather_cells():
    assert len(ZONES) == 9
    names = {z["name"] for z in ZONES}
    assert {"Central Delhi", "Noida", "Gurugram", "Faridabad"} <= names


def test_rain_at_uses_slider_when_zones_off():
    mm, name = rain_at(28.61, 77.21, None, 50)
    assert mm == 50
    assert name is None


def test_rain_at_picks_gurugram_not_noida():
    zones = [{**z, "rain_mm": 80.0 if z["id"] == "gurugram" else 5.0} for z in ZONES]
    mm, name = rain_at(28.459, 77.027, zones, 50)
    assert name == "Gurugram"
    assert mm == 80.0


def test_zones_endpoint_shape():
    data = client.get("/api/rainfall/zones").json()
    assert "ok" in data
    assert "zones" in data
    assert len(data["zones"]) == 9
    assert {"id", "name", "lat", "lon", "rain_mm"} <= data["zones"][0].keys()


def test_scenario_zones_flag_does_not_break_counts():
    data = client.get("/api/scenario", params={"rain_mm": 50, "use_zones": False}).json()
    assert data["rain_mode"] == "slider"
    assert data["use_zones"] is False
    assert "blocked" in data["counts"]
